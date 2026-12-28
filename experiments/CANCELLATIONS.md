# What made two PostgreSQL statements time out?

**Development experiment on 2026-12-28.** [Hosted run 52280221205](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52280221205) on [78c964d](https://github.com/goatedAreeeb/IncidentPilot/commit/78c964d0e4de91d509e4d4ef02a729cd2033700b) on branch `feat/trace-scoped-cancellation`. See the [protocol](../benchmarks/CANCELLATION_PROTOCOL.md) for the fixed sequence, evidence thresholds and expected outcomes.

## What happened

Both timed requests returned HTTP 503 and SQLSTATE 57014. A lock blocked the first statement before it could run the delay. After rollback the second statement reached the delay. The original error code alone does not identify either wait. The catalog sampled the active backend while it was still waiting. The agent ran after recovery.

| Input | SQLSTATE | Read ms | Blocked / sleeping / other samples | Model choice | Diagnostic guide | Result | Investigation ms |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| Stock before lock | 00000 | 1 | n/a | n/a | none | healthy | 321 |
| Stock lock timeout | 55P03 | 181 | n/a | n/a | pg-55P03 | review | 13677 |
| Blocked cancellation | 57014 | 400 | 12 / 0 / 0 | LOCK | pg-55P03 | review | 5412 |
| Delayed cancellation | 57014 | 400 | 0 / 12 / 0 | DELAY | pg-57014 | review | 5448 |
| Stock after rollback | 00000 | 0 | n/a | n/a | none | healthy | 21 |
| Withheld trace | 57014 | 400 | n/a | n/a | none | partial | 22 |

The last row is a synthetic negative control. It reused the blocked request's elapsed time with a new trace ID. The workflow stopped at the trace lookup without asking the model or returning another request's evidence. The repeated original lock request returned 409. The investigator could neither list the wait table nor read completed samples via the database function.

The diagnostic guide is a reference to a check. For example, pg-55P03 explains which locks to inspect, while the cancelled request's own code remains 57014. Times cover separate operations. Read time measures the catalog's database statement. Investigation time includes setup for the investigator, evidence access and any model calls up to report persistence. A value of 0 ms is rounded.

## Does a model improve the decision?

| Selector | Correct diagnostic choices / 2 | Inputs |
| --- | ---: | --- |
| Fixed SQLSTATE lookup | 1 | Both codes select pg-57014 |
| Wait rule alone | 2 | At least two samples with no competing signal |
| Qwen choice | 2 | Plain English description of the measured waits |

These are matched decisions on the same two cases. The fixed lookup is scored directly from its mapping. The evidence rule is also the runtime verifier. The model chooses an allowed check before the verifier compares it to the rule. Qwen did not improve selection over this rule. The measured improvement over code lookup comes from collecting the wait evidence. With one induced case per condition there is no reliable estimate of generalization, false positives or tail latency.

The [retriever](../stage2/store.py) searched descriptive queries without guide codes. The lock guide ranked 2 with a fusion score of 0.03225806. The duration guide ranked 1 with a score of 0.03278689. Scores are sums of reciprocal ranks, not confidence probabilities. Only a verified match in the first three passes. The separate 16-question development retrieval check scored 13/16 first and 16/16 in the first three.

## Failures retained

- [First attempt](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52279208285) stopped on a rejected original lock draft before running the paired investigations. The earlier format category did not say which constraint failed. We normalized a small set of typographic marks, kept non-printable character rejection and collected both investigations before failing the job.
- [Second attempt](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52279686629) correctly routed the two cancellations, but the original lock draft failed its length check and both cancellation drafts failed the wait-content check. Rejected text was excluded from logs. The writer now receives a short fact sentence only after the diagnostic is verified. It is asked to retain that fact and add a guide-based check. The first turn still has to choose the diagnostic independently.

The writer paraphrased both supplied facts despite the instruction to preserve them. Its lock draft referred to lock age, where the source specifically names the age of the blocking transaction. Use the cited guide as the authority for that check. The writer is evaluated for acceptance by a lexical filter. No human usefulness or factual accuracy score was collected. The retrieval and drafting paths have been developed on these conditions. Keep human review and the evidence checks. Evaluate new situations and ambiguous waits before considering a broader rollout.

## Reproduction

Run `python scripts/run_lab.py` with Docker and Linux containers. The [workflow](../.github/workflows/live.yml) produces a downloadable artifact for 14 days. Extract it under `artifacts/live` and run `python -m benchmarks.cancellations artifacts/live/observations.jsonl` to reproduce the routing scores without Docker or LLM calls. The scorer checks report consistency against the local guides. It does not authenticate the artifact.

- GitHub-hosted Ubuntu 24.04 x86-64 CPU runner, CPython 3.12.12 container, PostgreSQL 16.12, pgvector 0.8.1, Ollama 0.17.7 and strands-agents@1.71.0.
- Model `qwen2.5:1.5b-instruct@65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. Seed 73, temperature 0, prediction budget 128 tokens, context 4,096. The two timed reads use no learned detector.
- Encoder `all-minilm:22m@1b226e2802dbb772b5fc32a58f103ca1804ef7501331012de126ab22f67475ef`, 384 dimensions. Sixteen original guides with SHA-256 `363225063353a819ff407c078dac6c1def92c6774a78d23abd9d9b00077d90e9`. See [model pins](../stage2/providers.py) and [dependency pins](../stage2/constraints.txt).
- The hosted test downloaded both models to its disposable runner. No raw logs or weights are tracked. No AWS deployment was involved. The cloud adapter has no wait collector. The simulator and its frozen final comparison are unchanged.
