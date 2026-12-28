# From replay to private incident investigation

Stage 2A is a disposable, end-to-end service test and an independent public telemetry benchmark. Stage 2B is a proposed private hosting path. The offline simulator retains its frozen policy, SQLite approval ledger and synthetic console. It does not display Stage 2 data. The two applications do not share credentials, requests or evaluation cases.

## 2A — Reproduce the lab

On Windows, start Docker Desktop with the Linux engine and Compose v2. From a checkout at the repository root, use Python 3.12. No Python packages outside the standard library are required on the host for this command.

```powershell
docker version
docker compose version
python scripts/run_lab.py
```

The [runner](../scripts/run_lab.py) prepares random passwords and a fresh Compose project. It builds the lab image and downloads two models in a separate container that cannot access the lab network. The [Compose file](../stage2/compose.yaml) exposes no host ports. The database uses temporary storage. The runner removes that project's containers and model volume on normal or error exit. Images remain cached. Downloads need internet and several GB of free disk space. Run one checkout at a time because the local lab image tag is shared.

For a hosted run, select **Run workflow** on [PostgreSQL and Strands](https://github.com/goatedAreeeb/IncidentPilot/actions/workflows/live.yml) from the default branch. Anyone with a checkout can run the same containers locally. A successful hosted run publishes `incidentpilot-live` for 14 days. Open `observations.jsonl` to inspect three reports and `retrieval.json` to compare the search rankings. The [measured example](../experiments/STAGE2_LAB.md) remains available in Git. The hosted runner is disposable.

### How to read the result

1. The [catalog](../stage2/catalog.py) reads one inventory row with a reader role. A separate [fixture](../stage2/lab.py) holds a table lock only for the second read and rolls back in a finally block. The fixture verifies healthy, lock unavailable and healthy responses before sending observations to the investigator. It has no configurable target and is excluded from the cloud image.
2. The [runtime](../stage2/runtime.py) accepts only a trace ID, known SQLSTATE, elapsed milliseconds and corresponding HTTP status. It claims a trace once in PostgreSQL. Healthy requests bypass generation and retrieval. A failed trace gets a scoped, read-only Strands tool. There is no SQL, shell, generic URL or remediation tool.
3. The [index](../stage2/store.py) binds every passage to the corpus hash and encoder. It stores actual embedding vectors in pgvector. Exact cosine distance and PostgreSQL full-text search contribute five candidates each. Reciprocal rank fusion keeps three. The observed identifier must be present. Only a matching, locally verified passage can support a draft. A few dozen vectors do not justify an approximate index.
4. [Strands](../stage2/investigate.py) lets the model request the search. If the model skips it, the application discards that reply, executes the same registered tool and gives the verified text to a writer. Inspect `retrieval_route` to distinguish model selection from an enforced read. The model has at most two turns and one tool read. Unsupported or unsafe drafts become partial reports. Observed facts, the guide and unverified prose occupy separate fields. The lexical filter cannot prove factual accuracy. A person must review any draft.
5. The investigator writes a report but cannot read the report history or modify the catalog. The CI job checks three database reports, 16 vectors and HTTP 409 on duplicate delivery. It runs a separate text-only search comparison without passing SQLSTATE or guide titles. The [CPU experiment](../experiments/CLOUDWATCH.md) measures anomaly detection independently. No CPU alert is passed off as a diagnosed incident.

### Failure handling

| Symptom | Meaning and response |
| --- | --- |
| Docker reports a missing or inaccessible engine | Check that the server section of `docker version` works from the same terminal and Linux containers are enabled. |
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
