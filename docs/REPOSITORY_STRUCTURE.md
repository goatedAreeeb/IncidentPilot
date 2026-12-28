# IncidentPilot — Repository Structure

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Implemented files

| Location | Responsibility |
| --- | --- |
| `stage2/` | Independent private HTTP runtime, catalog, lock fixture, role grants, retrieval evaluation and two container targets |
| `scripts/run_lab.py`, `.github/workflows/live.yml` | Disposable Compose project and hosted checks |
| `infra/agentcore.yaml` | CloudFormation definition for an optional private runtime |
| `benchmarks/cloudwatch.py`, `configs/nab-cpu-v1.json` | Versioned public CPU experiment and data acquisition |
| `benchmarks/cancellations.py`, `benchmarks/CANCELLATION_PROTOCOL.md` | Offline scoring of the lab's ordered observation artifact against two routing baselines |
| `src/incidentpilot/__main__.py` | CLI for replay, demo, evaluation, local HTTP and explicit decisions |
| `src/incidentpilot/config.py`, `testbed.py`, `storage.py` | Simulation, constants, hashing and artifact writes |
| `src/incidentpilot/ingest/schema.py` | Event validation and lossy redaction |
| `src/incidentpilot/detection/baseline.py`, `evaluation.py` | Feature windows, threshold, Isolation Forest, matching and manifests |
| `src/incidentpilot/rca/graph_ranker.py`, `retrieval/hybrid.py` | Ranking and passage retrieval |
| `src/incidentpilot/agent/`, `approval/policy.py` | Typed read-only policy and separate decision ledger |
| `src/incidentpilot/report.py`, `web/report.html` | Structured report and offline inspector |
| `src/incidentpilot/api/` | HTTP routes, contracts, session registry, worker limits and local test server |
| `web/console/` | Interactive dashboard, dependency map, timeline, evidence and decision dialogs |
| `configs/detection-v1.json`, `runbooks/triage-v1.json` | Frozen development splits and reviewed corpus |
| `configs/policy-suite-v1.json`, `configs/policy-freeze-v1.json` | Disjoint scenario blocks, frozen source and development prediction digests |
| `benchmarks/`, `experiments/` | Detector protocol, RCA ablation, HTTP comparison, policy study and measured records |
| `tests/`, `.github/workflows/ci.yml` | Unit, contract, integration, CLI, Chromium and isolated Docker checks |
| `pyproject.toml`, `requirements-eval.lock`, `requirements-api.lock`, `requirements-browser.lock` | Package configuration and optional dependency pins |
| `testbed/compose.yaml` | Optional single-container runner |

The remaining empty directories reserve proposed adapters. Remote access, a React client and a distributed service stack remain proposals.

## Folder responsibilities

| Directory | Responsibility |
| --- | --- |
| src/incidentpilot | Domain modules and public interfaces |
| docs | PRD, design, ML specification, ADRs, evaluation and operational controls |
| configs | Versioned training/benchmark/runtime configurations |
| experiments / benchmarks / eval | Reproducible experiment drivers and benchmark reports |
| data/manifests (if relevant) | Small source/split manifests only; no raw restricted data |
| models (if relevant) | Local ignored large artifacts via external paths/manifest |
| tests/unit, integration, contract, e2e | Tiered automated tests with small synthetic/admissible fixtures |
| web or dashboard | User-facing application, introduced after core pipeline |
| infra | Local deployment manifests when implemented |
| .github | Issue and PR templates, Ubuntu CI workflow and temporary screenshots |

Keep files cohesive, avoid giant notebooks as production logic, and do not create inert code solely to populate the tree. Introduce source files with their corresponding tests. Update this map as decisions change.
