# From replay to private incident investigation

Stage 2A is a disposable, end-to-end service test and an independent public telemetry benchmark. Stage 2B is a proposed private hosting path. The offline simulator retains its frozen policy, SQLite approval ledger and synthetic console. It does not display Stage 2 data. The two applications do not share credentials, requests or evaluation cases.

## 2A — Reproduce the lab

On Windows, start Docker Desktop with the Linux engine and Compose v2 or newer. From the repository root, use Python 3.12. The default command needs only the Python standard library on the host.

```powershell
python scripts/run_lab.py --check
python scripts/run_lab.py
```

The first command checks the CLI, Compose, Linux engine and configuration without downloading models, building images or creating containers. The launcher checks PATH first, then Docker Desktop's per-user and system install folders on Windows. It makes the CLI directory available to child processes so Compose can find its helpers. The user's PATH stays unchanged.

The [runner](../scripts/run_lab.py) prepares random passwords and a fresh Compose project. It builds the lab image and downloads two models in a separate container that cannot access the lab network. The [Compose file](../stage2/compose.yaml) exposes no host ports. The database uses temporary storage. The runner removes that project's containers and model volume on normal or error exit. Images remain cached. Downloads need internet and several GB of free disk space. Run one checkout at a time because the local lab image tag is shared.

