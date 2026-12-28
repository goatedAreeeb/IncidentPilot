"""A real, private HTTP service. Expose only SQLSTATE and measured request metadata."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from time import monotonic, sleep
from uuid import uuid4

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from stage2.evidence import Observation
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


def timed_read(db: psycopg.Connection) -> Observation:
    """One fixed read. The same deadline can expire at two different wait events."""
    trace = uuid4().hex
    db.execute("SET statement_timeout='400ms'")
    start = monotonic()
    try:
        db.execute("SELECT available, pg_sleep(1) FROM public.inventory WHERE sku=1").fetchone()
    except psycopg.errors.QueryCanceled as exc:
        return Observation(trace, exc.sqlstate, round((monotonic() - start) * 1000), 503)
    return Observation(trace, "00000", round((monotonic() - start) * 1000), 200)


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


@app.get("/stock/deadline")
def deadline_stock():
    try:
        with connect() as db, connect() as observer, ThreadPoolExecutor(max_workers=1) as pool:
            pid = db.info.backend_pid
            task = pool.submit(timed_read, db)
            samples = sample_waits(observer, pid)
            event = task.result(timeout=2)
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
            return JSONResponse(asdict(event), status_code=event.http_status)
    except (psycopg.Error, TimeoutError):
        return JSONResponse({"error": "database observation unavailable"}, status_code=503)


@app.get("/stock")
def stock():
    trace = uuid4().hex
    code = "00000"
    try:
        with psycopg.connect(
            host="db", dbname="pilot_lab", user="catalog_reader", connect_timeout=3
        ) as db:
            db.execute("SET LOCAL lock_timeout='180ms'")
            db.execute("SET LOCAL statement_timeout='1200ms'")
            start = monotonic()
            try:
                amount = db.execute("SELECT available FROM public.inventory WHERE sku=1").fetchone()
                if not amount:
                    return JSONResponse({"error": "missing stock"}, status_code=500)
            except psycopg.errors.LockNotAvailable as exc:
                code = exc.sqlstate
                db.rollback()
            elapsed = round((monotonic() - start) * 1000)
    except psycopg.Error:
        return JSONResponse({"error": "database unavailable"}, status_code=503)
    item = Observation(trace, code, elapsed, 200 if code == "00000" else 503)
    return JSONResponse(asdict(item), status_code=item.http_status)
