# Does Qwen choose the right diagnostic?

**Decision v1 · 30 December 2026 · completed development study.** The evidence rule agreed with the stated policy on 16/16 designed cases. The existing Qwen prompt agreed on 12/16, and a longer prompt that described the policy agreed on 8/16. Keep the evidence gate. Reject the proposed prompt change. Neither result justifies giving the model authority over a new tool.

## What the comparison tests

The question is whether Qwen can apply a specific decision policy when evidence is sparse, contradictory or partly irrelevant. The proposed alternative spells out when to choose LOCK, DELAY or UNKNOWN. [Protocol and fixed inputs](../benchmarks/DECISION_PROTOCOL.md) were committed before the first model run on this challenge.

The 16 synthetic summaries are balanced between eight supported inspections and eight required abstentions. These are deliberately selected boundary cases, not independently adjudicated incidents. The rule directly implements the label specification. Its perfect score is a consistency check, not evidence of perfect diagnosis. No protected replay or public telemetry labels were used.

| Method | Policy matches / 16 | Correct abstentions / 8 | Missed supported / 8 | Unsupported inspections | Invalid responses |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rule alone | 16 | 8 | 0 | 0 | 0 |
| Current prompt, raw | 12 | 6 | 2 | 2 | 0 |
| Current prompt, guarded replay | 14 | 8 | 2 | 0 | 0 |
| Explicit policy prompt, raw | 8 | 7 | 7 | 1 | 0 |
| Explicit policy prompt, guarded replay | 9 | 8 | 7 | 0 | 0 |

Each raw prompt had 16 actual, isolated Strands calls with no tools. Both guarded rows are computed from those predictions. They preserve a proposed action only if the wait rule supports it. In service, insufficient evidence stops before inference. The experiment deliberately asks about those inputs to measure what the guard prevents. No unsupported proposal executed.

## Inspect the four current-prompt misses

| Case, one-based | Locks | Sleeps | Other | Expected | Qwen |
| --- | ---: | ---: | ---: | --- | --- |
| 6 | 4 | 0 | 3 | LOCK | UNKNOWN |
| 7 | 1 | 0 | 0 | UNKNOWN | LOCK |
| 8 | 0 | 1 | 11 | UNKNOWN | DELAY |
| 14 | 0 | 10 | 2 | DELAY | UNKNOWN |

Qwen accepted both single-sample cases but abstained twice when sufficient evidence coexisted with unclassified samples. The explicit prompt answered UNKNOWN in 14 of 16 cases. Its apparent reduction in unsafe proposals came with a loss of coverage. The test does not isolate the cause of that behavior. More prompt text did not improve the target metric in this run.

The current prompt took 22.151 s summed over 16 calls, median 1,359.5 ms, range 715–2,856 ms. The explicit prompt took 30.461 s, median 1,931.5 ms, range 923–2,861 ms. Elapsed time includes SDK setup per turn and may include cold starts. The small, non-random, paired cases cannot estimate population accuracy or a production latency distribution.

## Repeatability

Two subsequent CI executions repeated the 16 inputs. The first run remains the primary result. These are repeat measurements of the same cases, not 48 independent examples.

| Execution | Current raw | Current guarded | Explicit raw | Explicit guarded | Unsupported current raw / guarded |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Initial](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52633652948/job/162877947704) | 12/16 | 14/16 | 8/16 | 9/16 | 2 / 0 |
| [Review branch](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52634519230/job/162880855857) | 8/16 | 11/16 | 8/16 | 9/16 | 3 / 0 |
| [Main](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52697674486/job/163089277509) | 8/16 | 11/16 | 8/16 | 9/16 | 3 / 0 |

Cases 5, 8, 9, 12, 13 and 16 changed between the first and second current-prompt executions. Case 12 is especially instructive. Six blocked and six sleeping observations should force abstention. The first raw answer was UNKNOWN, but both repeats suggested DELAY. The service's pre-inference check would withhold this input. Both repeated runs had identical predictions. The explicit prompt returned identical labels across all three runs but missed seven of eight supported inspections each time.

Recorded digests, seed, temperature, SDK version, Python version, CPU count and machine architecture matched. The study did not record every source of numerical or scheduling variation, so its cause remains open. Treat exact re-scoring of a stored run and reproducibility of new inference as separate properties. The [repeat records](decision-repeats-v1.json) preserve predictions, timings, job identifiers and configuration. Run `python -S -m benchmarks.review` to compare them by case.

## Model outage

After the study, CI stopped the lab model container and sent fresh requests over the private network. Two healthy observations remained healthy, the lock timeout yielded a partial report, and both cancellations retained the correct wait evidence and separate rule output. The unmatched control stopped before choosing a cause. None produced a model choice, generated draft or retrieved guide. Investigation times were 26–32 ms in this outage drill, which omitted inference entirely.

The duplicate returned 409. PostgreSQL had 12 claims and 12 reports including the six prior observations, no unmatched claims and no remaining samples readable through the scoped function. No extra retries or cloud fallback were enabled. The earlier [isolated outage run](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52633043495/job/162875933109) also passed. Failure after a process crash, a hung provider or a database outage remains a separate risk.

## Reproduce or inspect

- First scored run on `feat/investigation-review` at [4521a4f](https://github.com/goatedAreeeb/IncidentPilot/commit/4521a4fca4b2d262b456e072aaadef3a5f8e38d9) in [job 162877947704](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52633652948/job/162877947704). This report retains the first run even if later CI results differ.
- GitHub-hosted Linux x86-64, four logical CPUs reported, Python 3.12.12, Strands Agents 1.71.0, Ollama 0.17.7, Qwen 2.5 1.5B Instruct, seed 73, temperature zero, 4,096-token context and 128-token output cap. [Manifest and predictions](decision-v1.json) include model, prompt and case digests plus all 32 timings. The [scorer](../stage2/decision_eval.py) contains the explicit case labels.
- From the repository root, run `python -S -m benchmarks.review` with Python 3.12. It checks saved outputs and scores against the fixed inputs, with no external calls.
- To run a new study, use `python scripts/run_lab.py --study` with Docker Desktop in Linux mode. Inspect `decisions.json` and `outage.json` in the directory printed after cleanup. The new run does not replace the original evidence.
- [Offline dashboard](checkout-review.html) comes from a separate Windows lab capture. Its trace IDs are aliases and its elapsed times are original. Its 401 ms queries and two accepted drafts are separate observations from the synthetic prompt challenge. No examples from the dashboard were added to the decision cases.

## Decision

The model cannot improve the deterministic admission criterion. Its potential value is in explaining evidence and suggesting a useful next diagnostic. Test that separately with independently labelled packets, blinded reviewers, time to the correct next action and unsupported claims. A slower report with unchanged correctness would favor the simpler baseline.
