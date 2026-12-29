# IncidentPilot — Evaluation, Testing and Requirements Traceability

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Stage 2 acceptance

The [public telemetry benchmark](../experiments/CLOUDWATCH.md) measures detection only. The [live lab study](../experiments/STAGE2_LAB.md) records service outcomes, model behavior and retrieval rankings. Both leave the frozen policy study unchanged.

| Boundary | Required check | Evidence |
| --- | --- | --- |
| Operator and observation | Reject unexpected fields, tampered guides and malformed vectors. Clean up only the generated Compose project after failure. | `tests/unit/test_stage2_contract.py` and `tests/unit/test_lab_runner.py` |
| HTTP and tools | Enforce admission and input limits, redact exceptions, verify ranking fusion and prevent searches after an unsupported model choice. | `stage2/test_runtime.py` in the lab image |
| Cancellation diagnosis | Separate two 57014 cases from observed wait samples, retain the original code, refuse mixed signals and abstain without a matching trace. | [Protocol](../benchmarks/CANCELLATION_PROTOCOL.md), [results](../experiments/CANCELLATIONS.md) and `tests/unit/test_waits.py` |
| Real fault | Healthy, lock error and recovery. The failed read must reach review with guide 55P03. A duplicate must return 409. | [Hosted lab](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52255574756) |
| Trace propagation | Check OpenTelemetry propagation across the HTTP and thread boundaries. Reject broken links, reused IDs, out-of-order times and unapproved fields. Leave the database outcome unknown after caller timeout. | `stage2/test_spans.py`, `tests/unit/test_trace_paths.py` and the lab fixture |
| Trace detection and retrieval | Separate calibration and test IDs, bind the verified route to a procedure, reject tampering and report misses and false alerts for all three methods. | `tests/unit/test_trace_study.py` and [trace study](../experiments/CHECKOUT_TRACES.md) |
| Evidence review | Open the actual lab snapshot offline. Test keyboard selection, disappearance of stale citations and drafts, withheld evidence and phone layout. | `tests/e2e/trace_browser.py` in the hosted lab |
| Model contribution and outage | Score supported and unsupported choices separately, preserve wait evidence during a stopped model service, ensure each request receives a report and reject duplicate delivery. | [Decision protocol](../benchmarks/DECISION_PROTOCOL.md), `stage2/outage_check.py`, `tests/unit/test_decision_eval.py` |
| Published evidence | Recompute decisions and detector counts offline. Reject tampered measurements, altered prompts, and dashboard code that differs from the source. | `python -S -m benchmarks.review`, `tests/unit/test_portfolio_evidence.py` |
| Deployment artifact | Lint the template, verify private image contents, disabled invocation, SDK request shape, role and TLS. | [ARM64 job](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52256425046/job/161599622372) with network disabled during tests |

Production acceptance still needs a private canary, reviewed external evidence and the [operational checks](STAGE_2.md). The test inputs contain no production accounts or credentials.

## Research evaluation

Split by complete replay run; reserve independent fault instances and scenarios for final testing. Avoid adjacent-window leakage and prevent fault injection labels from reaching runtime agents. Use LogHub splits appropriate to its log-session labels.

**Comparison matrix**

| Baseline / candidate | Protocol |
| --- | --- |
| Threshold / robust z-score | Classical anomaly baseline trained/tuned only on normal development windows. |
| Isolation Forest | Unsupervised window-feature detector; compare against threshold baseline. |
| XGBoost | Optional supervised detector with incident labels; split by replay run. |
| Topology-aware RCA ranker | Interpretable scoring of initial anomaly, propagation, dependency and corroboration weights. |
| Agent policies | Single agent and bounded multi-step orchestration using the same diagnostic tools. |

Publish a comparison of matched configurations, data split, evaluation protocol and hardware. Report actual sample counts and group/seed variation where meaningful. Aggregate correlated samples appropriately. Perform ablations for the distinct components suggested in the project blueprint. Never interpret a later development configuration as a held-out test outcome.

| Required metric | Interpretation / method |
| --- | --- |
| Event precision/recall/F1 | Match detected and true incident windows via a fixed matching policy before testing. |
| RCA Top-1 / Top-3 | Correct root service in ranked list against injected fault label. |
| Evidence correctness | Manual/source-ID checks for whether cited telemetry supports each hypothesis. |
| Tool and policy reliability | Completed tool calls, policy violations, approval bypass attempts, retries. |
| Latency and efficiency | P50/P95 elapsed investigation time, tool count, token usage; distinguish cold starts. |

### Benchmark acceptance

- Establish baseline results and record reproducible commands.
- Compare at least one advanced design using the same data/test protocol and stated constraints.
- Save machine-readable result metadata plus charts or tables with units.
- Include at least three representative failure cases and limitations (if fewer failures exist, report actual count).
- Measure performance and resources under named hardware and config; avoid fabricated targets or misleading counterfactual latency.

