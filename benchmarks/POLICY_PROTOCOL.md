# Matched policy comparison v1

**IP-F10, NFR-01, NFR-02, NFR-05.** Can inspecting more than the lead hypothesis uncover more of a simultaneous incident? Does it also improve first-choice accuracy or reduce latency? Record all results, including ties and regressions. Do not use the final suite to change the policy.

## Inputs and freeze

Use only the original synthetic stack-v1 generator. The [manifest](../configs/policy-suite-v1.json) fixes the stratum order and disjoint block starts. The seed is the block start plus the zero-based stratum index. Use two blocks (28 replays) during development and reserve five fresh blocks (70 replays) for the final frozen comparison. Each block has two controls and 12 faults. Reserve all windows from each run together. The families are shared across splits, so this measures new instances within known families. Never fit or calibrate on these inputs. Fit Isolation Forest only on the original 12 normal training runs. Keep the application, generator, detectors, corpus and acquisition budgets unchanged.

Each fault family appears as a single fault, one member of an overlapping pair, a local logging failure and a runbook timeout. For pairs, inject both faults on the same requests and interval using the same healthy random stream. Add the second leaf's extra latency to the API and frontend. Score the pair as one incident with two true roots. In the masked condition change the affected leaf's local log code to OK while retaining latency and caller errors. This simulates erroneous instrumentation, not missing records. A timeout raises TimeoutError at the retrieval boundary without a wall-clock sleep. Normalize every transformed event and assign new identifiers. Runtime policies receive only normalized events. Labels and scenario fields stay in the evaluator.

## Matched policies

All use the same threshold detector, first episode, local error requirement, eight-call ceiling, two-second cooperative deadline, zero retries and scoped read-only evidence tool. Only the normal application generates proposals. The study makes no approval decisions. No external model calls or tokens are involved.

| Policy | Behavior |
| --- | --- |
| full | Unmodified triage-v1, verify each candidate and retrieve one diagnostic for the lead |
| flat_all | Verify all candidates as in full, removing the topology bonus and caller citation |
| lead | Same ranking, verify just the lead and retrieve its diagnostic |
| flat | As lead, remove the topology bonus and caller citation |
| first | As lead, select the earliest local error and break ties alphabetically without the score |
| no_book | As lead, omit retrieval and record a diagnostic without a runbook |

Compare full to flat_all for the effect of the graph with equal output capacity. Compare full to lead for breadth of evidence gathering. A one-result policy cannot name both roots by construction. Use that difference only to quantify coverage and cost. Evaluate single-result ranking and retrieval changes against lead. The five alternatives are deterministic benchmark policies. They do not represent language models. Retrieval happens after ranking, so its ablation measures diagnostic availability and call cost. Do not equate a deliberate omission of retrieval with resilience to a tool failure.

## Metrics and decisions

- Reuse [development episode matching](PROTOCOL.md) for threshold and Isolation Forest. Count one hit per overlapping incident and count additional episodes as false positives.
- Over all fault cases count any true root at Top-1 and Top-3 and **all** true roots within the first three. Count partial reports with verified hypotheses as ranked. Abstentions are misses. Also report both roots at three for pairs alone, controls with an unsupported diagnosis, correct lead-specific runbook IDs, status counts and per-block variation. A runbook hit requires a true lead and its reviewed document.
- Count successful and attempted tool reads, repeated identical tool/service reads, timeout states, and unique source records per report. Require exact source identity, same-trace local log, metric and span support, matching caller error where claimed, and successful counterexamples. Abort on invalid evidence, excess calls, or a proposal on a partial or abstained result. These checks measure provenance, not causal truth. Approval compliance is covered by separate contract and browser tests.
- Rotate policy order by replay index. Measure normalized events to in-memory findings, including windowing, ranking and tool reads. Measure detector scoring separately on precomputed features. Exclude replay, fitting, verifier, approval, network, UI and output writes. Include the first observation and use nearest-rank P50/P95 milliseconds. Collect process CPU and wall time for the study. Compare deterministic per-run results separately from clocks and host metadata.
- Report differences descriptively, with no significance claims. Count an improvement in joint diagnosis only if more pairs have both roots in the top three without losing Top-1 hits or adding control diagnoses. Report any cost in calls or latency separately. Keep failures and abstentions visible. No automatic production change follows this comparison.

## Reproduction

From the checkout root with CPython 3.12.8, the evaluation lock installed and `PYTHONPATH` pointing to `src`, run `python -m benchmarks.evaluate_policy`. This defaults to development. The explicit final mode requires a matching frozen source digest, checked against the [freeze record](../configs/policy-freeze-v1.json). Only the development split belongs in CI. The full per-run export stays under ignored `artifacts/`. Source and result digests allow readers to verify reproduction independently of the operating system.
