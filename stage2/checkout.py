"""A credential-free caller with a fixed upstream and a shorter read budget control."""

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry.context import Context
from opentelemetry.trace import SpanKind

from stage2.evidence import Observation
from stage2.paths import validate_path
from stage2.spans import PROPAGATOR, record, start

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


async def request_stock(*, deadline: bool = False, short: bool = False) -> JSONResponse:
    url = "http://catalog:8081/stock" + ("/deadline" if deadline else "")
    event = None
    downstream = []
    with start("checkout", SpanKind.SERVER, Context()) as root:
        async with httpx.AsyncClient(trust_env=False) as client:
            with start("catalog.http", SpanKind.CLIENT) as call:
                headers: dict[str, str] = {}
                PROPAGATOR.inject(headers)
                try:
                    response = await client.get(
                        url, headers=headers, timeout=httpx.Timeout(4, read=0.060 if short else 4)
                    )
                    body = response.json()
                    event = Observation(**body["event"])
                    downstream = body["spans"]
                    if response.status_code != event.http_status or type(downstream) is not list:
                        raise ValueError("catalog status mismatch")
                except httpx.ReadTimeout:
                    pass
                except (httpx.HTTPError, ValueError, TypeError, KeyError):
                    return JSONResponse({"error": "invalid upstream evidence"}, status_code=502)
    spans = [record(root), record(call), *downstream]
    try:
        validate_path(spans, event)
    except ValueError:
        return JSONResponse({"error": "invalid trace"}, status_code=502)
    if event is None:
        return JSONResponse({"spans": spans, "reason": "catalog_read_timeout"}, status_code=504)
    return JSONResponse({"event": body["event"], "spans": spans}, status_code=event.http_status)


@app.get("/checkout")
async def checkout():
    return await request_stock()


@app.get("/checkout/deadline")
async def deadline():
    return await request_stock(deadline=True)


@app.get("/checkout/budget")
async def budget():
    return await request_stock(short=True)
