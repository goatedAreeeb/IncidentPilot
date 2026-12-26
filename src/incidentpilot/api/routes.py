"""Loopback HTTP transport. Synthetic fixtures only, with no arbitrary file routes."""

import asyncio
import json
import logging
import re
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from incidentpilot.api.contracts import (
    Access,
    ApprovalInput,
    Contract,
    ErrorBody,
    Evidence,
    Health,
    Identifier,
    InvestigationInput,
    InvestigationStatus,
    Page,
    Problem,
    Receipt,
    RunInput,
    RunStatus,
)
from incidentpilot.api.settings import BODY_TIMEOUT, DEFAULT_LIMITS, MAX_BODY_BYTES, VERSION, Limits
from incidentpilot.api.workspace import Failure, Registry, uid
from incidentpilot.approval.policy import check_ledger
from incidentpilot.config import ROOT
from incidentpilot.detection.baseline import read_config
from incidentpilot.retrieval.hybrid import read_corpus

log = logging.getLogger(__name__)
WEB = ROOT / "web" / "console"
BEARER = HTTPBearer(auto_error=False)
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{8,64}$")]


def authorize(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]) -> str:
    if not credentials or not re.fullmatch(r"[A-Za-z0-9_-]{43}", credentials.credentials):
        raise Failure(401, "SESSION_REQUIRED", "Start a new local session.")
    return credentials.credentials


Token = Annotated[str, Depends(authorize)]


def error(request: Request, exc: Failure) -> JSONResponse:
    payload = ErrorBody(
        error=Problem(
            code=exc.code,
            message=exc.message,
            request_id=request.state.request_id,
            retryable=exc.status in (408, 429, 503),
        )
    )
    return JSONResponse(payload.model_dump(), status_code=exc.status)


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate field")
    return data


async def validate(request: Request) -> None:
    headers = request.headers
    host = headers.get("host", "")
    if not re.fullmatch(r"(127\.0\.0\.1|localhost)(:[0-9]{1,5})?", host):
        raise Failure(403, "FORBIDDEN", "Loopback host required.")
    if headers.get("origin", f"http://{host}") != f"http://{host}" or headers.get(
        "sec-fetch-site", "none"
    ) not in ("same-origin", "none"):
        raise Failure(403, "FORBIDDEN", "Same-origin access required.")
    for name in (
        "host",
        "origin",
        "sec-fetch-site",
        "authorization",
        "content-length",
        "idempotency-key",
        "content-type",
    ):
        if len(headers.getlist(name)) > 1:
            raise Failure(400, "AMBIGUOUS_INPUT", "Duplicate request headers.")
    length = headers.get("content-length", "0")
    if "transfer-encoding" in headers or not re.fullmatch(r"[0-9]{1,10}", length):
        raise Failure(400, "INVALID_LENGTH", "Provide a fixed content length.")
    if int(length) > MAX_BODY_BYTES or len(request.scope["query_string"]) > 512:
        raise Failure(413, "TOO_LARGE", "Request exceeds local limits.")
    if len(request.query_params.multi_items()) != len(request.query_params):
        raise Failure(400, "AMBIGUOUS_INPUT", "Duplicate query parameters.")
    allowed_query: set[str] = set()
    if request.method == "GET":
        if request.url.path == "/v1/incidents":
            allowed_query = {"status", "cursor", "limit"}
        elif request.url.path.startswith("/v1/evidence/"):
            allowed_query = {"job_id"}
    if request.query_params.keys() - allowed_query:
        raise Failure(422, "VALIDATION_ERROR", "Unexpected query parameter.")
    if request.method != "POST":
        if int(length):
            raise Failure(400, "UNEXPECTED_BODY", "This method takes no body.")
        return
    if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise Failure(415, "JSON_REQUIRED", "Send a JSON object.")
    try:
        async with asyncio.timeout(BODY_TIMEOUT):
            raw = await request.body()
        if len(raw) != int(length) or not isinstance(
            json.loads(raw, object_pairs_hook=unique_object), dict
        ):
            raise ValueError
    except TimeoutError as exc:
        raise Failure(408, "TIMEOUT", "Request body timed out.") from exc
    except (ValueError, RecursionError) as exc:
        raise Failure(
            422, "VALIDATION_ERROR", "Expected a single JSON object with unique keys."
        ) from exc


async def sweep(registry: Registry) -> None:
    while True:
        await asyncio.sleep(1)
        registry.sweep()


