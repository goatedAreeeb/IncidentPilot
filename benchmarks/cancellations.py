"""Score one ordered lab artifact without calling a model or exposing its prose."""

import argparse
import json
from pathlib import Path

from stage2.evidence import GUIDE_SHA, GUIDES, Observation
from stage2.waits import Check, WaitSamples, cancellation_draft

SEQUENCE = ("00000", "55P03", "57014", "57014", "00000", "57014")
EXPECTED = (Check.LOCK, Check.DELAY)


def unique(pairs: list[tuple[str, object]]) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate key")
    return row


def score(reports: list[dict]) -> dict:
    """The fixture order provides the label, independently of the model and the verifier."""
    if len(reports) != len(SEQUENCE):
        raise ValueError("expected six lab reports")
    traces = set()
    for report, code in zip(reports, SEQUENCE, strict=True):
        event = Observation(**report["evidence"])
        if event.code != code or event.trace in traces or report["corpus"] != GUIDE_SHA:
            raise ValueError("unexpected sequence, duplicate or corpus")
        traces.add(event.trace)
        if code == "00000" and (report["status"] != "healthy" or report["audit"]):
            raise ValueError("healthy control failed")

    lock = reports[1]
    if (
        lock["status"] != "review"
        or lock["guide"]["id"] != "pg-55P03"
        or lock["audit"] != ["model", "tool", "model"]
    ):
        raise ValueError("lock timeout control failed")
    missing = reports[-1]
    if (
        missing["evidence"]["elapsed_ms"] != reports[2]["evidence"]["elapsed_ms"]
        or missing["reason"] != "missing_wait_samples"
        or missing["status"] != "partial"
        or missing["audit"] != ["read_wait_samples"]
        or any(
            k in missing
            for k in ("wait_evidence", "model_choice", "guide", "unverified_model_draft")
        )
    ):
        raise ValueError("missing-evidence control failed")

    cases = []
    for report, target in zip(reports[2:4], EXPECTED, strict=True):
        event = report["evidence"]
        evidence = report["wait_evidence"]
        if (
            evidence["id"] != "waits-" + event["trace"]
            or evidence["source"] != "pg_stat_activity+pg_blocking_pids"
        ):
            raise ValueError("wait citation cannot be resolved")
        samples = WaitSamples(evidence["blocked"], evidence["sleeping"], evidence["other"])
        rule = samples.supported_check()
        choice = Check(report["model_choice"]) if "model_choice" in report else None
        if report["status"] not in {"partial", "review"}:
            raise ValueError("invalid cancellation outcome")
        review = report["status"] == "review"
        if review:
            if choice is None or choice != rule:
                raise ValueError("review without matching samples")
            guide = GUIDES[choice.guide_code]
            if (
                report["guide"]
                != dict(id="pg-" + guide.code, version=1, title=guide.title, check=guide.check)
                or not isinstance(report["candidates"], list)
                or guide.code not in report["candidates"][:3]
                or not 0 < report["rrf_scores"][guide.code] <= 2 / 61 + 1e-8
                or report["audit"]
                != ["read_wait_samples", "model", "inspect_" + choice.lower(), "model"]
            ):
                raise ValueError("unsupported guide or tool history")
            cancellation_draft(report["unverified_model_draft"], choice)
        elif "unverified_model_draft" in report:
            raise ValueError("partial report contains a draft")
        cases.append(
            dict(
                expected=target,
                rule=rule,
                model=choice,
                draft_for_review=review,
                selected_guide_rank=report["candidates"].index(choice.guide_code) + 1
                if review
                else None,
            )
        )
    return {
        "corpus": GUIDE_SHA,
        "cases": cases,
        "code_only_correct": sum(t.guide_code == "57014" for t in EXPECTED),
        "wait_rule_correct": sum(c["rule"] == c["expected"] for c in cases),
        "model_choice_correct": sum(c["model"] == c["expected"] for c in cases),
        "correct_routes_with_draft": sum(
            c["draft_for_review"] and c["model"] == c["expected"] for c in cases
        ),
        "abstained_without_samples": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    args = parser.parse_args()
    try:
        with args.artifact.open("rb") as source:
            raw = source.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversize report")
        result = score([json.loads(line, object_pairs_hook=unique) for line in raw.splitlines()])
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        parser.error(f"Invalid cancellation artifact ({type(exc).__name__})")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
