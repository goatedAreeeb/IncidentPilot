# Accepted local design · 2026-12-25

These choices apply to the local MVP. The technical design and blueprint describe broader deployment and research options.

## ADR-001 · Reproduce incidents before introducing live integrations

**Accepted for IP-F01–03.** The local Docker engine was unavailable. A synchronous Python simulator allows clean offline runs and repeatable event times. Five logical services, two controls and three reversible fault functions share one process. The optional Compose runner packages this same process. PostgreSQL, distributed services, OpenTelemetry collectors and external log ingestion remain proposals.

- `run_scenario(Scenario, seed, stop=...)` uses independent seeded traffic and fault streams. Duration is 30 ten-second windows from logical 2026-01-01 00:00 UTC. Five requests per window traverse frontend → API → database, cache and upstream. At the selected ticks 2, 3 or 5 requests experience a fault. Durations are 4–9 windows. Normal traffic resumes after the injection interval. `stop_scenario(signal)` sets a caller-owned cancellation event. Ctrl+C also stops the CLI.
- Version and scenario plus seed define the replay ID. Trace and event IDs are derived deterministically. The label contains a distinct incident ID, family, affected service and half-open tick interval. A runtime investigation receives only normalized events and has a separate investigation ID. Join the two using the run ID in evaluation only.
- `ingest_events(records, run_id=...)` accepts at most 2,250 records. It enforces schema, identifier syntax, source, service, UTC conversion from offset-aware timestamps, finite bounded metrics, log codes and graph edges. Extra payload attributes are discarded. Unexpected outer keys, duplicates and cross-run records are rejected with index and reason. The demo requires a complete run and rejects inconsistent trace groups. No raw input quarantine is kept.
- Each local output file is replaced atomically. Files in a pair have no joint transaction. If interrupted, rerun and verify the manifest digest. The workflow reads bundled reviewed inputs, with no user-specified file paths. Git ignores artifacts, environment files and the local history directory. Outputs stay on the local disk until the operator removes them.

Evidence is in the replay, ingestion, regression and window tests. See ADR-005 for local job isolation. Revisit persistent storage before adding authentic telemetry. Revert to the documented generator and config revision to reproduce a dataset.

## ADR-002 · Rank service evidence explicitly

**Accepted for IP-F03–04.** Threshold and per-service Isolation Forest share causal windows. The threshold drives the demo per the [experiment](../experiments/LOCAL_MVP.md). The application evaluates the first confirmed episode. Additional episodes result in a partial report. Each service receives up to 0.20 for early onset, 0.40 for a local error, 0.25 for a failing direct caller on the same trace and 0.15 scaled by error fraction. Ties use onset tick then service name. This is a heuristic score. The policy abstains without a sustained alert or local error evidence.

A learned ranker needs a larger corpus with less distinctive symptoms. The caller-edge ablation currently ties the full rule. Revisit the weights on a new development protocol when ambiguous cases exist. The disabled-topology variant remains available for comparison.

## ADR-003 · Coordinate read-only tools with typed transitions

**Accepted for IP-F05–09.** No LLM, dynamic plugin, network connector or command execution is involved. The fixed policy runs detection, ranks affected services, resolves supporting and counterexample event IDs, searches a reviewed corpus for the lead, then emits a structured result. The evidence index belongs to one run. At most eight calls and a two-second cooperative deadline are enforced before and after reads. There are zero retries. A blocking OS read cannot be preempted in this design. Prohibit remote adapters until independently cancellable timeouts exist.

- Four original passages have stable IDs, versions and hashes. Retrieval fuses BM25 and sparse TF-IDF cosine ranks by adding 1/(60 + rank). It returns at most two positive matches and the report selects the first. A pinned corpus hash rejects altered instructions before search. No passage can issue tool requests. Dense neural search remains optional.
- Unknown tools, malformed arguments and cross-run IDs fail closed. Unavailable data, timeouts, invalid citations or step exhaustion stop the investigation with an explicit reason. Reports list only verified hypotheses. The static report links to embedded escaped records. Its HTML uses no scripts or remote assets.
- One optional decision replays a fully open circuit on the first alert window for the lead dependency. It counts failed attempts avoided and healthy attempts lost. No fallback is assumed. The CLI reconstructs the proposal and requires its action ID, scenario, seed and explicit decision. It records the first decision and result in one SQLite transaction. The same key returns the same receipt and conflicting decisions fail. The local operator is trusted. Deleting the ledger also removes retry protection. This is a single-user simulation with no production action path.

Contract and integration tests exercise rejection, scope, evidence, malicious corpus replacement, expiry, failure and retry semantics. Omit the decision command to keep the demo report-only. See ADR-005 for session-scoped decisions.

## ADR-005 - One loopback process for interactive replay and investigation

**Accepted locally for IP-F01 and IP-F06 through IP-F09.** The operator needs to follow individual events on the timeline, inspect failures and decide on a bounded simulation without manually copying identifiers. `serve` starts a single FastAPI process. Checked-in browser modules call typed JSON routes on the same origin. The static HTML report remains usable without optional dependencies.

- An in-memory registry owns one bounded workspace per random session token. A lock serializes admission, idempotency checks and state publication. Workers run replay and investigation outside this lock. There are no disk paths or commands in job inputs. Late results cannot replace a cancelled or timed-out state. Workers occupy a slot until they actually exit.
- The HTTP adapter separates request IDs from deterministic replay IDs. Both interfaces call the same investigation and citation verifier. Only a scoped job can supply a cited source. The API omits fault labels, raw uploads and filesystem information. The UI uses text nodes for diagnostic content.
- The operator reviews the target and window. Decisions use a per-session lock, a new verification of the proposal and the same transactional ledger as the CLI. A random session scope separates action IDs across workspaces. A second identical replay in the same session shares the first decision. Ending a session cannot undo a decision already admitted.
- Session creation is unauthenticated. State vanishes on shutdown, apart from the SQLite receipt history and explicit downloads. This avoids a separate database or broker for the local demonstration. Do not use multiple server processes. Reconsider identity, shared state, retention, independent worker timeouts and audit recovery before any shared deployment.

[Contract](API_CONTRACT.md) and [measured HTTP comparison](../experiments/CONSOLE.md). Stop the server and use the offline CLI for rollback. Preserve the ledger. The server cannot restore sessions from it.
