"""A real, private HTTP service. Expose only SQLSTATE and measured request metadata."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from time import sleep

import psycopg
from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from opentelemetry.context import Context, get_current
from opentelemetry.trace import SpanKind

from stage2.evidence import Observation
from stage2.spans import record, remote_parent, start, trace_id
from stage2.waits import MAX_SAMPLES, WaitSamples

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def connect() -> psycopg.Connection:
    return psycopg.connect(
        host="db",
        dbname="pilot_lab",
        user="catalog_reader",
        connect_timeout=3,
        autocommit=True,
        options="-c statement_timeout=1200",
    )


def read_inventory(
    db: psycopg.Connection, parent: Context, deadline: bool
) -> tuple[Observation, dict]:
    """Measure the statement separately from connection setup and transaction cleanup."""
    db.execute("SET statement_timeout='400ms'" if deadline else "SET lock_timeout='180ms'")
    statement = (
        "SELECT available, pg_sleep(1) FROM public.inventory WHERE sku=1"
        if deadline
        else "SELECT available FROM public.inventory WHERE sku=1"
    )
    code = "00000"
    with start("inventory.read", SpanKind.CLIENT, parent) as query:
        try:
            if not db.execute(statement).fetchone():
                raise ValueError("missing inventory")
        except (psycopg.errors.QueryCanceled, psycopg.errors.LockNotAvailable) as exc:
            code = exc.sqlstate
    span = record(query)
    elapsed = round((span["end_ns"] - span["start_ns"]) / 1e6)
    return Observation(trace_id(query), code, elapsed, 200 if code == "00000" else 503), span


def sample_waits(observer: psycopg.Connection, pid: int) -> WaitSamples:
    """Sample only the catalog's own active backend. Keep no PIDs or SQL text."""
    blocked = sleeping = other = 0
    for _ in range(MAX_SAMPLES):
        sleep(0.02)
        row = observer.execute(
            """
            SELECT wait_event_type, wait_event, cardinality(pg_blocking_pids(pid))
            FROM pg_stat_activity
            WHERE pid=%s AND datname=current_database() AND usename=current_user
              AND state='active'
            """,
            (pid,),
        ).fetchone()
        if row is None:
            if blocked or sleeping or other:
                break
            continue
        kind, name, blockers = row
        if kind == "Lock" and name == "relation" and blockers > 0:
            blocked += 1
        elif kind == "Timeout" and name == "PgSleep" and blockers == 0:
            sleeping += 1
        else:
            other += 1
    return WaitSamples(blocked, sleeping, other)


def inventory(deadline: bool) -> tuple[Observation, dict]:
    with connect() as db:
        if not deadline:
            return read_inventory(db, get_current(), False)
        with connect() as observer, ThreadPoolExecutor(max_workers=1) as pool:
            pid = db.info.backend_pid
            task = pool.submit(read_inventory, db, get_current(), True)
            samples = sample_waits(observer, pid)
            event, query = task.result(timeout=2)
            if event.code == "57014":
                observer.execute(
                    """INSERT INTO pilot.wait_samples(trace,elapsed_ms,blocked,sleeping,other)
                       VALUES (%s,%s,%s,%s,%s)""",
                    (
                        event.trace,
                        event.elapsed_ms,
                        samples.blocked,
                        samples.sleeping,
                        samples.other,
                    ),
                )
            return event, query


def serve(header: str, deadline: bool) -> JSONResponse:
    try:
        parent = remote_parent(header)
    except ValueError:
        return JSONResponse({"error": "invalid parent"}, status_code=400)
    try:
        with start("catalog", SpanKind.SERVER, parent) as server:
            event, query = inventory(deadline)
        return JSONResponse(
            {"event": asdict(event), "spans": [record(server), query]},
            status_code=event.http_status,
        )
    except (psycopg.Error, TimeoutError, ValueError):
        return JSONResponse({"error": "database observation unavailable"}, status_code=503)


@app.get("/stock/deadline")
def deadline_stock(traceparent: str = Header()):
    return serve(traceparent, True)


@app.get("/stock")
def stock(traceparent: str = Header()):
    return serve(traceparent, False)
