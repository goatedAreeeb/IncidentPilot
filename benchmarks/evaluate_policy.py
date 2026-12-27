"""Run matched, read-only policy and detector comparisons on synthetic cases."""

import argparse
import json
import math
from collections import Counter, defaultdict
from contextlib import nullcontext
from dataclasses import asdict
from time import perf_counter, process_time
from unittest.mock import patch

from benchmarks.policy_cases import SUITE_ID, Condition, cases, generate
from benchmarks.policy_variants import Policy, diagnose, verify
from incidentpilot.agent.tools import MAX_STEPS, TIME_LIMIT
from incidentpilot.config import GENERATOR, ROOT, SCHEMA
from incidentpilot.detection.baseline import CONFIG_ID, Forest, episodes, threshold, windows
from incidentpilot.evaluation import environment, match, summarize
from incidentpilot.retrieval.hybrid import CORPUS_ID, read_corpus
from incidentpilot.storage import canonical, digest, publish

BOOKS = {"database": "db-01", "cache": "cache-01", "upstream": "up-01"}


def source_digest() -> str:
    inputs = [
        ROOT / "requirements-eval.lock",
        ROOT / "benchmarks/__init__.py",
        ROOT / "benchmarks/POLICY_PROTOCOL.md",
        ROOT / "configs/policy-suite-v1.json",
        ROOT / "configs/detection-v1.json",
        ROOT / "runbooks/triage-v1.json",
        *(ROOT / "src/incidentpilot").rglob("*.py"),
        *(ROOT / "benchmarks").glob("policy_*.py"),
        ROOT / "benchmarks/evaluate_policy.py",
    ]
    return digest({p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf8") for p in inputs})


def _latency(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    return {f"p{q}_ms": round(ordered[math.ceil(q * len(ordered) / 100) - 1], 3) for q in (50, 95)}


def score(roots: tuple[str, ...], finding: dict) -> dict[str, int]:
    ranking = finding["ranking"]
    hit = bool(ranking and ranking[0] in roots)
    all_at_three = bool(roots and set(roots).issubset(ranking[:3]))
    return {
        "top1": int(hit),
        "top3": int(bool(set(roots).intersection(ranking[:3]))),
        "all_at_three": int(all_at_three),
        "pair_hits": int(len(roots) == 2 and all_at_three),
        "control_diagnoses": int(not roots and bool(ranking)),
        "book_hits": int(hit and BOOKS[ranking[0]] == finding["book"]),
    }


def aggregate(records: list[dict], name: str) -> dict:
    counts = Counter(complete=0, partial=0, abstained=0)
    for row in records:
        finding = row["policies"][name]
        counts[finding["status"]] += 1
        counts.update(score(row["roots"], finding))
        counts.update(
            {key: finding[key] for key in ("attempts", "ok", "timeouts", "repeated", "citations")}
        )
    return dict(counts)


def evaluate(split: str, *, frozen_source: str | None = None) -> dict:
    source = source_digest()
    if split == "final" and frozen_source != source:
        raise ValueError("final evaluation requires the matching frozen source digest")
    if split == "final":
        freeze = json.loads((ROOT / "configs/policy-freeze-v1.json").read_text(encoding="utf8"))
        if freeze.get("source_sha256") != source or freeze.get("suite_sha256") != SUITE_ID:
            raise ValueError("unrecognized final evaluation source or suite")
    if split == "development" and frozen_source is not None:
        raise ValueError("unexpected freeze confirmation for development")
    plan = cases(split)
    env = environment()
    read_corpus()
    started, cpu = perf_counter(), process_time()
    forest = Forest()
    threshold([])
    detectors = {"threshold": threshold, "isolation_forest": forest.predict}
    totals = {name: Counter() for name in detectors}
    policies = list(Policy)
    times = defaultdict(list)
    records = []
    seen = set(forest.training)
    for i, case in enumerate(plan):
        sample = generate(case)
        events = sample.events
        run_id = events[0].run_id
        if run_id in seen:
            raise ValueError("duplicate observation")
        seen.add(run_id)
        features = windows(events)
        predictions = {}
        for name, detect in detectors.items():
            start = perf_counter()
            predicted = episodes(detect(features))
            times[name].append((perf_counter() - start) * 1000)
            totals[name].update(match(predicted, sample.interval))
            predictions[name] = [asdict(p) for p in predicted]

        findings = {}
        offset = i % len(policies)
        fault = (
            patch("incidentpilot.agent.tools.retrieve", side_effect=TimeoutError)
            if case.condition == Condition.TIMEOUT
            else nullcontext()
        )
        with fault:
            for policy in policies[offset:] + policies[:offset]:
                start = perf_counter()
                result = diagnose(events, policy)
                times[policy].append((perf_counter() - start) * 1000)
                findings[policy] = verify(result, events)
        records.append(
            {
                **asdict(case),
                "run_id": run_id,
                "roots": sample.roots,
                "interval": asdict(sample.interval) if sample.interval else None,
                "telemetry_sha256": digest([e.record() for e in events]),
                "detectors": predictions,
                "policies": findings,
            }
        )
    blocks = sorted({c.block for c in plan})
    metrics = {}
    for policy in policies:
        by_block = []
        for block in blocks:
            group = aggregate([r for r in records if r["block"] == block], policy)
            by_block.append(
                {k: group[k] for k in ("top1", "all_at_three", "pair_hits", "book_hits")}
            )
        metrics[policy] = {
            **aggregate(records, policy),
            **_latency(times[policy]),
            "blocks": by_block,
        }
    faults = sum(bool(r["roots"]) for r in records)
    summary = {
        "experiment_id": "policy-suite-v1-" + split,
        "split": split,
        "source_sha256": source,
        "suite_sha256": SUITE_ID,
        "split_id": digest([asdict(case) for case in plan]),
        "detector_config": CONFIG_ID,
        "corpus": CORPUS_ID,
        "model_recipe_sha256": digest([CONFIG_ID, forest.training, env["packages"]]),
        "training_runs": len(forest.training),
        "environment": env,
        "generator": GENERATOR,
        "schema": SCHEMA,
        "blocks": blocks,
        "observations": len(records),
        "faults": faults,
        "controls": len(records) - faults,
        "pairs": sum(len(r["roots"]) == 2 for r in records),
        "policy_budgets": {"steps": MAX_STEPS, "seconds": TIME_LIMIT, "retries": 0},
        "detectors": {k: summarize(v, times[k]) for k, v in totals.items()},
        "policies": metrics,
        "predictions_sha256": digest(records),
        "cpu_seconds": round(process_time() - cpu, 3),
        "wall_seconds": round(perf_counter() - started, 3),
    }
    if source_digest() != source:
        raise ValueError("source changed during evaluation")
    publish(
        summary["experiment_id"] + ".json", canonical(dict(summary, runs=records, elapsed_ms=times))
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "final"), default="development")
    parser.add_argument("--frozen-source", help="required digest for the frozen final comparison")
    args = parser.parse_args()
    try:
        print(canonical(evaluate(args.split, frozen_source=args.frozen_source)))
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
