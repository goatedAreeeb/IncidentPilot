# IncidentPilot — Technical Design

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Separate Stage 2 runtime

The [service and runtime design](STAGE_2.md) describes the separate Strands application, pgvector store, local model server and proposed private hosting. Its HTTP and data boundaries are independent of the offline console.

The [cancellation path](../stage2/investigate.py) uses a typed wait summary collected at query time. The model selects a diagnostic from an allowlist. A separate rule must corroborate that choice before the runtime dispatches a Strands tool. A matching diagnostic guide may have a different code from the original error. The report keeps both identifiers. Missing samples, contradictory evidence and a rejected draft produce explicit partial results.

## Implemented offline flow

The [local architecture](LOCAL_ARCHITECTURE.md) takes precedence for current behavior. The simulator, strict ingestion, window detectors, evidence ranker, bounded tools and local retrieval feed a shared report verifier. The offline CLI exports HTML and JSON. The optional [FastAPI console](API_CONTRACT.md) adds session-scoped jobs, timeline views, cited source queries and decisions through the SQLite ledger. Only `serve` opens a listening port. The broader service architecture below remains a proposal.

## Architectural intent

A reproducible, evidence-linked diagnosis with ranked hypotheses, not an automatically executed remediation.

**Proposed stack:** Python, FastAPI, scikit-learn, XGBoost, LangGraph, PostgreSQL/pgvector, OpenTelemetry, one metrics/trace backend, Docker Compose, React/TypeScript.

### End-to-end flow

Testbed/telemetry → normalization/redaction → causal window detector → candidate ranking → bounded diagnosis graph → runbook retrieval + read-only tools → evidence validation → report → optional human-approved simulated action.

### Deployment boundary

Local Docker Compose testbed + API + web + database + one observability backend. Run scenario smoke tests against isolated services, then benchmark staged runs. Separate dependency readiness from /health.

## Component responsibilities and contracts

| Component | Responsibility | Interface / behavior | State and constraints |
| --- | --- | --- | --- |
| testbed | Generate seeded load/faults and telemetry | run_scenario(), stop_scenario(), fault_label | isolated Compose services; fault metadata only available to evaluation |
| ingest | Validate, redact, normalize and persist telemetry | ingest_events(events) -> accepted/rejected | PostgreSQL metadata and trace backend |
| detection | Windowing, baseline thresholds and learned anomaly scores | score_window(window) -> alert | versioned detector and training split |
| rca | Topology/time/evidence candidate scoring | rank_causes(incident) -> candidate[] | service graph; no ground-truth labels in runtime |
| retrieval | Versioned runbook chunks, BM25/dense/fusion | retrieve(query, budget) -> evidence[] | stable passage IDs and source hashes |
| agent | Bounded planner/tools/verification/report graph | investigate(incident_id) -> report | step/time budget, typed tools and persisted state |
| approval | Policy-gated reversible simulated actions | approve(action_id), execute(action_id) | audit trail and idempotency key |
| web | Timeline, topology, diagnosis and evidence inspector | read APIs; explicit approval interaction | no access to raw credentials or hidden labels |

Each interface is proposed, not already implemented. Implement the smallest typed interface needed by the current gate; expose stable domain models and test them separately from external adapters.

## Persistent domain model

- Incident(id, run_id, opened_at, affected_services, status)
- TelemetryEvent(id, service_id, timestamp, trace_id, kind, redacted_payload, source)
- Evidence(id, source_type, reference, hash, excerpt)
- Hypothesis(id, incident_id, service_id, score, evidence_ids, confidence)
- Investigation(id, incident_id, policy_version, steps, status, report)
- ActionApproval(id, action_id, approved_by, decision, time, idempotency_key)

### Storage and lifecycle

- Metadata records carry stable identifiers, timestamps where relevant, data/model/config versions and input/output provenance.
- Keep bulky data, indices, weights and large outputs in a local artifact location outside Git. Store references and checksums instead of embedding large binaries in metadata.
- Define foreign-key/ownership constraints and migration strategy if a relational DB is adopted. Avoid premature distributed infrastructure.
- Explicitly validate user-provided IDs, input sizes, schemas and access scopes; never construct arbitrary filesystem paths from user strings.

## Error handling and state transitions

- Job-like operations: queued → running → succeeded / failed / cancelled. An incomplete result is not silently reported as success.
- Prediction/report-like operations: accepted → validated → complete or rejected/partial/abstained. Preserve reason codes and evidence/model versions.
- For side-effectful operations, define an idempotency key and record prior state; only retry known safe operations with a bounded policy.
- Classify input errors, authorization errors, service unavailability, resource/budget exhaustion and internal errors. Return safe client errors; store sanitized internal diagnostics with request/run ID.

## Observability

Track request/run latency by stage; counters for success, validation failure, timeouts and degraded state; model/data/config IDs; and domain-specific benchmarks defined in the evaluation plan. Do not log protected inputs by default. Instrument local demo first and avoid collecting telemetry that is not needed.

## Architecture decisions

| Proposed decision | Reason |
| --- | --- |
| Local replay before live integrations | Controlled ground truth and no production permissions; use injected faults with known labels. |
| Explicit graph + classical ranker first | Interpretable RCA baseline before a graph neural network. |
| Typed bounded state machine | Better testability and predictable tool budgets than unconstrained autonomous loops. |
| One database for metadata and vectors | Limit operational complexity until measured scale warrants separation. |

## Implementation contract

Review choices against actual hardware, dataset and developer environment, then confirm exact dependencies and interfaces in an ADR. Version request/response schemas and keep adapter tests deterministic. Add worker queues only where actual asynchronous workloads require them. Reference [API_CONTRACT.md](API_CONTRACT.md) and [DATA_AND_ML_SPEC.md](DATA_AND_ML_SPEC.md).
