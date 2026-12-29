"""Run after stopping Ollama in the disposable lab. No provider credentials or model mocks."""

import json
from uuid import uuid4

import httpx

from stage2.lab import sample

ENDPOINT = "http://investigator:8080/invocations"


def run() -> None:
    before, lock, blocked, delayed, recovery, _ = sample()
    missing = dict(blocked["event"], trace=uuid4().hex)
    cases = [
        (before["event"], "no_error", None),
        (lock["event"], "model_unavailable", None),
        (blocked["event"], "model_unavailable", "LOCK"),
        (delayed["event"], "model_unavailable", "DELAY"),
        (recovery["event"], "no_error", None),
        (missing, "missing_wait_samples", None),
    ]
    results = []
    with httpx.Client(timeout=15, trust_env=False) as client:
        for event, reason, rule in cases:
            response = client.post(ENDPOINT, json=event)
            if response.status_code != 200:
                raise RuntimeError("missing outage report")
            report = response.json()
            expected = "healthy" if reason == "no_error" else "partial"
            audit = ["read_wait_samples"] if event["code"] == "57014" else []
            if (
                report["evidence"] != event
                or report["status"] != expected
                or report["reason"] != reason
                or report["audit"] != audit
                or report.get("wait_rule") != rule
                or any(
                    field in report
                    for field in ("model_choice", "guide", "unverified_model_draft", "candidates")
                )
                or ("wait_evidence" in report) != bool(rule)
                or (rule and report["wait_evidence"]["id"] != "waits-" + event["trace"])
            ):
                raise RuntimeError("outage evidence contract failed")
            results.append(
                dict(
                    code=event["code"],
                    reason=reason,
                    rule=rule,
                    elapsed_ms=report["investigation_ms"],
                )
            )
        if client.post(ENDPOINT, json=blocked["event"]).status_code != 409:
            raise RuntimeError("outage duplicate accepted")
    print(json.dumps(dict(cases=results, duplicate_status=409)))


if __name__ == "__main__":
    run()
