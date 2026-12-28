"""Private HTTP contract for the same Strands workload on Compose and AgentCore."""

import asyncio
import json
import os
import time
from contextlib import closing
from threading import BoundedSemaphore
from uuid import UUID

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from stage2.evidence import Observation
from stage2.investigate import investigate
from stage2.providers import Bedrock, Local
from stage2.store import Index

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
capacity = BoundedSemaphore(2)
started = int(time.time())


def db_settings(cloud: bool) -> dict:
    if not cloud:
        return dict(
            host="db",
            dbname="pilot_lab",
            user="investigator",
            password=os.environ["PILOT_PASSWORD"],
        )
    if os.environ.get("ENABLE_BEDROCK") != "true":
        raise RuntimeError("cloud disabled")
    import boto3
    from botocore.config import Config

    with closing(
        boto3.client(
            "secretsmanager",
            region_name=os.environ["AWS_REGION"],
            config=Config(connect_timeout=3, read_timeout=8, retries={"total_max_attempts": 1}),
        )
    ) as client:
        secret = json.loads(
            client.get_secret_value(SecretId=os.environ["PILOT_SECRET_ARN"])["SecretString"]
        )
    if secret["username"] != "investigator":
        raise ValueError("wrong database role")
    return dict(
        host=os.environ["PILOT_DB_HOST"],
        dbname=os.environ["PILOT_DB_NAME"],
        user="investigator",
        password=secret["password"],
        sslmode="verify-full",
        sslrootcert="/app/rds-ca.pem",
    )


def execute(event: Observation) -> tuple[dict, int]:
    cloud = os.environ.get("PILOT_RUNTIME") == "agentcore"
    start = time.monotonic()
    with psycopg.connect(
        **db_settings(cloud),
        autocommit=True,
        connect_timeout=4,
        options="-c statement_timeout=4000 -c lock_timeout=1500",
    ) as db:
        # Claim once before inference. A worker crash leaves an auditable, non-retriable claim.
        inserted = db.execute(
            "INSERT INTO pilot.claims(trace) VALUES (%s) ON CONFLICT DO NOTHING",
            (UUID(event.trace),),
        )
        if inserted.rowcount != 1:
            return {"error": "duplicate_trace"}, 409
        with closing(Bedrock() if cloud else Local()) as models:
            index = Index(db, models.encoder, models.dimension, models.embed)
            if event.code != "00000":
                index.populate()
            report = asyncio.run(investigate(event, index, models))
            report["investigation_ms"] = round((time.monotonic() - start) * 1000)
            index.save(report)
            return report, 200


@app.get("/ping")
def ping():
    return {"status": "Healthy", "time_of_last_update": started}


def parse(raw: bytes) -> Observation:
    def unique(items: list) -> dict:
        if len(dict(items)) != len(items):
            raise ValueError("duplicate key")
        return dict(items)

    data = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != {"trace", "code", "elapsed_ms", "http_status"}:
        raise ValueError("unsupported fields")
    return Observation(**data)


@app.post("/invocations")
async def invoke(request: Request):
    # Only callable inside the isolated network or behind IAM-authenticated AgentCore.
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        return JSONResponse({"error": "json_required"}, status_code=415)
    if not capacity.acquire(blocking=False):
        return JSONResponse({"error": "busy"}, status_code=429)
    try:
        try:
            buf = bytearray()
            async with asyncio.timeout(4):
                async for chunk in request.stream():
                    if len(buf) + len(chunk) > 1024:
                        return JSONResponse({"error": "too_large"}, status_code=413)
                    buf.extend(chunk)
            event = parse(bytes(buf))
        except (ValueError, TypeError, RecursionError, TimeoutError):
            return JSONResponse({"error": "invalid_observation"}, status_code=422)
        try:
            response, status = await run_in_threadpool(execute, event)
            return JSONResponse(response, status_code=status)
        except Exception:
            return JSONResponse({"error": "investigation_unavailable"}, status_code=503)
    finally:
        capacity.release()
