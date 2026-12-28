"""Compare wait evidence under identical statement deadlines inside the lab."""

import json
import os
from dataclasses import asdict
from uuid import uuid4

import httpx
import psycopg

from stage2.evidence import Observation
from stage2.paths import TEST, TRAIN, validate_path


def observe(route: str = "") -> dict:
    reply = httpx.get("http://checkout:8082/checkout" + route, timeout=8, trust_env=False)
    body = reply.json()
    if route == "/budget":
        if (
            reply.status_code != 504
            or set(body) != {"spans", "reason"}
            or body["reason"] != "catalog_read_timeout"
        ):
            raise ValueError("expected a bounded read timeout")
        validate_path(body["spans"], None)
    else:
        event = Observation(**body["event"])
        if reply.status_code != event.http_status or set(body) != {"event", "spans"}:
            raise ValueError("HTTP evidence mismatch")
        validate_path(body["spans"], event)
    return body


def sample() -> tuple[dict, ...]:
    before = observe()
    # Fixed host, role and table. No DSN from an operator, model or request.
    with psycopg.connect(
        host="db",
        dbname="pilot_lab",
        user="lock_fixture",
        password=os.environ["FIXTURE_PASSWORD"],
        connect_timeout=3,
    ) as db:
        try:
            db.execute("SET LOCAL idle_in_transaction_session_timeout='5s'")
            db.execute("LOCK TABLE public.inventory IN ACCESS EXCLUSIVE MODE NOWAIT")
            during = observe()
            blocked = observe("/deadline")
            timeout = observe("/budget")
        finally:
            db.rollback()
    delayed = observe("/deadline")
    after = observe()
    events = (before, during, blocked, delayed, after)
    if tuple(e["event"]["code"] for e in events) != ("00000", "55P03", "57014", "57014", "00000"):
        raise RuntimeError("unexpected PostgreSQL observation sequence")
    return *events, timeout


def run() -> None:
    controls = [observe() for _ in range(TRAIN + TEST)]
    if any(c["event"]["code"] != "00000" for c in controls):
        raise RuntimeError("unhealthy baseline")
    *observations, timeout = sample()
    print(
        json.dumps(dict(train=controls[:TRAIN], test=controls[TRAIN:], timeout=timeout)), flush=True
    )
    paths = {row["event"]["trace"]: row["spans"] for row in observations}
    before, during, blocked, delayed, after = (Observation(**row["event"]) for row in observations)
    # A negative control reuses the measurements but has no matching trace.
    unknown = Observation(uuid4().hex, blocked.code, blocked.elapsed_ms, blocked.http_status)
    expected = {blocked.trace: "LOCK", delayed.trace: "DELAY"}
    endpoint = "http://investigator:8080/invocations"
    failures = []
    for event in (before, during, blocked, delayed, after, unknown):
        result = httpx.post(endpoint, json=asdict(event), timeout=165, trust_env=False)
        result.raise_for_status()
        report = result.json()
        if event != unknown:
            report["spans"] = paths[event.trace]
        print(json.dumps(report, sort_keys=True), flush=True)
        if report["evidence"] != asdict(event):
            raise RuntimeError("mismatched observation")
        if event == during and (
            report["status"] != "review"
            or report["guide"]["id"] != "pg-55P03"
            or report["audit"] != ["model", "tool", "model"]
        ):
            failures.append("lock timeout")
        if event.code == "00000" and (report["audit"] or report["status"] != "healthy"):
            raise RuntimeError("unexpected investigation on control")
        if event == unknown and (
            report["status"] != "partial"
            or report["reason"] != "missing_wait_samples"
            or report["audit"] != ["read_wait_samples"]
            or any(k in report for k in ("guide", "wait_evidence", "unverified_model_draft"))
        ):
            raise RuntimeError("unscoped diagnostic returned")
        if event.trace in expected:
            target = expected[event.trace]
            guide_id = "pg-55P03" if target == "LOCK" else "pg-57014"
            if (
                report["status"] != "review"
                or report.get("model_choice") != target
                or report["audit"]
                != ["read_wait_samples", "model", "inspect_" + target.lower(), "model"]
                or report["wait_evidence"]["id"] != "waits-" + event.trace
                or report["guide"]["id"] != guide_id
                or report["rrf_scores"][guide_id[3:]] <= 0
                or not report["unverified_model_draft"]
            ):
                failures.append(target)
    duplicate = httpx.post(endpoint, json=asdict(during), timeout=10, trust_env=False)
    if duplicate.status_code != 409:
        raise RuntimeError("duplicate trace was not rejected")
    if failures:
        raise RuntimeError("unsupported or incomplete investigations " + ", ".join(failures))


if __name__ == "__main__":
    run()
