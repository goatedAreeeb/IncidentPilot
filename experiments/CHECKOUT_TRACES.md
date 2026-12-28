# What can checkout infer after a failed inventory read?

**Experiment checkout-traces-v1** ran twice on 28 December 2026. The two development runs passed. A previous [image build](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52286199284) failed before measurement because the build context excluded the new corpus. The fix allowed that one file.

## Question and decision

Can a trace identify a slow dependency without making a claim about a server that never replied? Can a latency detector trained on healthy traffic find the shorter lock failure that a 250 ms rule misses?

Retain the checked trace path and scoped runbooks for lab review. Investigate nearest neighbors on a new workload. Keep all three latency methods in evaluation only. A slow dependency can be identified from timing. Distinguishing two cancellations requires the separate PostgreSQL samples.

## Measurements

Each run scored the same fault schedule on fresh HTTP requests, with a fresh database, fresh traces and a separate calibration set.

| Detector | Found in A | False alerts in A | Found in B | False alerts in B |
| --- | ---: | ---: | ---: | ---: |
| Checkout over 250 ms | 2/3 | 0/14 | 2/3 | 0/14 |
| Three nearest neighbors | 3/3 | 0/14 | 3/3 | 0/14 |
| Isolation Forest | 3/3 | 4/14 | 3/3 | 1/14 |

The fixed rule missed the 180 ms lock-budget failure in both runs. Isolation Forest flagged healthy traffic in both runs, despite a fixed training seed. The nearest-neighbor cutoff was 19.76 ms in A and 19.67 ms in B. The three fault distances in B were 179.96, 400.03, 399.86 ms. These are distances in feature space, not request durations.

| Investigation check | A | B |
| --- | ---: | ---: |
| SQLSTATE alone selected the appropriate cancellation diagnostic | 1/2 | 1/2 |
| Wait rule selected it | 2/2 | 2/2 |
| Qwen selected it and returned an accepted draft | 2/2 | 2/2 |
| Expected checkout procedure ranked first | 4/4 | 4/4 |
| Unmatched trace withheld the diagnosis | Yes | Yes |
| Caller timeout had only checkout and HTTP client spans | Yes | Yes |

Qwen matched the evidence rule on these two decisions. This gives no evidence of an accuracy gain over the rule. The writing step produced drafts for review. The verifier checks structure and evidence agreement, and cannot establish that every proposed check is useful.

## Protocol

1. Send 32 healthy checkout requests for calibration, then 12 fresh healthy controls. Send a healthy request just before injecting failures and another after recovery. Collect a lock timeout and two statement cancellations with different wait patterns. The scorer labels the three faults by fixture placement. It rejects overlapping trace IDs and unhealthy calibration or control requests.
2. For every complete trace subtract each child interval from its parent interval. Use checkout self time, HTTP client overhead, catalog self time and database call duration in milliseconds. No status codes, model responses, SQLSTATE or wait counters enter training. A 60 ms caller timeout lacks child evidence. A constructed negative control lacks a trace. Both stay outside the 17-request detector comparison.
3. Compare an end-to-end threshold with the third-neighbor Euclidean distance and scikit-learn 1.5.0 Isolation Forest (128 trees, automatic contamination, one worker, seed 73). Fit on calibration only. The neighbor cutoff is the larger of 5 ms and the maximum leave-one-out third-neighbor distance. One slow calibration request can make it insensitive.
4. For the two cancellations compare a code-only lookup, the wait rule and the guarded Strands decision. The trace reviewer separately searches six original procedures, including two distractors. Each of the four supported paths must retrieve its allowed procedure within three ranks. It cannot replace the original SQLSTATE. Both runs left the earlier 16-guide index and its benchmark separate.
5. Run B also opened the generated dashboard in offline Chromium. Both the keyboard case transitions and the 360 px wide review passed. The screenshot and HTML are in the run artifact.

## Provenance and reproduction

Both runs used branch `feat/checkout-traces`, GitHub-hosted Ubuntu 24.04 x86-64 with four logical CPUs reported by Python 3.12.8. The lab used PostgreSQL 16, pgvector 0.8.1, Ollama 0.17.7, OpenTelemetry SDK 1.46.2 and Strands Agents 1.71.0. The local chat model used seed 73, temperature zero, a 4,096-token context and up to 128 generated tokens per turn. Infrastructure checks used stubs. No cloud resources were provisioned. The workflow capped the lab job at 16 minutes. Model downloads and runner load vary. No service throughput or production latency claim is made.

- Run A used [5b407a1](https://github.com/goatedAreeeb/IncidentPilot/commit/5b407a149be78a5cec5acb9c75def9fb665b0331) and [lab job 161698963103](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52286434048/job/161698963103).
- Run B used [ace73f0](https://github.com/goatedAreeeb/IncidentPilot/commit/ace73f07c44a40074a4313e4d0b4ef2acafe3cfe) and [lab job 161868645922](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52336529009/job/161868645922).
- The [versioned manifest](checkout-traces-v1.json) keeps the input digests, model identifiers, individual predictions and distances for both runs. It contains no raw request logs. The hosted `incidentpilot-live` artifacts expire after 14 days.
- To repeat in a fresh Python 3.12 environment with Docker Compose, run the following from the repository root.

```powershell
python -m pip install -r requirements-eval.lock
python scripts/run_lab.py --forest
```

To rescore the same input, extract a hosted artifact into `artifacts/live` and run `python -m benchmarks.trace_study artifacts/live --forest`. Compare the hashes and predictions with the manifest. See [operator instructions](../docs/STAGE_2.md) for the output files and [implementation](../benchmarks/trace_study.py) for scoring.

## Limits and next evaluation

The fixture controls the faults. The queries, service topology and procedures were designed together. Repeating the same three failures on two hosts measures repeatability under runner variation. It does not create six independent incident families or justify confidence bounds for production. The timing check depends on a shared clock. There are no customer incidents, independent reviewers, multi-tenant authorization or production deployment in this experiment.

Before changing alerting, collect a separate authorized workload with sustained healthy load, rate changes, network degradation and previously unseen failure families. Freeze the feature transform and thresholds first. Compare false alerts per service-hour, time to detection and reviewer-supported explanations. Leave the frozen replay study and public CloudWatch results intact.
