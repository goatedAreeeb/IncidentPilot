# IncidentPilot — Deployment and Operations Plan

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Stage 2 operation

Use the [lab runner and private deployment plan](STAGE_2.md) for the separate Strands service. The lab uses its own Compose network and disposable PostgreSQL instance. The private template has no deployed instance in this project.

## Original environment targets

**Proposed local deployment:** Local Docker Compose testbed + API + web + database + one observability backend. Run scenario smoke tests against isolated services, then benchmark staged runs. Separate dependency readiness from /health.

| Environment | Purpose | Controls |
| --- | --- | --- |
| Developer | Fast unit/contract tests and small fixtures | No paid providers or real external actions; safe local defaults |
| Local demo | Reproducible full workflow | Explicit dependencies, readiness, pinned config, authorized inputs |
| Evaluation | Frozen benchmark and controlled load | Separate split/config manifests; named hardware; logged outcomes |
| Hosted demo (optional) | Portfolio evaluation after explicit approval | Reviewed credentials, data/license scope, budget, access and rollback |

## Local operation

Follow the [PowerShell quick start](../README.md). A successful demo prints an HTML path, JSON path and status. Repeat with `--max-steps 1` for a partial report. Use `demo noisy-normal` to verify abstention. These offline commands exit automatically. The testbed uses logical clocks and a maximum of 150 requests per run. All writes go to ignored artifacts except development tooling caches.

### Interactive smoke check

Start `python -m incidentpilot serve` in an environment with [console dependencies](../README.md). Keep that terminal open. In a second terminal on the same machine, check both endpoints.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
```

Expect `ok` and `ready` with the same version. A readiness check tests the local ledger in a rolled-back transaction. It may create an empty file. It makes no decision. If the service reports 503, check the detector config, runbook hash, dashboard files and ledger location, permissions and lock state. Restore the reviewed versions when needed. Do not delete the ledger to clear an error.

Use [the dashboard](http://127.0.0.1:8000/) to replay seed 42, inspect a citation and review the proposed circuit. Choose Back for a read-only walkthrough. Repeat at one tool step and confirm that no proposal is available. End the session to clear that history. Stop the server with Ctrl+C. Use `serve --port 8047` if the default port is occupied and adjust both URLs accordingly.

For 401 start a new session. For 429 wait for an active task or end a full session. A cancelled run retains its slot until its worker exits. A request with a lost response can be retried with the same submission key. When a decision response is lost, load the investigation to inspect its receipt before retrying. See the [HTTP contract](API_CONTRACT.md).

### Container smoke check

The optional runner needs Docker Compose with a running Linux engine. Start Docker Desktop and resume it if paused. Check that `docker version` shows both client and server. If the CLI is missing, open a new PowerShell window after installation. A missing server or a rejected engine connection must be resolved on the host. Keep the daemon private. Pull the image once if it is absent locally.

```powershell
docker version
docker compose -f testbed/compose.yaml config --quiet
docker compose -f testbed/compose.yaml pull replay
$env:PYTHONPATH = "$PWD\src"
python tests\e2e\compose_smoke.py
```

The [smoke test](../tests/e2e/compose_smoke.py) copies selected inputs into a temporary directory, validates the effective Compose settings and runs the CLI twice, once on the host and once inside Docker. It checks the summaries, output paths and exact bytes. The [Ubuntu job](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52060521840/job/160972242417) passed. The Windows engine was inaccessible from the development workspace.

To keep the reports, run `docker compose -f testbed/compose.yaml run --rm --pull never replay` from a trusted checkout with a disposable artifacts directory. This direct command mounts the checkout inputs read-only and the whole host artifacts directory read-write. Paths printed inside the container start with `/app`. The offline replay has no network, published ports or service dependencies. The HTTP console runs separately. A multi-container telemetry stack remains proposed.

Preserve the SQLite decision ledger for audit and deduplication. For a local rollback, restore a compatible source revision and its configuration together in a fresh worktree, then run the replay checksum test before generating reports. Do not mix historical manifests with new generator versions.

## Monitoring

- Request/run ID, type/status, model/data/config revision, stage latency, and error category.
- Health/readiness, resource consumption where measurable, success/error/timeout counters.
- Domain metrics from [EVALUATION_AND_TEST_PLAN.md](EVALUATION_AND_TEST_PLAN.md); avoid committing raw inputs to telemetry.
- Review thresholds using observed local baselines and intended capacity. Record alert owner/reason; a simulated alert is not production validation.

## Release and rollback

Pin app image/dependencies and artifact signatures/config; maintain previous known-good version in local registry or reproducible tag. Test migration on disposable data, record backup/recovery assumptions, and confirm artifact schema compatibility. For failure, stop new work, revert to previous compatible config/model, rerun smoke test and review run logs.

## Cost and hosting guardrails

Do not activate paid services or public hosting without user's authorization and a stated budget. Start from local/mock/simulation and bounded sample workloads. Record hosting and API cost assumptions separately from measured usage. Avoid secrets in frontend bundles.