For a hosted run, select **Run workflow** on [PostgreSQL and Strands](https://github.com/goatedAreeeb/IncidentPilot/actions/workflows/live.yml) from the default branch. The workflow publishes `incidentpilot-live` for 14 days. Extract it to `artifacts/live`. Local runs write a new `artifacts/live/pilot-…` subdirectory each time. Use the path printed at the end of the run.

Open **dashboard.html** directly in a browser. This portable report displays seven cases from one completed run. It has no external requests, action controls, database credentials or automatic refresh. The desktop and mobile screenshots come from the hosted browser tests. The original replay console stays isolated. Keep artifacts private if adapting this workflow beyond the controlled fixture.

The default local command compares the fixed threshold and nearest neighbors. To include Isolation Forest, install the pinned evaluation dependencies in a Python 3.12 environment first.

```powershell
python -m pip install -r requirements-eval.lock
python scripts/run_lab.py --check --forest
python scripts/run_lab.py --forest
```

To regenerate the dashboard from a trusted extracted artifact without a database or model server, use `python -m benchmarks.trace_study artifacts/live --forest`. Omit `--forest` to use only the standard library. The scorer reads `capture.jsonl` and `reviews.json`. It rewrites the local dashboard, `study.json`, `observations.jsonl` and `diagnostics.json`. Replay records the scoring host and preserves the source hashes. Use a copy to retain the original manifest. The SQL retrieval comparison is in `retrieval.json`.

### Reviewing a recorded investigation

Open [the recorded dashboard](../experiments/checkout-review.html) directly from a checkout. Its inputs are an approved projection of a measured Windows lab run. The seven cases use relative times and aliases. The original logs, database, and absolute identifiers stay outside Git. `python -S -m benchmarks.review` checks the reviewed payload hash, compares the HTML with the current UI assets, recomputes the wait rule, checks the displayed procedures, counts detector predictions and scores the stored model responses. It cannot authenticate the original host or independently reproduce primary measurements.

### Following a request

The credential-free [checkout service](../stage2/checkout.py) starts a fresh OpenTelemetry trace even if an incoming client supplied headers. It forwards a sampled W3C trace parent to a fixed catalog endpoint. The catalog passes the context explicitly to the database worker. The four measured intervals cover checkout, the HTTP client, the catalog handler and its inventory statement. The last span measures the client call to PostgreSQL. Setup, wait sampling and response processing can add time outside that span.

The [validator](../stage2/paths.py) checks the expected names, unique span IDs, parent chain, trace ID, nesting and statement timing. It rejects extra span fields. No SQL text, exception bodies, request baggage or credentials enter a span. Timing assumes a common host clock. The path travels with the lab response and is attached after the agent returns. There is no external collector. Trace IDs correlate observations inside this private network and do not authenticate callers.

During the lock the fixture also makes an HTTP read with a 60 ms read timeout. The expected 504 has only the checkout and client spans. It cannot establish why the server failed to reply. It never enters the SQL investigation endpoint. It appears separately from the six ordered reports below.

After the agent run, [trace review](../stage2/trace_review.py) checks the path and binds the verified diagnosis to a fixed search question. Six original cross-service procedures occupy a second, hash-pinned corpus in pgvector. The SQL corpus retains its 16 guides. Both use exact dense and full-text retrieval plus reciprocal rank fusion. A supported procedure must appear in the top three. The timeout has only caller-side guidance. The extra search is deterministic and occurs after draft generation. This step neither changes the model's answer nor grants it a new action.

See the [trace study](../experiments/CHECKOUT_TRACES.md) for detector inputs, limitations and measured outcomes, and the [original lab](../experiments/STAGE2_LAB.md) and [cancellation study](../experiments/CANCELLATIONS.md) for the earlier controls.

### How to read the result

`diagnostics.json` compares the model's selected checks with a fixed code lookup and with the evidence rule. To recompute it locally, extract the workflow artifact to `artifacts/live` and run `python -m benchmarks.cancellations artifacts/live/observations.jsonl`. The scorer uses the ordered fixture labels. It needs neither Docker nor model weights.

| Request | Expected evidence | Expected outcome |
| --- | --- | --- |
| Initial stock read | SQLSTATE 00000 | Healthy, no model calls |
| Stock read during exclusive lock | SQLSTATE 55P03 after the lock timeout | Lock guide and draft for review |
| Timed read with the lock held | SQLSTATE 57014, relation wait with a blocker | Inspect locks, using pg-55P03 as a diagnostic reference |
| Same timed read after rollback | SQLSTATE 57014, PgSleep without a blocker | Inspect duration, using pg-57014 |
| Final stock read | SQLSTATE 00000 | Healthy, no model calls |
| Negative control using a new trace | Same error and timing as the blocked cancellation, no matching samples | Partial report, no search or model calls |

The last row is a constructed control. The first five rows come from real HTTP requests. Repeating the original lock trace must return 409. The [fixture](../stage2/lab.py) releases its lock before the investigator starts. The agent cannot modify the catalog or replay a command.

### Why collect samples during the failure?

The [catalog](../stage2/catalog.py) runs the same timed query twice. Both requests have a 400 ms statement deadline and include a one-second delay in their projection. A second connection samples the active backend up to twelve times at about 20 ms intervals. A waiting table read cannot begin the delay until it acquires its lock. After rollback the read can reach the delay. See the PostgreSQL [wait event definitions](https://www.postgresql.org/docs/16/monitoring-stats.html) and [blocking information](https://www.postgresql.org/docs/16/functions-info.html).

The catalog saves counts before returning. The [runtime](../stage2/runtime.py) accepts only a hex UUID4, SQLSTATE, elapsed milliseconds and HTTP status. It claims a trace once. In the lab, a restricted [database function](../stage2/lab.sql) looks up the counters for an outstanding claim with the same trace and elapsed time. The investigator has no direct read privilege on the table. It cannot recover the samples after writing the report. Empty, weak or contradictory samples stop the investigation. The cloud adapter has no such source and abstains on 57014.

### What the model decides

For cancellations, Qwen sees a short description of the observed waits. It chooses LOCK, DELAY or UNKNOWN. An independent [validator](../stage2/waits.py) requires at least two matching samples with no competing signal. An invalid answer or disagreement stops before retrieval. A valid answer selects a fixed, parameterless Strands tool. The application dispatches that tool. No model text becomes a query or function name.

The [index](../stage2/store.py) binds each passage to a corpus hash and encoder. Exact cosine distance and full-text search return up to five candidates each. Reciprocal rank fusion keeps three. For cancellations the search uses descriptive text without the answer code. The matching guide must appear in the top three. The report keeps the original observation, the wait citation, the model choice, the ranked scores and the guide version separate.

Only after verification does the writer receive a short description of the observed wait and the retrieved diagnostic check. Its prompt asks it to retain the first sentence and suggest a next check. The application rejects unsupported identifiers, conflicting wait terms and certain unsafe text. It does not guarantee verbatim reproduction or factual accuracy. A person must review the result. The model's first choice is scored separately from draft acceptance.

The original 55P03 path still permits one model-initiated guide search or a mandatory read if the first answer bypasses retrieval. Each path allows at most two model turns and one guide search. Cancellations add one trace lookup. The 16-question retrieval comparison and [public CPU study](../experiments/CLOUDWATCH.md) remain independent of this diagnostic check.

### Measuring choices and model failure

Run `python scripts/run_lab.py --study` to produce `decisions.json` and `outage.json` alongside the normal lab artifacts. The [protocol](../benchmarks/DECISION_PROTOCOL.md) includes the 16 cases, two prompts, scoring and limits. The study runs in the credential-free checkout container, uses only local inference and does not change the live diagnostic prompt.

During normal operation the local provider checks both model digests on first use in each investigation. Healthy requests and missing or ambiguous wait evidence finish without contacting Ollama. A rejected pin or unavailable local model registry yields a partial report with reason `model_unavailable`. The model and encoder fields name configured targets. The audit shows actual calls. A statement cancellation retains its trace-bound counts and, if supported, a separate `wait_rule`. It cannot acquire an unverified model choice or draft through this fallback.

The outage drill stops the model container after the normal run. It issues new HTTP requests and verifies six saved outcomes, including withheld evidence. Hosted CI also checks claim counts, duplicate rejection and inaccessible samples after report persistence. These checks cover provider outages. A worker process crash or DB failure between claiming and saving still needs reconciliation.

### Failure handling

| Symptom | Meaning and response |
| --- | --- |
| Docker CLI not found | For a custom install, put the folder containing `docker.exe` on PATH in this PowerShell session and rerun the check. A standard Docker Desktop install is detected automatically. |
| Compose unavailable | Check that the selected Docker CLI has the Compose plugin. When several versions are installed, the first on PATH takes priority. |
| Engine unreachable or access denied | Start Docker Desktop and run the check in the same user's PowerShell. An isolated terminal can have different engine permissions. Check the active Docker context before retrying. |
| Linux engine required | Switch Docker Desktop to Linux containers and wait for it to finish starting. |
| Model pull fails or a digest changes | Check registry access and upstream provenance. Compare [model pins](../stage2/providers.py) with the intended distribution before reviewing any update. A missing model must fail the test. |
| HTTP 413, 415 or 422 | The private API requires JSON up to 1,024 bytes, no duplicate keys, exactly four fields, a hex UUID4 and a supported status pair. Do not send prompts or raw logs. |
| HTTP 409 or 429 | Duplicate trace or two active requests in this process. Respect admission limits. A crash after the claim requires operator reconciliation. There is no automatic takeover of a claim. |
| HTTP 503 or a partial report | The runtime failed to finish or lacked acceptable evidence. Inspect the fixed reason and audit in the controlled environment. Never retry by bypassing validation. |

The 90-second asynchronous budget covers the agent loop. Provider timeouts, database statement limits and a separate request-read deadline also apply. Initial index population and already-running synchronous calls can extend total elapsed time. The lab has no public authentication layer. Keep it isolated.

## 2B — Private deployment plan

[Strands](https://github.com/strands-agents/sdk-python) is the AWS open-source agent framework used in both images. Local inference uses [Qwen2.5](https://ollama.com/library/qwen2.5:1.5b-instruct) and [MiniLM](https://ollama.com/library/all-minilm:22m) through Ollama. Check distribution terms before redistributing models. No model files are included. The private target uses a separately approved Bedrock Converse model and Titan Text Embeddings V2 at 256 dimensions. Vectors from different encoders occupy separate namespaces. Cloud retrieval and draft quality need their own evaluation.

The [CloudFormation template](../infra/agentcore.yaml) defines one AgentCore runtime using existing resources. [AgentCore pricing](https://aws.amazon.com/bedrock/agentcore/pricing/) is usage-based. [AWS Free Tier](https://aws.amazon.com/free/) is time and service limited. Neither image builds nor template checks establish account eligibility, regional model access or a zero-cost deployment. Leave AWS disabled without verified coverage and operator approval. Creating a runtime, database or network can incur costs even when inference is disabled.

### Cost and access checks

The [project cost policy](../AGENTS.md#cost-policy-for-every-step) applies to every environment. Use `python scripts/run_lab.py` or the offline console by default. Neither requires an AWS account. Keep live provider calls and provisioning disabled. A Free Plan balance alone establishes neither model authorization nor enough quota to invoke it.

For no-charge checks, validate the template without creating a stack. Check plan status and expiration, model authorization, supported inference mode and the account's regional request and token quotas. Where a quota is zero or the account is unauthorized, stay local. Do not test access by issuing paid requests or upgrading the account.

CloudFormation rejects the default `ApproveCloudResources=false` before provisioning. The separate `EnableInference` parameter defaults to false. Both corresponding flags must be explicitly true before the runtime opens a Secrets Manager or Bedrock client. The lab never receives either flag. These checks do not meter charges or stop an existing resource. They do not replace owner approval, a verified usage bound or teardown.

### Before any cloud rollout

1. Confirm account, region, credit coverage, retention, IAM owner and teardown window. Select an existing private network, a restricted execution role, an immutable ECR tag and a separate PostgreSQL database with pgvector. Require review before enabling any paid services. Keep credentials outside Git and chat.
2. Use the [AgentCore HTTP contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-http-protocol-contract.html). The [Dockerfile](../stage2/Dockerfile) has a non-root `agentcore` target exposing port 8080. Build on ARM64 for the default runtime. CI checks the architecture, certificate bundle, disabled inference path and SDK requests with networking disabled and stubbed AWS responses.
3. A database owner creates a dedicated `investigator` login and applies only [schema.sql](../stage2/schema.sql) to an empty dedicated database. Never apply `lab.sql` to a managed database. Restrict access to the runtime's security group. Configure Secrets Manager with the username and password for that role. TLS hostname validation is required. Limit IAM permissions to the regional image, telemetry, named secret, approved models and required VPC operations. Provide private connectivity to dependencies.
4. Review a change set, permissions and rollback first. `EnableInference` defaults to false. A disabled runtime should answer `GET /ping` but reject a valid investigation with 503. Health alone only proves the process is alive. Before enabling any approved canary, confirm that invocation is restricted to identified IAM callers. Check a healthy event, a reviewed example, duplicate handling, redaction, latency, cost and model failure behavior.
5. For rollback, stop new submissions, disable inference and restore the previous runtime revision. Reconcile outstanding claims before replaying work. Remove temporary resources under the account owner's retention policy. The template does not own the RDS instance, VPC, role, secret or ECR repository.

### Production gates still open

Require an authenticated event source, per-tenant isolation, signed builds, an explicit retention policy, tested backup and recovery, safe handling of interrupted claims and operator-facing alerts. Evaluate the provider and retrieval against independently reviewed incidents in read-only shadow mode. Report unsupported claims, abstentions, investigator acceptance, tail latency, cost per investigation and alert episodes per host-day. No deployment or customer validation is claimed.

### Model decision

Keep the measurable baseline. Expand runbooks with versioned, permission-cleared postmortems, reviewed evidence and known outcomes. Split by service, incident family and time before experimenting. The public CPU samples do not contain verified diagnoses. The sixteen development guides are too small to establish generalization.

If a persistent error remains after better retrieval and tool selection, compare an adapter such as LoRA with the same base model and frozen retrieval on a new held-out set. Measure cited support, correct abstention, invalid tool use, latency and cost. Retain a tuned model only if the change improves the target error without degrading safeguards. Evaluate model hosting support separately before committing to any provider.
