# IncidentPilot local interfaces

**Implemented in 0.2.0** for synthetic data on one trusted workstation.

## Command line

The [CLI](../README.md) supports offline workflows. `demo` returns a run ID, status, reason, lead, optional proposal and output paths. A report includes the investigation ID, alerts, ranked hypotheses, cited records, runbook, audit and version metadata. `replay` separately emits the evaluation manifest. `evaluate` emits metrics and a filename. `decide` requires the explicit decision and a matching action ID and returns a receipt. Usage errors exit 2, validation and runtime errors exit 1, cancellation exits 130. Report generation exits 0 even for a partial result. Check the status field.

## Loopback HTTP

`python -m incidentpilot serve` starts one process at [127.0.0.1:8000](http://127.0.0.1:8000/). The port can be changed within 1024-65535. [OpenAPI](http://127.0.0.1:8000/openapi.json) describes the typed request and response schemas. Application code is in [routes](../src/incidentpilot/api/routes.py), [contracts](../src/incidentpilot/api/contracts.py) and the [workspace](../src/incidentpilot/api/workspace.py).

| Method | Path | Request and successful result |
| --- | --- | --- |
| GET | `/health` | 200 with status and version. Liveness only. |
| GET | `/ready` | 200 after checking detector configuration, reviewed corpus, console files and SQLite write access. 503 on failure. |
| POST | `/v1/sessions` | Send `{}`. Returns 201 with a random bearer token and `idle_seconds`. |
| DELETE | `/v1/sessions/current` | Returns 204 and ends access to jobs, results and citations. |
| POST | `/v1/scenarios/runs` | Send `{"scenario_id":"db-pool","seed":42}` and an idempotency key. Returns 202 with the request's `run_id` and status. |
| GET or DELETE | `/v1/scenarios/runs/{run_id}` | Returns 200 with the current replay state. DELETE requests cancellation. |
| GET | `/v1/incidents` | Returns 200 with `items` and `next_cursor`. Optional `status=open`, `limit` from 1 to 20 (default 5), and an incident ID as `cursor`. |
| POST | `/v1/incidents/{incident_id}/investigations` | Send `{}` for defaults or `{"policy_id":"triage-v1","max_steps":8}` and an idempotency key. Returns 202 with `job_id`, `incident_id` and status. |
| GET or DELETE | `/v1/investigations/{job_id}` | Returns 200 with the current status, error, verified report and decision receipt when available. DELETE requests cancellation. |
| GET | `/v1/evidence/{event_id}?job_id={job_id}` | Returns 200 with one normalized record cited in that job's report. |
| POST | `/v1/actions/{action_id}/approval` | Supply `job_id` and `decision` (`approve` or `decline`). Returns 200 with the immutable local receipt. |

### Inputs and ownership

- Obtain a session before using the remaining `/v1/` routes. Send `Authorization: Bearer <token>` in a header. Never place the token in a URL. Session creation is anonymous. Any client that possesses the token can use that session.
- POST bodies must be JSON objects with unique fields, `Content-Type: application/json` and fixed length up to 2,048 bytes. The body deadline is three seconds. GET and DELETE take no body. Queries are limited to 512 bytes. Duplicate query names, unrecognized fields and non-loopback origins are rejected.
- Choose `db-pool`, `cache-down`, `upstream-timeout`, `normal` or `noisy-normal`. Seed is an integer from 0 to 4294967295. The only policy is `triage-v1` with an integer tool limit of 1 through 8. Resource IDs contain 32 lowercase hexadecimal characters.
- The random `run_id` in the run response identifies the request. Its stable `replay_id` equals the CLI run ID and the `run_id` inside telemetry and reports. Neither a stable ID nor a guessed job ID grants access.

### State and retries

The `Idempotency-Key` header on replay and investigation submissions accepts 8-64 ASCII letters, digits, underscores and hyphens. Retrying the same operation and arguments in that session returns the existing resource even after cancellation. Reusing a key for different input gives 409. Use a fresh key for a new attempt. The dashboard retries a dropped submission once with the original key.

Poll until `queued` or `running` becomes `succeeded`, `cancelled` or `failed`. A cancelled task cannot publish a late result. Deleting a terminal task leaves its outcome unchanged. A failed task carries `JOB_FAILED` or `JOB_TIMEOUT`. The job deadline is ten seconds including queuing. Checks are cooperative and cannot interrupt a blocked OS read. See [limits](../src/incidentpilot/api/settings.py).

A successful replay returns the dependency graph and 150 service windows with latency, error rate and alert flags. Only a sustained alert creates an incident. The list returns open incidents in replay submission order, starting after the cursor. A null `next_cursor` marks the last page. Refresh from the beginning after concurrent runs finish.

A successful investigation can be `complete`, `partial` or `abstained`. Inspect `report.status`, `reason` and `audit` before interpreting hypotheses. Only a complete eligible report can propose a simulation. A decision must match the requesting session, job and action. The action ID is the retry key for decisions. Replaying identical evidence within a session returns the existing receipt. A conflicting choice gives 409. Decline stores a null simulation. Approval simulates one window. The CLI and each new session use different decision scopes.

Eight sessions share two workers and eight total queued or running tasks. Per-session budgets are eight replays and sixteen investigations, including terminal tasks. On idle expiry after 1,800 seconds, session end or server restart, in-memory history and access are lost. The SQLite audit ledger persists. An accepted decision can finish its transaction during session teardown.

## Application errors

```json
{"error":{"code":"VALIDATION_ERROR","message":"Input failed schema validation.","request_id":"00000000000000000000000000000000","retryable":false}}
```

The response header `X-Request-ID` matches the application error ID. The example uses a placeholder ID. Malformed wire requests and Uvicorn connection limits can fail before application middleware runs.

| Status | Action |
| --- | --- |
| 400, 413, 415, 422 | Correct the request framing, size, content type or schema. |
| 401, 403 | Start a new session if expired or check the local origin. |
| 404, 405 | Check the resource, session scope, route and HTTP method. |
| 409 | Check the original submission key or saved decision. |
| 408, 429, 503 | Check timeouts, capacity and readiness. Retry safely with the original key after recovery. |
| 500 | Inspect the local error category using the request ID. |

The [HTTP tests](../tests/contract/test_console.py) use ephemeral loopback ports and disposable ledgers. The [JavaScript journey](../tests/e2e/console_flow.mjs) runs through those tests. See [operations](DEPLOYMENT_AND_OPERATIONS.md) for smoke checks and limits.
