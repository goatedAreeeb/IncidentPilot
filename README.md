# IncidentPilot

Two checkout requests returned HTTP 503. Both inventory queries ran for **401 ms** and PostgreSQL cancelled both with SQLSTATE `57014`. One was waiting for a lock. The other was sleeping. IncidentPilot captures the wait evidence while each query is running, then checks a local model's proposed diagnostic against that evidence.

## Inspect the result in one minute

Download [checkout-review.html](https://github.com/goatedAreeeb/IncidentPilot/raw/refs/heads/main/experiments/checkout-review.html) and open it in a browser. The file works offline. It is a read-only snapshot from a controlled Docker run with real HTTP requests, PostgreSQL, Strands Agents and Qwen. The trace and span IDs are aliases.

| Captured case | Evidence | Agent behavior | Investigation time |
| --- | --- | --- | ---: |
| Blocked statement | 12 lock samples, no sleeps | Inspected locks. The matching guide ranked second. | 41.19 s |
| Delayed statement | 12 sleep samples, no blockers | Inspected duration. The matching guide ranked first. | 8.84 s |
| Lock timeout | SQLSTATE `55P03` | The first response skipped retrieval. The workflow forced a lookup. | 80.71 s |
| Missing samples | New trace with no matching evidence | Stopped before inference | 35 ms |

These are individual observations, including setup and provider overhead. Qwen tied the wait rule on the two cancellations.

**Where the model failed.** On the same 16 designed policy cases, Qwen matched the policy 12, 8 and 8 times across three executions. Six answers varied despite the fixed seed. Replaying the evidence guard blocked every unsupported proposal but missed two to five valid inspections per run. The rule alone matched its specification on all 16 cases. The model's effect on human decision quality is still unknown. See [predictions and outage results](experiments/DIAGNOSTIC_REVIEW.md) and the [engineering assessment](docs/PORTFOLIO_REVIEW.md).

From a checkout with Python 3.12, verify the saved dashboard, recompute detector totals and rescore the two prompt variants without installing dependencies or calling a model.

```powershell
python -S -m benchmarks.review
```

**Scope.** The lab injects controlled faults. The separate simulator covers synthetic cases. Public CloudWatch data is used for detection only. Production deployment, independent incident labels and operator benefit remain unverified.

## Diagnose two requests with the same error

**Cost policy.** Run the lab without cloud credits. The [project rules](AGENTS.md#cost-policy-for-every-step) prohibit plan upgrades and recurring charges. Cloud provisioning and model access are disabled by default.

Two inventory requests return HTTP 503 and PostgreSQL code `57014` at the same deadline. One read had a confirmed blocker. The other was sleeping inside PostgreSQL. The lab captures the waits while the queries run, so the investigator can still distinguish them after the lock is gone.

Qwen chooses a diagnostic from those observations. The [AWS Strands](https://github.com/strands-agents/sdk-python) workflow checks the choice against the trace before it runs a read-only tool. The tool retrieves versioned guidance using PostgreSQL full-text search and pgvector. Without matching evidence, the investigator must abstain. The fixture alone controls the lock.

Run [PostgreSQL and Strands](https://github.com/goatedAreeeb/IncidentPilot/actions/workflows/live.yml) on GitHub Actions or start Docker with Linux containers and run this from the repository root with Python 3.12.

```powershell
python scripts/run_lab.py --check
python scripts/run_lab.py
```

The check verifies Docker Desktop, Compose and the Linux engine without starting containers. On Windows the launcher also checks standard per-user and system Docker Desktop locations if the CLI is missing from PATH. Add `--forest` to both commands to check and use the optional ML dependencies. Add `--study` to the run command for 32 additional local model decisions and an outage drill. The drill stops only the disposable model service.

The first run downloads container images and two models. No cloud keys are needed. Open **dashboard.html** in the printed results directory after teardown. On GitHub, download and extract the **incidentpilot-live** artifact from a successful lab run. Open the same file offline.

### What to try in the dashboard

1. Switch between **Blocked statement** and **Delayed statement**. The error code stays the same. Compare the PostgreSQL wait samples, the tool the model selected and the two sources of guidance.
2. Select **Caller timeout**. Checkout gave up after its read budget expired. Only two spans are available, so the report leaves the database outcome open.
3. Select **Missing samples**. The investigator stops without a model draft or citation. **Recovery** shows a successful read after rollback.
4. Compare latency alerts across 17 complete test requests. Hosted runs include Isolation Forest. For local runs, install `requirements-eval.lock` and add `--forest`.

See the [operator guide](docs/STAGE_2.md), [trace study](experiments/CHECKOUT_TRACES.md), [cancellation study](experiments/CANCELLATIONS.md) and [original lock experiment](experiments/STAGE2_LAB.md). AWS hosting remains unverified.

In a separate [public CloudWatch experiment](experiments/CLOUDWATCH.md), we tested two detectors on 40,320 EC2 and RDS measurements. Both generated too many unmatched alarms to drive an on-call agent.

## Explore the offline simulator

### What happened in 70 frozen replays?

The threshold detector found all 60 injected incidents with no false alarms. The investigation ranked a true cause first in 45 of 60 incidents. It abstained on all 15 cases where the failing service incorrectly logged success. Among the 45 ranked cases, 15 produced partial reports after a simulated runbook timeout.

Both multi-candidate policies included both causes in the first three results on all 15 paired failures. Removing the dependency graph left all rankings unchanged. The [benchmark report](experiments/POLICY_STUDY.md) explains the trade-off in evidence coverage, call count and latency. These are controlled synthetic results.

## Start the interactive console

Use CPython 3.12 in PowerShell. For a fresh checkout, start in the directory that should contain the project. Install the optional console dependencies from an approved package index or local wheel cache.

```powershell
git clone https://github.com/goatedAreeeb/IncidentPilot.git
Set-Location IncidentPilot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-api.lock
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe -m incidentpilot serve
```

For an existing checkout with the dependencies installed in the active Python environment, run the following from its root.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m incidentpilot serve
```

Open [the local console](http://127.0.0.1:8000/) on the same computer. Use `--port 8047` if port 8000 is occupied. Ctrl+C stops the server. The [offline demo](#run-the-offline-demo) works with the Python standard library alone.

1. A new tab starts a synthetic database pool replay with seed 42. Select the API or database in the service map. Move along the timeline using Left, Right, Home or End. The first alert should appear at 02:10.
2. Open a ranked hypothesis citation. Check the log, latency and caller records on its trace. Inspect the runbook version and tool outcomes. **Export JSON** saves this result without the access token.
3. Set the tool limit to 1 and replay to inspect a partial result. Run the noisy control to check that it creates no incident. Use session history to return to the first report.
4. **Review proposal** shows which service and window a simulated circuit would affect. Back makes no decision. Decline records a refusal. Approval computes the trade-off on a copy of the replay. No live system is connected.

The console serves local assets and a [loopback API](docs/API_CONTRACT.md). JavaScript is required. With tab storage enabled, refreshing restores the selected replay, tool limit and recorded decision. If storage is blocked, export before reloading. A session lasts until ended, server shutdown or 30 minutes of inactivity. It can hold eight replays and sixteen investigations. End the session to start fresh. The SQLite ledger retains decisions. Repeating a proposal within one session reuses the decision. Separate sessions and the CLI have independent action IDs. Keep the server on a trusted workstation.

## Run the offline demo

Run these commands from the project root in PowerShell. Skip the first line if the virtual environment already exists.

```powershell
python -m venv .venv
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe -m incidentpilot demo db-pool --seed 42
```

The command prints a JSON summary with absolute `dashboard` and `report` paths. Open the HTML file in your browser. For this exact demo the following command opens it on Windows.

```powershell
Invoke-Item .\artifacts\2689162af187ec1935c1f9c9fda70f27.html
```

The first confirmed alert is at 02:10 on the five-minute replay clock. Select a latency bar for service details. Compare the database's pool wait with the API and frontend dependency errors on the same trace. Follow a citation into the evidence table, then review the diagnostic passage and tool history. The score is a ranking heuristic. It does not represent a probability.

Each terminal needs the `PYTHONPATH` setting. Run from this checkout because the application reads versioned configuration, runbooks and a report template from the repository. No environment file, API key, daemon or database setup is required.

## Try other outcomes

```powershell
.\.venv\Scripts\python.exe -m incidentpilot demo cache-down --seed 7
.\.venv\Scripts\python.exe -m incidentpilot demo upstream-timeout --seed 11
.\.venv\Scripts\python.exe -m incidentpilot demo normal
.\.venv\Scripts\python.exe -m incidentpilot demo noisy-normal
.\.venv\Scripts\python.exe -m incidentpilot demo db-pool --max-steps 1
.\.venv\Scripts\python.exe -m incidentpilot replay db-pool --seed 42
```

Use an unsigned 32-bit seed. The two controls should abstain. A single allowed step produces a partial report with the reason `step_limit`. The independent `replay` command writes 2,250 normalized records and a separate labelled evaluation manifest. Both commands finish automatically. Ctrl+C cancels a run. An exit code of zero means the report or artifact was generated. Read `status` to distinguish a complete diagnosis, a partial result and an abstention. Input or execution errors return a nonzero code.

Ignored `artifacts/` holds the generated files. Same-input runs replace the corresponding outputs. No external telemetry enters the simulator. Never connect this demonstration to employer systems or feed it sensitive logs.

### Optional decision

Only complete reports on eligible dependencies include a proposal. It simulates opening a circuit for one ten-second window. The effect is to block all calls to that dependency, including successful ones. Review the service, tick and action ID in the summary. Nothing runs automatically.

```powershell
.\.venv\Scripts\python.exe -m incidentpilot decide db-pool --seed 42 --action-id 5bf5ae2a6eec82f720272128350fb98c --decision decline
```

Use `approve` in place of `decline` only when choosing to run the simulation. The first decision for an action is final in the local ledger. Repeating it returns the same receipt. A different choice fails. The audit database is `artifacts/decisions.sqlite3`. Retain it to preserve retry protection. No service state is modified.

## Tests and experiments

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe benchmarks\evaluate_rca.py
```

The standard-library environment skips the optional model and console tests. For the full suite, install both dependency sets and use Node.js 20 or newer for the real JavaScript client test. The dashboard itself runs without Node.js. Ruff is for development checks.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-eval.lock -r requirements-api.lock ruff==0.15.7
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\ruff.exe check src tests benchmarks
.\.venv\Scripts\ruff.exe format --check src tests benchmarks
.\.venv\Scripts\python.exe -m incidentpilot evaluate --split validation
.\.venv\Scripts\python.exe benchmarks\evaluate_console.py
.\.venv\Scripts\python.exe -m benchmarks.evaluate_policy --split development
```

The development comparison evaluates six policies and two detectors on 28 runs. Its JSON export includes replay IDs, scenario and seed, model and source hashes, event predictions, evidence counts and timing samples. The [frozen study](experiments/POLICY_STUDY.md) explains how to reproduce the separate final result. Use fresh cases for future research. See the [console experiment](experiments/CONSOLE.md) for HTTP parity, the [detector experiment](experiments/LOCAL_MVP.md) for earlier development results and the [test plan](docs/EVALUATION_AND_TEST_PLAN.md) for traceability.

### Browser and Docker checks

Run these separately from unittest discovery. The first block assumes the console dependencies and `PYTHONPATH` above. Installation downloads the pinned test packages and Chromium. The tests start a temporary loopback server with a disposable decision ledger. Screenshots go to `artifacts/browser/`.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-browser.lock
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
.\.venv\Scripts\python.exe tests\e2e\browser_acceptance.py -v
```

For the isolated CLI replay, use Docker Compose with Linux containers. Skip the pull if the image is already cached. After setup, the container has no network access. The check compares both output files with a native Python replay and leaves the existing artifact directory alone.

```powershell
docker version
docker compose -f testbed/compose.yaml pull replay
$env:PYTHONPATH = "$PWD\src"
python tests\e2e\compose_smoke.py
```

### Verified locally on Windows 11 and CPython 3.12.8

| Check | Observed result |
| --- | --- |
| Standard-library virtual environment | 31 passed, 15 optional tests skipped. Seed 42 also reproduced the original CLI action ID with the installed interpreter. |
| Installed evaluation and console packages, Node.js 20.20.2 | 46 tests passed. Ruff lint, format and JavaScript syntax checks passed. |
| Clean source copy using installed packages | 46 tests passed without previous artifacts. Both seed 42 output hashes matched. Health, readiness and the console returned HTTP 200. |
| Loopback HTTP comparison | Two passes over 20 validation replays matched Python output including 132 source citations per pass. |
| Held-out development detector comparison | 20 synthetic runs, 12 incidents and 8 controls. Both detectors caught 12/12. Threshold had 0 false alarms and Isolation Forest had 3. |
| RCA validation | Both variants ranked the injected service first in 12/12 faults. Both abstained on all 8 controls. No measured ranking gain from the graph bonus. |

An offline pip dry run verified the original 42 applicable evaluation and API dependency pins against the installed Windows environment. Ruff 0.15.7 ran as a separate executable. Fresh installation, browser rendering and container execution remain unverified on this Windows host. The workspace could see the Docker Desktop pipe but lacked permission to connect.

### Verified on GitHub Actions

[Run 52073687886](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52073687886) passed all 46 standard tests, five Chromium tests and the isolated Compose replay on Ubuntu 24.04 with CPython 3.12.8. The 28 development replays matched the Windows benchmark digest. The separate 20-replay HTTP check reproduced the Windows report digest and verified all 132 citations. The seed 42 JSON and HTML files matched across Windows, Linux and Docker. See the [acceptance record](docs/EVALUATION_AND_TEST_PLAN.md#dashboard-and-container-acceptance-on-2026-12-27) for scope, hashes and remaining manual checks.

## Offline simulator scope and design

The simulator models a frontend, API, database, cache and upstream dependency in one Python process. A fixed threshold detects sustained symptoms. A bounded investigation ranks services, verifies telemetry references and retrieves a versioned runbook using BM25 and sparse TF-IDF vectors. The command-line report is a static snapshot. The optional interactive dashboard uses FastAPI, a bounded in-memory job queue and the same evidence checks. Live monitoring, production remediation, external models and multi-user authentication are out of scope. Fault signatures are intentionally simple, so the results cannot predict performance on real outages.

See the [accepted local design](docs/LOCAL_ARCHITECTURE.md), [roadmap](docs/ROADMAP_AND_BACKLOG.md), [operations guide](docs/DEPLOYMENT_AND_OPERATIONS.md) and [release checklist](docs/RELEASE_CHECKLIST.md). The original blueprint describes longer-term work.

## Development

The project repository is [goatedAreeeb/IncidentPilot](https://github.com/goatedAreeeb/IncidentPilot). See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow and [AGENTS.md](AGENTS.md) for project guardrails.

## Documentation index

- [`PROJECT_BLUEPRINT.md`](docs/PROJECT_BLUEPRINT.md) — Research mission, core architecture, experiments and implementation gates
- [`PRD.md`](docs/PRD.md) — Product requirements, scope, user journeys, acceptance and release scope
- [`TECHNICAL_DESIGN.md`](docs/TECHNICAL_DESIGN.md) — Architecture, component interfaces, data flow and failure semantics
- [`DATA_AND_ML_SPEC.md`](docs/DATA_AND_ML_SPEC.md) — Datasets, schemas, split discipline, modeling and experiment protocol
- [`API_CONTRACT.md`](docs/API_CONTRACT.md) — CLI and local HTTP interfaces, limits, errors and retry behavior
- [`EVALUATION_AND_TEST_PLAN.md`](docs/EVALUATION_AND_TEST_PLAN.md) — Quantitative benchmark design, test strategy and traceability
- [`SECURITY_AND_PRIVACY.md`](docs/SECURITY_AND_PRIVACY.md) — Threat model, safeguards, privacy, licensing and secure development
- [`DEPLOYMENT_AND_OPERATIONS.md`](docs/DEPLOYMENT_AND_OPERATIONS.md) — Local deployment, observability, smoke tests and rollback
- [`ROADMAP_AND_BACKLOG.md`](docs/ROADMAP_AND_BACKLOG.md) — Implementation milestones, deliverables and gate criteria
- [`REPOSITORY_STRUCTURE.md`](docs/REPOSITORY_STRUCTURE.md) — Implemented source locations and proposed extensions
- [`ARCHITECTURE_DECISIONS.md`](docs/ARCHITECTURE_DECISIONS.md) — Accepted local decisions and proposed alternatives
- [`RISK_REGISTER.md`](docs/RISK_REGISTER.md) — Project-specific risks, controls and ownership
- [`RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) — Definition of done and release evidence
- [`templates/EXPERIMENT_REPORT.md`](docs/templates/EXPERIMENT_REPORT.md) — Reproducible experiment report template
- [`templates/ADR_TEMPLATE.md`](docs/templates/ADR_TEMPLATE.md) — Architecture decision record template

## Attribution and license

Confirm the appropriate code license before public release. Third-party data, tools and model weights have their own terms. Keep data and models outside Git unless redistribution is explicitly allowed. See the data and security specifications.
