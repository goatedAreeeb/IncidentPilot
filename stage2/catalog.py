"""A real, private HTTP service. Expose only SQLSTATE and measured request metadata."""

from dataclasses import asdict
from time import monotonic
from uuid import uuid4

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from stage2.evidence import Observation

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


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