def create_app(limits: Limits = DEFAULT_LIMITS) -> FastAPI:
    registry = Registry(limits)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        cleanup = asyncio.create_task(sweep(registry))
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
            await asyncio.to_thread(registry.close)

    app = FastAPI(
        title="IncidentPilot local console",
        version=VERSION,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
        redirect_slashes=False,
        responses={
            code: {"model": ErrorBody}
            for code in (400, 401, 403, 404, 408, 409, 413, 415, 422, 429, 500, 503)
        },
    )

    @app.middleware("http")
    async def boundary(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request.state.request_id = uid()
        try:
            await validate(request)
            response = await call_next(request)
        except Failure as exc:
            response = error(request, exc)
        except Exception as exc:
            log.warning("request %s failed (%s)", request.state.request_id, type(exc).__name__)
            response = error(request, Failure(500, "INTERNAL_ERROR", "Local request failed."))
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Request-ID": request.state.request_id,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            }
        )
        return response

    @app.exception_handler(Failure)
    async def domain_error(request: Request, exc: Failure) -> Response:
        return error(request, exc)

    @app.exception_handler(RequestValidationError)
    async def bad_input(request: Request, exc: RequestValidationError) -> Response:
        return error(request, Failure(422, "VALIDATION_ERROR", "Input failed schema validation."))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> Response:
        return error(request, Failure(exc.status_code, "ROUTE_ERROR", "Unknown route or method."))

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index() -> HTMLResponse:
        return HTMLResponse((WEB / "index.html").read_text(encoding="utf8"))

    @app.get("/console.css", include_in_schema=False)
    def stylesheet() -> Response:
        return Response((WEB / "console.css").read_bytes(), media_type="text/css")

    @app.get("/console.js", include_in_schema=False)
    def script() -> Response:
        return Response((WEB / "console.js").read_bytes(), media_type="text/javascript")

    @app.get("/client.mjs", include_in_schema=False)
    def client_script() -> Response:
        return Response((WEB / "client.mjs").read_bytes(), media_type="text/javascript")

    @app.get("/health")
    def health() -> Health:
        return Health(status="ok", version=VERSION)

    @app.get("/ready")
    def ready() -> Health:
        try:
            read_config()
            read_corpus()
            check_ledger()
            if not all(
                (WEB / name).is_file()
                for name in ("console.css", "console.js", "client.mjs", "index.html")
            ):
                raise FileNotFoundError
        except (OSError, ValueError, sqlite3.Error) as exc:
            raise Failure(503, "NOT_READY", "A local dependency is unavailable.") from exc
        return Health(status="ready", version=VERSION)

    @app.post("/v1/sessions", status_code=201)
    def start_session(body: Contract) -> Access:
        return registry.create()

    @app.delete("/v1/sessions/current", status_code=204)
    def end_session(token: Token) -> Response:
        registry.end(token)
        return Response(status_code=204)

    @app.post("/v1/scenarios/runs", status_code=202)
    def submit(body: RunInput, token: Token, key: IdempotencyKey) -> RunStatus:
        return registry.submit_run(token, key, body)

    @app.get("/v1/scenarios/runs/{run_id}")
    def status(run_id: Identifier, token: Token) -> RunStatus:
        return registry.run(token, run_id)

    @app.delete("/v1/scenarios/runs/{run_id}")
    def cancel(run_id: Identifier, token: Token) -> RunStatus:
        return registry.run(token, run_id, cancel=True)

    @app.get("/v1/incidents")
    def incidents(
        token: Token,
        status: Literal["open"] = "open",
        cursor: Identifier | None = None,
        limit: Annotated[int, Query(ge=1, le=20)] = 5,
    ) -> Page:
        return registry.incidents(token, cursor, limit)

    @app.post("/v1/incidents/{incident_id}/investigations", status_code=202)
    def diagnose(
        incident_id: Identifier, body: InvestigationInput, token: Token, key: IdempotencyKey
    ) -> InvestigationStatus:
        return registry.submit_job(token, key, incident_id, body)

    @app.get("/v1/investigations/{job_id}")
    def job(job_id: Identifier, token: Token) -> InvestigationStatus:
        return registry.job(token, job_id)

    @app.delete("/v1/investigations/{job_id}")
    def cancel_job(job_id: Identifier, token: Token) -> InvestigationStatus:
        return registry.job(token, job_id, cancel=True)

    @app.get("/v1/evidence/{event_id}")
    def evidence(event_id: Identifier, job_id: Identifier, token: Token) -> Evidence:
        return registry.evidence(token, job_id, event_id)

    @app.post("/v1/actions/{action_id}/approval")
    def approval(action_id: Identifier, body: ApprovalInput, token: Token) -> Receipt:
        return registry.approve(token, action_id, body)

    return app
