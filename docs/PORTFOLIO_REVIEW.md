# IncidentPilot engineering review

**30 December 2026.** Scope covers the [starting revision](https://github.com/goatedAreeeb/IncidentPilot/commit/3d9d249fb4ea2d6930849bdc700397c503fd7c1b) and the evidence linked below. This is an engineering assessment, not an external hiring panel or production certification.

## Hiring decision

| Reviewer | What I would credit | What would stop me from going further |
| --- | --- | --- |
| Senior AI engineer | The author can reproduce a real PostgreSQL failure, isolate an evidence source, reject invalid tool choices and run an ablation. | Two highly constrained cancellation choices cannot demonstrate general incident diagnosis. The same signal both informs the model and decides whether its answer is allowed. I would ask where generation improves a human decision. |
| Technical recruiter | I would shortlist this for an applied AI or backend internship if the candidate can explain the paired failure and the negative results. The [offline review](../experiments/checkout-review.html) now makes that interview practical. | Listing Bedrock deployment, production reliability, time saved or autonomous remediation would overstate the work. A long technology list obscures what the author actually tested. |
| Engineering manager | I would approve a bounded, read-only evaluation. The lab separates suggestion from action and now tests failure with the model server stopped. | I would block an on-call rollout. There is no tenant identity, recovery procedure tested after worker death, measured user benefit, or acceptable alert budget on the public series. |

## Evidence by dimension

| Dimension | Judgment | Why |
| --- | --- | --- |
| Technical depth | Strong in a narrow path | OpenTelemetry context crosses HTTP and a database worker thread. The catalog samples waits while the statement is still active. The path verifier assumes one fixed, nested, same-clock chain. It cannot represent fan-out, retries or clock skew. |
| Real-world usefulness | Plausible, unproven | Distinguishing an active blocker from an intentional delay is useful. The fixture supplies controlled causes and privileged samples. Nobody independently scored the quality or usefulness of the proposed next check. |
| Architecture and scalability | Single-host lab | The HTTP handler admits two investigations per process. A synchronous worker holds a DB connection during inference. Exact search scans a tiny corpus. The [runtime](../stage2/runtime.py) has no durable work queue, tenant isolation or benchmark under sustained load. |
| AI evaluation | Transparent, narrow | Full-text, dense and hybrid retrieval all returned 13/16 first-place hits in the [development comparison](../experiments/STAGE2_LAB.md). The [frozen simulator](../experiments/POLICY_STUDY.md) showed no ranking gain from the graph. [Model decisions](../experiments/DIAGNOSTIC_REVIEW.md) measure agreement with a policy. They do not measure operator benefit. |
| Reliability | Improved for one outage | Provider initialization used to follow the durable claim even for a healthy event. A tag lookup failure could leave the claim without a report. The new [outage test](../stage2/outage_check.py) exercises the service with Ollama stopped. A worker crash or failed report insert can still strand a claim. |
| User experience | Reviewable after the run | A reviewer can compare evidence and timing without a model download. The dashboard is a snapshot. The interactive simulator has a separate data model. There is no continuous incident feed, durable review queue or operator feedback dataset. |
| Deployment readiness | Pre-deployment | The private ARM64 image, SDK stubs and infrastructure checks are build evidence. No managed runtime deployment, verified access boundary, restore drill or production rollback has been demonstrated. [Remaining gates](STAGE_2.md#production-gates-still-open). |
| Documentation and reproducibility | Reproducible scores, limited replay | The portable dashboard replaces expiring artifacts as the first demo. The standard-library verifier re-scores stored choices. Full inference still needs Docker, model downloads and compatible hardware. A digest cannot establish the origin of an unpublished capture. |
| Differentiation | Best at failure analysis | The strongest demonstration is that the same SQLSTATE and 401 ms duration hid two different waits. The abstention case and the stopped-model drill show what evidence is required. The agent framework alone adds little differentiation. |

## Priorities

Ordered by expected value to an engineering reviewer, adjusted for effort and prerequisites. Effort is a planning estimate for one engineer, excluding access approvals or waiting for external reviewers.

| Rank | Improvement | Impact | Effort | Dependency and acceptance evidence |
| --- | --- | --- | --- | --- |
| 1 | Expose what the model adds and what the rule prevents | Very high | 1–2 days | **Implemented.** Freeze supported and conflicting cases, preserve all predictions, re-score offline and compare both prompts and the rule. [Protocol](../benchmarks/DECISION_PROTOCOL.md). |
| 2 | Keep evidence usable when inference is unavailable | Very high | 1–2 days | **Implemented for model outages.** Six new reports with Ollama stopped, no invented citations, replay returns 409 and every claim resolves. [Drill](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52633043495/job/162875933109). |
| 3 | Make the primary demo inspectable without installation | High | 0.5–1 day | **Implemented.** A sanitized measured snapshot, actual response delays, retrieval fallback disclosure, source parity and [browser acceptance](../tests/e2e/trace_browser.py). |
| 4 | Test human benefit on independently labelled incidents | Very high | 1–3 weeks plus recruitment | **Next.** Obtain permission-cleared incident packets and two reviewers. Freeze labels by service and time. Blind and counterbalance rule-only versus model-assisted reports. Compare correct next action, unsafe claims, abstention and decision time, including review time. |
| 5 | Test crash recovery and capacity | High | 3–5 days | Define replay and idempotency semantics. Kill a worker after claiming, after inference and before persistence. Reconcile safely without repeating a chargeable call. Measure queue delay and tail latency during saturation. |
| 6 | Validate alert quality on a fresh workload | High | 1–2 weeks | Agree on an alert budget first. Use an untouched time range and distinct services. Report episodes per service-day, misses and detection delay. Keep the earlier [public CPU results](../experiments/CLOUDWATCH.md) frozen. |
| 7 | Enable a private shadow deployment | Medium until 4–6 pass | 1–2 weeks | Requires approved access and cost boundaries, tenant and retention controls, signed images, monitoring and rollback evidence. No resources provisioned for this review. |

## What would change the verdict

The first repeat of the fixed diagnostic challenge changed six of sixteen current-prompt decisions. The recorded model digest, seed, input and prompt hashes matched. This makes a single accuracy number a poor basis for approving the model. See the [repeat analysis](../experiments/DIAGNOSTIC_REVIEW.md#repeatability).

A useful next result would show whether engineers make better decisions faster after reading a model draft. A rule-only report may win once the model's latency and review cost are included. In the recorded Windows run, model-assisted investigations took 8.84–80.71 seconds. These three observations cannot support a latency percentile or a time-saved claim.

Keep predictive alerts disconnected from paging. The public CPU study found 14/15 labelled events with Isolation Forest but also 720 unmatched alarm episodes. Unmatched episodes can include missing labels. They still represent a triage burden. Do not tune against that scored segment or infer operational precision from the three checkout faults.

Defer fine-tuning and additional orchestration frameworks until independent evidence identifies a recurring failure that a simpler rule, retrieval correction or report template cannot address.