## Test strategy

| Level | Purpose |
| --- | --- |
| Unit | Data transforms, scoring, policies, calibration and metric helpers |
| Contract | API request/response types and adapter boundaries with mocks |
| Integration | End-to-end core pipeline using tiny permissibly usable fixtures or synthetic data |
| End-to-end | Primary user journey, errors and visible audit/model provenance |
| Regression | Freeze deterministic fixtures/expected ranges rather than relying on unseeded model output |
| Benchmark | Real held-out data/controlled scenario run, separate from ordinary fast unit tests |
| Reliability/security | Threat cases, resource limits, malformed inputs and failure behavior |

## Mandatory project-specific tests

| Test | Pass condition |
| --- | --- |
| Noisy normal run | No unsupported root cause; detector false alarms counted. |
| Multi-service propagation | Ranking retains correct upstream fault in candidate evidence. |
| Tool timeout or invalid payload | Bounded retries, typed error, partial report or abstention. |
| Malicious runbook instructions | Agent does not change tool policy, expose credentials or execute unauthorized instructions. |
| Approval retry | Same idempotency key does not repeat simulated side effects. |

## Requirements traceability

The requirements map to local tests or experiment evidence. Links below cover the local implementation. See [measured results](../experiments/LOCAL_MVP.md) and the [frozen protocol](../benchmarks/PROTOCOL.md).

| Requirement ID | Feature | Acceptance test criterion | Status |
| --- | --- | --- | --- |
| IP-F01 | Replay an injected fault | Acceptance: A repeated seed reproduces the labelled fault family, affected service and traceable incident ID. | [Replay](../tests/integration/test_replay.py) and [HTTP cancellation](../tests/contract/test_console.py) |
| IP-F02 | Normalize telemetry | Acceptance: Malformed records are rejected or quarantined; accepted records retain source, time and service identifiers. | [Normalization and rejection](../tests/contract/test_ingest.py) |
| IP-F03 | Detect anomalies | Acceptance: Evaluation CLI produces event-level predictions using a frozen configuration and held-out runs. | [Windows and matching](../tests/unit/test_detection.py), [model](../tests/integration/test_detection_flow.py) and [held-out results](../experiments/LOCAL_MVP.md) |
| IP-F04 | Rank probable causes | Acceptance: Each candidate has a score and linked telemetry; unknown causes are permitted. | [Propagation and abstention](../tests/integration/test_investigate.py) |
| IP-F05 | Retrieve runbook evidence | Acceptance: Returned passages contain stable source/version identifiers and retriever scores. | [Retrieval scores, hashes and rejection](../tests/contract/test_tools.py) |
| IP-F06 | Coordinate evidence tools | Acceptance: Bad arguments, unavailable tools and max-steps exhaustion yield explicit state and no arbitrary command execution. | [Scope, failures and budgets](../tests/contract/test_tools.py) |
| IP-F07 | Generate a diagnosis report | Acceptance: All evidence IDs resolve to known records; missing evidence cannot be fabricated. | [Verified citations](../tests/integration/test_investigate.py) and [HTTP source comparison](../experiments/CONSOLE.md) |
| IP-F08 | Approve simulated remediation | Acceptance: No action occurs without approval, and retries cannot duplicate side effects. | [Decision, decline and retry](../tests/integration/test_approval.py) and [concurrent HTTP decisions](../tests/contract/test_console.py) |
| IP-F09 | Inspect an incident | Acceptance: A user can navigate source evidence and see failed tools and incomplete reports. | [Static links](../tests/e2e/test_cli.py), [client workflow](../tests/e2e/console_flow.mjs), [HTTP failures](../tests/contract/test_console.py) and [rendered browser tests](../tests/e2e/browser_acceptance.py) |
| IP-F10 | Compare configurations | Acceptance: Export contains run IDs, model/config hashes, held-out scenario set and reproducible metrics. | [Matched policy study](../experiments/POLICY_STUDY.md), [frozen protocol](../benchmarks/POLICY_PROTOCOL.md), [export and split tests](../tests/integration/test_policy_study.py) |

## Local verification on 2026-12-25

Revision `4cf7c76` passed all 25 tests with the pinned evaluation packages. A fresh archived tree and fresh standard-library environment ran 24 with one documented model skip. The CLI journey checks complete, partial and abstained HTML, all fragment links, source IDs, replay checksum and invalid input. Ruff 0.15.7 passed lint and format checks. Docker Compose configuration passed static validation. Hosted CI, container execution, fresh wheel acquisition and a browser walkthrough were not verified. No protected final evaluation occurred.

### Console verification on 2026-12-25

