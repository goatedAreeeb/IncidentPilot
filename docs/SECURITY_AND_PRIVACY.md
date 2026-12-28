# IncidentPilot — Security, Privacy and Responsible Use

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Stage 2 boundaries

The disposable catalog samples only its own request backend. Its role can read inventory and insert bounded counters. The investigator cannot list these counters. A database function restricted to the investigator resolves a claimed UUID and elapsed time only while the report is outstanding. No caller can submit counters via HTTP. A random trace is a correlation key, not proof of identity. This testbed assumes trusted internal callers. The cloud image has no wait collector and returns a partial result for cancellations.

The [Stage 2 runtime](STAGE_2.md) accepts a four-field observation on a private network. It rejects raw logs, free text, additional keys and unknown codes. The lab's read-only tool cannot access the fault fixture or choose a destination. The application stores trace claims, guide vectors and reports under a dedicated role. The runtime cannot list prior reports. Model prose is untrusted even after filtering. CI artifacts contain only controlled lab observations and public development rankings. Do not publish real customer traces in this workflow. The offline cloud checks do not establish IAM isolation in an actual account.

## Offline simulator scope and assets

The original simulator uses only deterministic synthetic data. Trust is limited to one local operator with filesystem access. The [local design](LOCAL_ARCHITECTURE.md) defines the allowlists, hashes and cooperative deadlines. Only the optional loopback server listens for HTTP in this mode. The simulator has no external model provider or shell execution adapter. Primary assets include user inputs, dataset source/licensing metadata, model/experiment artifacts, app credentials and request logs. A portfolio demo is not validated for irreversible, production or safety-critical decisions.

### Project-specific guardrails

Ingestion redaction; read-only allowlisted tools; explicit simulated-action approval; reject prompt injection; no shell execution; scope privileged diagnostic data by session; fixed step/time budgets.

## Local HTTP trust boundary

- Bind to `127.0.0.1` and use a single trusted machine. Do not forward the port or run behind a proxy. The console rejects unexpected hosts and cross-origin browser requests. It disables proxy headers, access logs and third-party scripts. It serves a fixed asset list. Generated files and the ledger have no download route.
- The server creates anonymous workspaces. Access requires a bearer token, which the browser stores with replay references and synthetic input settings in tab session storage. Duplicating a browser tab can copy that access. Anyone with the token can see and decide on that session's proposals. This does not authenticate people or isolate hostile local processes.
- End a session when finished. Idle expiry revokes API access after 30 minutes. Previously rendered material or downloaded JSON can remain visible locally. A session end clears console history. The ledger persists on disk under the local operator's control. It contains action receipts and synthetic trace IDs. It cannot establish a human signer's identity.
- Request validation, finite worker slots, cooperative deadlines and per-session quotas limit ordinary mistakes and retries. They do not defend against a hostile local process exhausting resources. Dependency and release review remain open. See the [limits and error contract](API_CONTRACT.md).

## Threat and abuse cases

| Threat | Control |
| --- | --- |
| Input poisoning or malicious text/files | Schema/type/size validation; treat retrieved/uploaded content as untrusted; decode in bounded context. |
| Unauthorized data access | Restrict records and artifacts by owner/scope; enforce authorization on reads and writes; avoid arbitrary path handling. |
| Credential disclosure | Environment-based secrets, ignore local .env files, sanitize logs/errors, no secrets in Git or examples. |
| Exhaustion and retries | Bounded input length, queue/compute limits, timeouts, rate limits and safe retry/idempotency behavior. |
| Model/data misuse | Document source license, model limitations and data provenance; no hidden test tuning or misleading outputs. |
| Dangerous or expensive external action | Mock/local defaults; explicit approval and budget before paid providers, publication or infrastructure changes. |

### Additional project risk controls

| Risk | Mitigation |
| --- | --- |
| Synthetic RCA may not generalize | Use independent replay families and clearly label simulation; avoid production claims. |
| Agent hallucinated evidence | Validate source IDs and claims, permit abstention, manually audit sample reports. |
| Sensitive telemetry | Redact at ingestion, never commit raw employer logs, restrict access. |
| Overbuilt infrastructure | Make detector + replay + benchmark the first vertical slice; defer remote connectors. |

## Data handling and retention

- Collect only necessary fields, use non-sensitive fixtures, and redact private/user inputs from diagnostics.
- Keep restricted raw data and model weights outside Git; check right to use and redistribute datasets, outputs and dependencies.
- Define artifact retention and deletion behavior before public/hosted deployment. Use per-session or tenant scopes where meaningful.
- Do not retain raw uploaded inputs by default unless needed and explicitly documented.
- Separate developer-only dashboards/benchmark controls from any public demo, and avoid exposing internal paths.

## Release security checklist

At revision `81cde97`, a local check of the nine commits reachable from the study branch inspected 113 distinct file blobs. It found no matching private-key headers, common token prefixes, embedded credential URLs, high-risk binary extensions or raw data paths. This pattern check does not rule out secrets. It excludes other branches and temporary CI artifacts. The Windows installation matched 42 evaluation and API package pins. Chromium test dependencies were installed on the Linux runner. A vulnerability audit and license review remain open.

- [x] Local trust assumptions documented and session-scoped routes tested.
- [ ] Input and artifact references validated; bounded errors and no stack trace to clients.
- [ ] Secret scan and dependency/vulnerability review performed before publication.
- [ ] Restricted artifacts absent from Git history and public demo.
- [x] Local guardrails exercised by the [tool tests](../tests/contract/test_tools.py), [API tests](../tests/contract/test_console.py), [ingestion tests](../tests/contract/test_ingest.py) and [approval tests](../tests/integration/test_approval.py).
- [ ] No automatic paid calls, unapproved pushes, production changes or publication.
- [x] Known limitations and responsible-use scope visible.
