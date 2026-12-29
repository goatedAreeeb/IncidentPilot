# IncidentPilot — Roadmap and Implementation Backlog

The local MVP and frozen evaluation are implemented. The [Stage 2 plan](STAGE_2.md) separates reproducible lab evidence from private deployment.

| Stage | Exit evidence | Status |
| --- | --- | --- |
| 2A | Observe a real SQLSTATE across a service boundary, retrieve a versioned guide, require human review, reject duplicate delivery, measure retrieval and test detection on public metrics. | [Lab](../experiments/STAGE2_LAB.md) and [public CPU study](../experiments/CLOUDWATCH.md) |
| 2A extension | Select a read-only diagnostic from recorded waits for two otherwise similar cancellations. Refuse a diagnosis with missing or conflicting evidence. | [Paired cancellation study](../experiments/CANCELLATIONS.md) |
| 2A checkout | Correlate two HTTP services, compare three latency detectors, retrieve scoped trace procedures and inspect the evidence after teardown. | [Trace study](../experiments/CHECKOUT_TRACES.md) and [dashboard setup](STAGE_2.md) |
| 2A diagnostic review | Compare two model prompts with the rule and preserve evidence when Ollama is stopped. | [Decision study](../experiments/DIAGNOSTIC_REVIEW.md) and [ranked engineering work](PORTFOLIO_REVIEW.md) |
| 2B | Verify a private agent runtime, credentials, access control, cost boundary, rollback and approved shadow traffic. Measure new incidents against a baseline before any operational use. | Template and runtime adapter only. Cloud and production gates open. |

**Indicative effort:** 5–7 weeks part-time. This is an estimate for the scoped project and must be revised after hardware, data and dependency checks.

## Milestones

| Gate | Milestone | Depends on | Deliverable / exit evidence | Status |
| --- | --- | --- | --- | --- |
| Gate 1 | Testbed + provenance | None (setup) | Seed replay, fault injectors, telemetry schema and normal controls. | Verified in-process |
| Gate 2 | Detection baseline | Gate 1 exit criteria | Threshold/Isolation Forest and event-level evaluation. | Verified on development splits |
| Gate 3 | RCA graph | Gate 2 exit criteria | Candidate ranking, dependency model, baseline comparisons and unit tests. | Verified, no ranking gain |
| Gate 4 | Agent + retrieval | Gate 3 exit criteria | Bounded tool state, fused retrieval, evidence verifier, failure cases. | Verified local policy |
| Gate 5 | Dashboard + gate | Gate 4 exit criteria | Timeline/report UX, approval state, audit log, Docker demo. | Automated checks passed in Chromium and Linux Compose |
| Gate 6 | Research evaluation | Gate 5 exit criteria | Freeze test suite, run ablations, publish actual benchmark and limitations. | Verified for the frozen synthetic suite, no ranking gain from topology |

## Backlog

| Issue | User story / feature | Acceptance indicator | State |
| --- | --- | --- | --- |
| BL-01 | Replay an injected fault | A repeated seed reproduces the labelled fault family, affected service and traceable incident ID. | Verified |
| BL-02 | Normalize telemetry | Malformed records are rejected or quarantined; accepted records retain source, time and service identifiers. | Verified |
| BL-03 | Detect anomalies | Evaluation CLI produces event-level predictions using a frozen configuration and held-out runs. | Verified |
| BL-04 | Rank probable causes | Each candidate has a score and linked telemetry; unknown causes are permitted. | Verified |
| BL-05 | Retrieve runbook evidence | Returned passages contain stable source/version identifiers and retriever scores. | Verified sparse vectors |
| BL-06 | Coordinate evidence tools | Bad arguments, unavailable tools and max-steps exhaustion yield explicit state and no arbitrary command execution. | Verified |
| BL-07 | Generate a diagnosis report | All evidence IDs resolve to known records; missing evidence cannot be fabricated. | Verified |
| BL-08 | Approve simulated remediation | No action occurs without approval, and retries cannot duplicate side effects. | Verified CLI and HTTP including concurrent retries |
| BL-09 | Inspect an incident | A user can navigate source evidence and see failed tools and incomplete reports. | Verified in Chromium, including retrieval timeout and recovery |
| BL-10 | Compare configurations | Export contains run IDs, model/config hashes, held-out scenario set and reproducible metrics. | Two detectors and six deterministic policies evaluated |

## Current review

The [traceability table](EVALUATION_AND_TEST_PLAN.md) maps requirements to tests. The [detector experiment](../experiments/LOCAL_MVP.md) records timings, versions and failures. The [HTTP study](../experiments/CONSOLE.md) matched 20 validation runs and 132 citations per pass. The [dashboard and container checks](EVALUATION_AND_TEST_PLAN.md#dashboard-and-container-acceptance-on-2026-12-27) passed on Linux. Human visual and screen-reader review and Windows engine execution remain unverified. The console runs locally. No hosted demo is enabled.

IP-F10 now covers a [matched investigation study](../experiments/POLICY_STUDY.md). The final 70 runs have been evaluated. Use them only to reproduce the frozen result. New research claims require fresh cases. Manual accessibility, dependency and license review remain on the [release checklist](RELEASE_CHECKLIST.md).

## Gate 1 setup record

1. Review the blueprint and PRD, resolve open hardware/data/privacy questions, and choose the smallest testable baseline.
2. Initialize local Git only if appropriate; verify repository ID, author name/email, and do not push remotely without permission.
3. Create actual build manifests/locked dependencies for the selected stack; initialize the relevant package only after choosing interfaces.
4. Implement `Testbed + provenance` and a tiny reproducible test fixture. Establish fast unit tests with mocked or authorized sample inputs.
5. Verify the gate acceptance outcome in a clean local environment; document commands and failure cases.
6. Commit actual work in coherent increments if Git identity and scope are confirmed.

## Gate review template

- Requirement IDs implemented:
- Actual files/modules changed:
- Tests run and result:
- Experiment artifact/config ID:
- Known blockers and limitations:
- One follow-up vertical slice:

## Scope control

The prior project blueprint contains optional stretch ideas. Do not start those before the relevant baseline, evaluation and failure tests run. If a proposed model does not beat or complement a simpler one, retain the honest comparison and choose a justified design.
