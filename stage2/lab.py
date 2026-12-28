"""Exercise a real, reversible lock on the isolated laboratory inventory table only."""

import json
import os
from dataclasses import asdict

import httpx
import psycopg

from stage2.evidence import Observation


def observe() -> Observation:
    reply = httpx.get("http://catalog:8081/stock", timeout=6, trust_env=False)
    event = Observation(**reply.json())
    if reply.status_code != event.http_status:
        raise ValueError("HTTP evidence mismatch")
    return event


def sample() -> tuple[Observation, Observation, Observation]:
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
        finally:
            db.rollback()
    after = observe()
    if (before.code, during.code, after.code) != ("00000", "55P03", "00000"):
        raise RuntimeError("expected healthy, contested and recovered reads")
    return before, during, after


def run() -> None:
    before, during, after = sample()
    endpoint = "http://investigator:8080/invocations"
    for event in (before, during, after):
        result = httpx.post(endpoint, json=asdict(event), timeout=165, trust_env=False)
        result.raise_for_status()
        report = result.json()
        print(json.dumps(report, sort_keys=True), flush=True)
        if report["evidence"] != asdict(event):
            raise RuntimeError("mismatched observation")
        if event == during and (
            report["status"] != "review"
            or report["guide"]["id"] != "pg-55P03"
            or report["audit"] != ["model", "tool", "model"]
        ):
            raise RuntimeError("no grounded draft from the live agent")
        if event != during and (report["audit"] or report["status"] != "healthy"):
            raise RuntimeError("unexpected investigation on control")
    duplicate = httpx.post(endpoint, json=asdict(during), timeout=10, trust_env=False)
    if duplicate.status_code != 409:
        raise RuntimeError("duplicate trace was not rejected")


if __name__ == "__main__":
    run()
