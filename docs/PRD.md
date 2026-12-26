# IncidentPilot — Product Requirements Document

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## 1. Product intent

**Problem:** Small engineering teams manually correlate logs, metrics, traces and runbooks, delaying diagnosis and making investigation quality inconsistent.

**Value proposition:** A reproducible, evidence-linked diagnosis with ranked hypotheses, not an automatically executed remediation.

**Target users**

- On-call engineer investigating an incident
- SRE/platform engineer authoring runbooks and replay scenarios
- Engineering lead reviewing incident evidence and reliability

**Primary user journey:** An API experiences repeated database connection timeouts. The detector flags the affected window; the system correlates traces and dependency edges, gathers read-only evidence, retrieves the relevant runbook, ranks causes, and returns an auditable report with confidence and next diagnostic steps.

## 2. Product goals and success

- Complete the first six functional requirements as the core technical vertical slice.
- Deliver the remaining P1 requirements for the portfolio release, contingent on core gates.
- Demonstrate a reproducible baseline and at least one meaningful measured comparison or ablation.
- Produce inspectable evidence/configuration and documented failure behavior rather than black-box claims.
- Achieve a working local demo and independently rerunnable benchmark on a named machine/software environment.

The performance hypothesis is improvement over relevant matched baselines, not a promised numerical gain. Freeze quantitative targets or statistical thresholds before final evaluation and report actual results even if they do not improve.

## 3. Out of scope

- Access to or modification of live employer infrastructure
- Unsupervised execution of shell commands or remediation
- General-purpose cloud control plane
- Guaranteed root-cause correctness across production systems

## 4. Functional requirements and acceptance criteria

| ID | Requirement | User need / behavior | Acceptance criterion | Priority |
| --- | --- | --- | --- | --- |
| IP-F01 | Replay an injected fault | A platform engineer can choose a seeded scenario and start/stop a local testbed run. | A repeated seed reproduces the labelled fault family, affected service and traceable incident ID. | P0 |
| IP-F02 | Normalize telemetry | Ingest service/time/trace keyed logs and metrics with provenance. | Malformed records are rejected or quarantined; accepted records retain source, time and service identifiers. | P0 |
| IP-F03 | Detect anomalies | Calculate threshold and learned-detector alerts per causal window. | Evaluation CLI produces event-level predictions using a frozen configuration and held-out runs. | P0 |
| IP-F04 | Rank probable causes | Rank candidate services with time ordering, topology and evidence. | Each candidate has a score and linked telemetry; unknown causes are permitted. | P0 |
| IP-F05 | Retrieve runbook evidence | Search a versioned runbook corpus via lexical and vector ranks. | Returned passages contain stable source/version identifiers and retriever scores. | P0 |
| IP-F06 | Coordinate evidence tools | Run bounded read-only tool calls from a typed incident state. | Bad arguments, unavailable tools and max-steps exhaustion yield explicit state and no arbitrary command execution. | P0 |
| IP-F07 | Generate a diagnosis report | Return hypotheses, rationale, supporting/conflicting evidence, uncertainty and recommended diagnostics. | All evidence IDs resolve to known records; missing evidence cannot be fabricated. | P1 |
| IP-F08 | Approve simulated remediation | An engineer may approve an allowlisted testbed action after reviewing its scope. | No action occurs without approval, and retries cannot duplicate side effects. | P1 |
| IP-F09 | Inspect an incident | View timeline, dependency graph, alerts and report in a dashboard. | A user can navigate source evidence and see failed tools and incomplete reports. | P1 |
| IP-F10 | Compare configurations | Run benchmark comparisons across detector/RCA/agent variants. | Export contains run IDs, model/config hashes, held-out scenario set and reproducible metrics. | P1 |

## 5. Nonfunctional requirements

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| NFR-01 | Reproducibility | A clean environment can load pinned configuration and rerun benchmark commands from documented input manifests. |
| NFR-02 | Data and model integrity | Record split/model/data/config IDs in result artifacts; deny invalid IDs and enforce holdout boundaries. |
| NFR-03 | Reliability | Validation, bounded timeouts, structured errors and predictable failure states are tested; no silent corruption. |
| NFR-04 | Security and privacy | Ingestion redaction; read-only allowlisted tools; explicit simulated-action approval; reject prompt injection; no shell execution; scope privileged diagnostic data by session; fixed step/time budgets. |
| NFR-05 | Performance transparency | Report P50/P95 latency and resource use for specified hardware/configuration; define operational limits during benchmarking. |
| NFR-06 | Usability | Dashboard exposes progress, meaningful errors, model/version and uncertainty; key workflows are keyboard-accessible and readable. |
| NFR-07 | Maintainability | Modular interfaces, typed schemas, lint/format/test configuration and clear README; CI introduced when code exists. |
| NFR-08 | Operational controls | Local demo defaults; paid providers, external infrastructure and public publication are opt-in and reviewed. |

## 6. Release criteria and product trade-offs

Core demo must prove the first vertical slice, baseline and verified test path. Portfolio release must satisfy P0/P1 acceptance or explicitly document deferred items and why. Do not trade away evaluation validity, safety boundaries or evidence provenance for UI polish. Stretch ML architectures and external integrations require measured need and separate approval where appropriate.

## 7. Open questions / decisions before implementation

- Confirm hardware availability and data acquisition permissions.
- Choose the minimum deployment infrastructure, concrete package versions and initial service ports.
- Agree on dataset subset, validation protocol, experiment budget and performance reporting thresholds.
- Verify attribution on GitHub after publishing to the owner-approved [source repository](https://github.com/goatedAreeeb/IncidentPilot).
- Confirm what is included in a public demo; do not expose private data or credentials.
