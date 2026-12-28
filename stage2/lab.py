"""Exercise a real, reversible lock on the isolated laboratory inventory table only."""

import asyncio
import json
import os
from contextlib import closing
from time import perf_counter

import httpx
import psycopg

from stage2.evidence import Observation
from stage2.investigate import investigate
from stage2.providers import Local
from stage2.store import Index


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
    with (
        closing(Local()) as models,
        psycopg.connect(
            host="db",
            dbname="pilot_lab",
            user="investigator",
            password=os.environ["PILOT_PASSWORD"],
            autocommit=True,
            connect_timeout=3,
            options="-c statement_timeout=4000",
        ) as db,
    ):
        index = Index(db, models.encoder, models.dimension, models.embed)
        print(
            "PostgreSQL",
            db.info.server_version,
            "pgvector",
            db.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0],
            "new vectors",
            index.populate(),
            flush=True,
        )
        before, during, after = sample()
        for event in (before, during, after):
            start = perf_counter()
            report = asyncio.run(investigate(event, index, models))
            report["investigation_ms"] = round((perf_counter() - start) * 1000)
            index.save(report)
            print(json.dumps(report, sort_keys=True), flush=True)
            if event == during and report["status"] != "review":
                raise RuntimeError("no grounded draft from the live agent")
            if event != during and (report["audit"] or report["status"] != "healthy"):
                raise RuntimeError("unexpected investigation on control")


if __name__ == "__main__":
    run()
