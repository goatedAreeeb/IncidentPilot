# IncidentPilot — Evaluation, Testing and Requirements Traceability

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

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
| IP-F09 | Inspect an incident | Acceptance: A user can navigate source evidence and see failed tools and incomplete reports. | [Static links](../tests/e2e/test_cli.py), [client workflow](../tests/e2e/console_flow.mjs) and [HTTP failures](../tests/contract/test_console.py). Visual and keyboard checks pending |
| IP-F10 | Compare configurations | Acceptance: Export contains run IDs, model/config hashes, held-out scenario set and reproducible metrics. | [Detector comparison and validation ablation](../experiments/LOCAL_MVP.md). Broader agent comparisons pending |

## Local verification on 2026-12-25

Revision `4cf7c76` passed all 25 tests with the pinned evaluation packages. A fresh archived tree and fresh standard-library environment ran 24 with one documented model skip. The CLI journey checks complete, partial and abstained HTML, all fragment links, source IDs, replay checksum and invalid input. Ruff 0.15.7 passed lint and format checks. Docker Compose configuration passed static validation. Hosted CI, container execution, fresh wheel acquisition and a browser walkthrough were not verified. No protected final evaluation occurred.

### Console verification on 2026-12-25

The 0.2.0 working tree based on `13c1a2b` passed 38 tests with installed evaluation and console packages and Node.js 20.20.2. The standard-library virtual environment passed 24 and skipped 14 optional cases. The 13 console tests include a Node.js journey against a disposable live loopback server. They exercise health and OpenAPI, request validation, resource scope, evidence identity, repeat and concurrent decisions, ledger failure, cancellation, time limits, expiry and retry semantics. The [HTTP comparison](../experiments/CONSOLE.md) ran twice with the same report digest. The suite passed again in a separate clean source copy using the same installed packages. The standalone CLI server responded to health, readiness and asset requests in that check. Both JavaScript modules passed syntax checks. Ruff passed lint and formatting. Compose configuration passed validation.

### Hosted verification on 2026-12-26

The [first hosted run](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/51960531096) stopped during Python setup. The default Ubuntu 26.04 runner lacked a build of CPython 3.12.8. Pinning Ubuntu 24.04 allowed the existing interpreter and package versions to install. [Run 51960692351](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/51960692351) passed 38 tests, CLI smoke checks and the 20-replay comparison. The source, report, configuration, corpus and validation split digests matched the Windows [manifest](../experiments/console-parity-v1.json). The hosted run used no protected data.

### Browser acceptance still open

The browser here timed out reaching the loopback server. Passing the client and source-link tests leaves these IP-F09 and NFR-06 checks open on the host.

1. Start a new session at desktop and narrow phone widths. Confirm the default seed 42 alert at 02:10. Check that long identifiers wrap, controls remain visible and the page has no horizontal overflow.
2. Use Tab and Shift+Tab, the skip link, Enter, Space, arrow keys, Home and End. Confirm visible focus, changing service values and selected window announcements. Open a citation, inspect its trace, press Escape and check focus returns to the trigger.
3. Check that a one-step run displays a partial result and a useful reason. Inspect the tool history. A noisy control must have no proposed simulation. Switch back using history and check the form settings, source links and JSON export.
4. Review an eligible proposal, choose Back and confirm that the action remains undecided. In a disposable session check that a decline survives a refresh. End the session and verify that earlier results disappear.

## Nonfunctional verification

- NFR-01: reproduce a benchmark on a clean environment with exact config/data references.
- NFR-02: test invalid IDs, held-out split boundaries and version metadata.
- NFR-03: exercise timeouts, malformed inputs and dependency failures.
- NFR-04: run the security checklist and project-specific threat tests.
- NFR-05: record stage latency and resource use in named conditions.
- NFR-06: walkthrough of primary UI journey including keyboard navigation and error state.
- NFR-07: run formatting/lint/test tooling and inspect modular interfaces.
- NFR-08: confirm paid/external operations are disabled in defaults.