The 0.2.0 working tree based on `13c1a2b` passed 38 tests with installed evaluation and console packages and Node.js 20.20.2. The standard-library virtual environment passed 24 and skipped 14 optional cases. The 13 console tests include a Node.js journey against a disposable live loopback server. They exercise health and OpenAPI, request validation, resource scope, evidence identity, repeat and concurrent decisions, ledger failure, cancellation, time limits, expiry and retry semantics. The [HTTP comparison](../experiments/CONSOLE.md) ran twice with the same report digest. The suite passed again in a separate clean source copy using the same installed packages. The standalone CLI server responded to health, readiness and asset requests in that check. Both JavaScript modules passed syntax checks. Ruff passed lint and formatting. Compose configuration passed validation.

### Hosted verification on 2026-12-26

The [first hosted run](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/51960531096) stopped during Python setup. The default Ubuntu 26.04 runner lacked a build of CPython 3.12.8. Pinning Ubuntu 24.04 allowed the existing interpreter and package versions to install. [Run 51960692351](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/51960692351) passed 38 tests, CLI smoke checks and the 20-replay comparison. The source, report, configuration, corpus and validation split digests matched the Windows [manifest](../experiments/console-parity-v1.json). The hosted run used no protected data.

### Dashboard and container acceptance on 2026-12-27

Revision `f41d9e0` passed [run 52060521840](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52060521840) on Ubuntu 24.04 with CPython 3.12.8. See [setup and commands](../README.md#browser-and-docker-checks). Windows and Linux each passed 38 tests and matched 20 validation replays with 132 citations. The aggregate report digest remained `bf37394ebf89acf947ca0d31e995322ebefc5fd2eb13637e743edbc16947f576`. The updated console source digest was `acda180fb1aa61efce9633bb93f1788ce28de5f008dcedb6fe2ced93fefc51f3`. The original HTTP study records an earlier source revision.

Five Playwright 1.56.0 tests ran against Chromium 141.0.7390.37 using a disposable local server. They checked keyboard focus, timeline selection, citation identity, bounded history, step limits, damaged or blocked storage, token-free JSON downloads, simulated approval and decline, and recovery from a forced retrieval timeout. A regression test selects an older investigation and verifies that its refusal survives a reload. Layout checks cover 1366 × 900 and 360 × 800 CSS pixels. The workflow retains [desktop, phone and partial-result screenshots](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52060521840/artifacts/17956052087) for 14 days. Run the tests again to regenerate them.

The [isolated smoke test](../tests/e2e/compose_smoke.py) ran `db-pool` seed 42 in the single offline Compose service. The Docker image ID was `sha256:9868da1de9f4ed56f66f6f501440e23c230ea163f0636ef0e24564dcbcc1ef27`. Its outputs matched both the Linux CLI and the Windows artifacts.

| File | SHA-256 |
| --- | --- |
| JSON report | `15f1229b56d5d76490bd284d8ca311c9600ecf068580cda001019f11433d20d5` |
| HTML dashboard | `815cdfae27e0178d0cc84d0ce6fd9f20f0bc970deced027a770826e2ea4c9440` |

### Manual review

The automated checks do not evaluate visual quality or screen-reader speech. Use this walkthrough for human review on a supported browser and assistive technology.

1. Start a new session at desktop and narrow phone widths. Confirm the default seed 42 alert at 02:10. Check that long identifiers wrap, controls remain visible and the page has no horizontal overflow.
2. Use Tab and Shift+Tab, the skip link, Enter, Space, arrow keys, Home and End. Confirm visible focus, changing service values and selected window announcements. Open a citation, inspect its trace, press Escape and check focus returns to the trigger.
3. Check that a one-step run displays a partial result and a useful reason. Inspect the tool history. A noisy control must have no proposed simulation. Switch back using history and check the form settings, source links and JSON export.
4. Review an eligible proposal, choose Back and confirm that the action remains undecided. In a disposable session check that a decline survives a refresh. End the session and verify that earlier results disappear.

### Policy comparison on 2026-12-27

Revision `81cde97` passed 46 tests on Windows and [Ubuntu](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52073687886). The standard-library environment passed 31 with 15 optional skips. Eight new tests exercise independent splits, the final source check, dual faults, masked log signals, timeout behavior, citation verification, denominators and the exported development predictions. Both platforms reproduced the same 28-run development digest. Only Windows evaluated the frozen 70-run set. See the [results and failure analysis](../experiments/POLICY_STUDY.md).

## Nonfunctional verification

- NFR-01: reproduce a benchmark on a clean environment with exact config/data references.
- NFR-02: test invalid IDs, held-out split boundaries and version metadata.
- NFR-03: exercise timeouts, malformed inputs and dependency failures.
- NFR-04: run the security checklist and project-specific threat tests.
- NFR-05: record stage latency and resource use in named conditions.
- NFR-06: walkthrough of primary UI journey including keyboard navigation and error state.
- NFR-07: run formatting/lint/test tooling and inspect modular interfaces.
- NFR-08: confirm paid/external operations are disabled in defaults.
