"""Recheck the portfolio evidence with the Python standard library and no network."""

import hashlib
import json
from pathlib import Path

from benchmarks.trace_study import TARGETS, TITLES, render
from stage2.decision_eval import CASES, VARIANTS, digest, inputs, score
from stage2.providers import Local
from stage2.triage import GUIDES, unique
from stage2.waits import WaitSamples

ROOT = Path(__file__).resolve().parents[1] / "experiments"
# Reviewed derived data, including anonymized span aliases, with relative clocks only.
SNAPSHOT_SHA = "6864db6f5ff38d0c9613abcfbf9e63a349bf5c98af4e1dc9d1616543813721b5"


def verify_snapshot(html: str) -> dict:
    raw = html.partition('id="capture">')[2].partition("</script>")[0]
    if hashlib.sha256(raw.encode()).hexdigest() != SNAPSHOT_SHA:
        raise ValueError("reviewed measurements changed")
    view = json.loads(raw, object_pairs_hook=unique)
    if render(view) != html:
        raise ValueError("dashboard differs from the reviewed template")
    for case, title, code in zip(view["cases"], TITLES, TARGETS, strict=True):
        if case["title"] != title or case.get("procedure", {}).get("code") != code:
            raise ValueError("unexpected review case")
        if code and case["procedure"]["check"] != GUIDES[code].check:
            raise ValueError("procedure mismatch")
        if "waits" in case:
            rule = WaitSamples(**case["waits"]).supported_check()
            if rule != case["rule"] or rule != case["choice"]:
                raise ValueError("unresolved wait evidence")
    labels = [False] * 13 + [True] * 3 + [False]
    for detector in view["detection"]["methods"].values():
        pairs = list(zip(labels, detector["alarms"], strict=True))
        counts = [
            pairs.count(pair)
            for pair in [(True, True), (True, False), (False, True), (False, False)]
        ]
        if counts != [detector[key] for key in ("tp", "fn", "fp", "tn")]:
            raise ValueError("detector count mismatch")
    return view


def verify_decisions(report: dict) -> dict:
    if (
        report["protocol"] != "decision-v1"
        or report["cases_sha256"] != digest(CASES)
        or report["prompts_sha256"] != {v: digest(inputs(v)) for v in VARIANTS}
        or report["model"] != Local.name
        or report["seed"] != 73
        or report["temperature"] != 0
    ):
        raise ValueError("decision study configuration mismatch")
    for variant in VARIANTS:
        times = report["elapsed_ms"][variant]
        if len(times) != len(CASES) or any(type(ms) is not int or ms < 0 for ms in times):
            raise ValueError("invalid decision timing")
    metrics = score(report["predictions"])
    if metrics != report["metrics"]:
        raise ValueError("reported metrics do not match predictions")
    return metrics


def compare_runs(reports: list[dict]) -> dict[str, list[int]]:
    """Return one-based case numbers where repeated model decisions changed."""
    if len(reports) < 2 or len({r["job_id"] for r in reports}) != len(reports):
        raise ValueError("distinct runs required")
    for report in reports:
        verify_decisions(report)
        if any(report[k] != reports[0][k] for k in ("python", "machine", "cpus", "strands")):
            raise ValueError("repeat environment changed")
    return {
        variant: [
            i + 1
            for i in range(len(CASES))
            if len({r["predictions"][variant][i] for r in reports}) > 1
        ]
        for variant in VARIANTS
    }


def main() -> None:
    view = verify_snapshot((ROOT / "checkout-review.html").read_text(encoding="utf8"))
    report = json.loads(
        (ROOT / "decision-v1.json").read_text(encoding="utf8"), object_pairs_hook=unique
    )
    metrics = verify_decisions(report)
    print(
        f"Verified {len(view['cases'])} cases and {len(view['detection']['methods'])} detector summaries."
    )
    print("Policies across", len(CASES), "fixed inputs")
    for name, m in metrics.items():
        print(
            f"{name:18s} {m['correct']:2d} correct, {m['unsupported']:2d} unsupported, {m['invalid']:2d} invalid"
        )
    repeats = json.loads(
        (ROOT / "decision-repeats-v1.json").read_text(encoding="utf8"), object_pairs_hook=unique
    )
    changes = compare_runs([report, *repeats])
    for name in VARIANTS:
        totals = [r["metrics"][name]["correct"] for r in [report, *repeats]]
        print(f"{name:18s} correct across runs {totals}, cases with disagreement {changes[name]}")
    print("Re-scored saved outputs only. No new model calls.")


if __name__ == "__main__":
    main()
