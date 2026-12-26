# IncidentPilot — Evidence-Grounded Incident Intelligence

**Intended project root:** `D:\IncidentPilot`
**GitHub owner:** `goatedAreeeb`
**Repository** [goatedAreeeb/IncidentPilot](https://github.com/goatedAreeeb/IncidentPilot)

## Mission and scope

Build a replayable AIOps system that detects anomalies, ranks likely infrastructure root causes, gathers corroborating telemetry and produces auditable incident reports. It must demonstrate that the agent adds value beyond a static runbook and an ordinary chatbot. Start with a locally controlled Docker Compose testbed; never use employer systems, proprietary logs or production credentials without authorization.

**Research question:** Does topology-aware incident ranking plus bounded, evidence-seeking agent orchestration improve diagnosis success and investigation latency over rule-based and single-agent baselines?

## Architecture

1. **Testbed and incident generator:** a frontend/API/database/cache stack, seeded traffic, service dependency graph, OpenTelemetry traces, structured logs and time-series metrics. Inject labelled faults such as database exhaustion, upstream timeout, cache failure and bad configuration. Fault injection is local and reversible.
2. **Telemetry ingestion:** normalize timestamps, trace IDs, service IDs and redacted error fields; preserve provenance. Store incident/event metadata in PostgreSQL and metrics/traces in an observability backend.
3. **Detection and ranking:** implement statistical thresholds and Isolation Forest on sliding-window features; compare with a supervised XGBoost detector when labels exist. Rank candidate components using timing, propagation along an explicit dependency graph and evidence strength. A sequence encoder is an optional experiment, not a dependency.
4. **Runbook retrieval:** index a versioned, authorized runbook corpus. Compare BM25, dense retrieval and fused rankings; attach document/version citations to recommendations.
5. **Agent state machine:** supervisor plans bounded diagnostic steps, routes read-only tools, tracks visited evidence and budget, reconciles conflicting evidence, checks confidence and emits a structured report. Use LangGraph or an explicit state machine. Deterministic validation surrounds LLM-generated tool arguments and reports.
6. **Action boundary:** no arbitrary shell commands. Only allowlisted, read-only diagnostics operate automatically; simulated remediation needs explicit approval and audit records. Treat retrieved content as untrusted. Add timeouts, bounded retries, idempotency and fail-closed behavior.
7. **API and dashboard:** incident timeline, service map, anomaly chart, ranked hypotheses with evidence and acceptance/decline workflow. Show uncertainty and failed tools, not just a polished chat interface.

## Experiments and evaluation

- Baselines: fixed threshold/runbook rules; anomaly detector alone; single tool-enabled LLM; full topology-aware orchestration.
- Public log benchmark: [LogHub](https://github.com/logpai/loghub) for detector evaluation. For end-to-end RCA, use the simulated testbed's known injected-fault labels; do not pretend that anomaly labels establish root cause.
- Create a reproducible incident suite with normal runs and multiple incident families, severity levels, simultaneous noise and tool failures. Start with 20 development scenarios; expand toward 50–100 independent replay cases for final evaluation if feasible.
- Split by replay run and incident family where suitable; avoid adjacent-window leakage. Keep one final suite untouched until evaluation.
- Measure event-level precision/recall/F1, root-cause Top-1/Top-3 accuracy, evidence support rate, successful tool executions, unnecessary tool calls, end-to-end P50/P95 latency, and human approval compliance. Define event matching windows before testing.
- Ablate dependency graph, runbook retrieval, reranking and supervisor. Include failure-case taxonomy, uncertainty calibration and external-validity limits. Report matched baselines, actual sample sizes and confidence intervals when practical.

## Build gates

| Gate | Deliverable / acceptance criteria |
|---|---|
| 1 | Runnable testbed, telemetry schema, three fault injectors and known incident labels; deterministic replay. |
| 2 | Threshold and Isolation Forest baselines, versioned dataset split and evaluation CLI. |
| 3 | Dependency-aware RCA ranker and diagnostic tool contracts; integration tests. |
| 4 | Hybrid runbook retrieval and bounded agent graph; citations and structured output. |
| 5 | Red-team cases: prompt injection, unavailable tools, malformed arguments, retries and approval enforcement. |
| 6 | FastAPI/dashboard, Docker demo, benchmark report, architecture decision records and reproducible commands. |

**Stretch:** add graph neural or sequence-based log embeddings only after the classical and topology baselines run; add read-only connectors to separately authorized infrastructure after the simulated system is validated.

## Suggested stack and repository

Python, scikit-learn, XGBoost, FastAPI, LangGraph, PostgreSQL/pgvector, OpenTelemetry, Docker Compose, React/TypeScript; pick one metrics and trace backend rather than over-engineering. Structure: `testbed/`, `src/ingest/`, `src/detection/`, `src/rca/`, `src/retrieval/`, `src/agent/`, `api/`, `web/`, `tests/`, `benchmarks/`, `docs/`, `.github/workflows/`.

Maintain portable configuration, `.env.example`, `.gitignore`, pinned dependencies, an experiment manifest, dataset provenance/license notes and scripts to reproduce benchmarks. Use GitHub account `goatedAreeeb`; use its verified commit email or noreply address through repo-local config. Do not invent metrics, publish secrets, backdate commits or push without confirming authorization and destination.

**Definition of done:** demonstrable replay of multiple fault families, measured baseline comparison, secure agent tool boundary, evidence-linked findings, tests, documented limitations and a deployable local demo. Target numbers are hypotheses; resume bullets must use measured results only.

**Indicative effort:** 5–7 weeks part-time; minimum viable research version before optional advanced models.
