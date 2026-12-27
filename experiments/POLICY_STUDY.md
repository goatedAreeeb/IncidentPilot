# What does a broader investigation buy?

**Completed on 2026-12-27.** The full policy returned both affected dependencies among its first three candidates on all 15 simultaneous faults. A version with the graph bonus and caller citation removed did just as well. **The study found no ranking advantage from the graph.** The full policy made 195 tool calls across 70 runs, compared with 90 for a policy that inspected only the lead.

## Question and design

We tested whether investigating beyond one candidate improves joint diagnosis, first-choice accuracy or latency. [Revision 81cde97](https://github.com/goatedAreeeb/IncidentPilot/commit/81cde970d24f7d4575ff03b6aa098029a839739b) on `feat/gate-6-policy-study` froze the [protocol](../benchmarks/POLICY_PROTOCOL.md), [case blocks](../configs/policy-suite-v1.json) and [source and development digests](../configs/policy-freeze-v1.json) before the final run. The full policy calls the same `investigate` function as the console. All five alternative policies are read-only experiment code. Each received the same normalized observations and a ceiling of eight calls and two cooperative seconds. No LLM, paid service, shell tool or actual approval was involved.

The development set contained 28 replays. It showed why a comparison with a single-result policy alone cannot isolate the graph's effect. The final design therefore included an equal-capacity graph ablation. After freezing, we ran a separate 70-replay set once on Windows. Each block began at seed 9000, 9100, 9200, 9300 or 9400 and contained 14 distinct seeds. All results below refer to that final set. [Machine-readable results](policy-suite-v1.json) also include the development measurements, package versions, split IDs, source, corpus, recipe and output hashes.

| Condition | Runs | Full policy outcome |
| --- | ---: | --- |
| Healthy and noisy controls | 10 | Abstained on all ten, no proposed diagnosis |
| One dependency fault | 15 | Complete reports with the injected service first |
| Two concurrent dependency faults | 15 | Complete reports with both roots in the first three |
| Local error log incorrectly reports success | 15 | Detected the incident and abstained on its cause |
| Runbook retrieval times out | 15 | Retained ranked evidence in a partial report and withheld simulation |

A pair is one incident with two true roots. Top-1 and Top-3 count any true service in the respective prefix. All@3 requires every injected service within the first three. The denominator includes abstentions. Partial reports can earn ranking credit. Only 30 of 60 incidents yielded a complete report.

## Matched results

| Policy | Top-1 / 60 | Top-3 / 60 | All@3 / 60 | Both roots / 15 | Correct books / 60 | Reads OK / attempted | P50 ms | P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full investigation | 45 | 45 | 45 | 15 | 30 | 180 / 195 | 1.982 | 3.131 |
| All candidates without graph | 45 | 45 | 45 | 15 | 30 | 180 / 195 | 1.940 | 2.683 |
| Lead only | 45 | 45 | 30 | 0 | 30 | 75 / 90 | 1.973 | 2.763 |
| Lead without graph | 45 | 45 | 30 | 0 | 30 | 75 / 90 | 2.042 | 2.661 |
| First local error | 45 | 45 | 30 | 0 | 30 | 75 / 90 | 1.896 | 2.716 |
| Lead without retrieval | 45 | 45 | 30 | 0 | 0 | 45 / 45 | 1.706 | 2.134 |

The graph and equal-capacity ablation returned identical service orders in all 70 cases. They each hit 9 of 12 first choices and all three pairs within each of the five blocks. Single-result policies can never recover two causes. In this generator both leaves fail on the same requests and the direct caller reports dependency errors on those traces. The graph bonus rewards both leaves, leaving the tie unchanged. Alphabetical order then favors cache in 10 pairs and database in five. Upstream never ranked first in a pair.

The full investigation checked 550 cited records across reports. Every cited record matched its source and passed the trace, log, metric, span and counterexample checks. This establishes record consistency. It does not measure whether an engineer would find each citation helpful. There were zero repeated tool/service reads within an investigation. All 15 unsuccessful full-policy reads were forced timeouts. The no-retrieval variant avoids those calls and provides no diagnostic passage. No policy named a root on a control. Approval retry and conflict behavior are exercised separately in [contract tests](../tests/contract/test_console.py).

| Detector | TP | FP | FN | Precision | Recall | F1 | P50 ms | P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Threshold | 60 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.095 | 0.112 |
| Isolation Forest | 60 | 6 | 0 | 0.909 | 1.000 | 0.952 | 4.339 | 4.981 |

Isolation Forest was fitted to 12 healthy training runs with seed 73 using [detection-v1](../configs/detection-v1.json). Its false episode counts by block were 0, 0, 2, 1 and 3. Five occurred on controls and one preceded a true fault. A two-sided outlier detector can flag normal variation. Keep the threshold as the demo default. No threshold or model was changed based on final outcomes.

## Failure examples and limits

- Seed 9008 had a database fault over ticks [7,16). Both detectors flagged [8,16), but the masked database log left no verified local cause. The policy abstained without tool calls.
- Seed 9011 retained database evidence when runbook retrieval failed. Three of four reads succeeded. The partial result counted as a ranking hit and a missing diagnostic.
- Seed 9200 was healthy. Isolation Forest flagged [23,24). The threshold stayed silent.
- Seed 9412 had a cache fault over [11,18). Isolation Forest also flagged [7,8), an extra episode counted as a false positive.

The synthetic fault families, topology and error vocabulary are shared across splits. These are new seeds within known conditions. The fixed mix of failure modes drives the observed 75% first-choice rate. Five balanced blocks cannot establish performance on new services or real outages. Ranking scores are uncalibrated. Timings include abstentions and immediate injected failures. They cannot estimate user-perceived response times. No improvement in first-choice accuracy or latency was demonstrated. Keep the broader inspection for traceability and multiple candidates. A future study needs fresh cases with asynchronous or ambiguous propagation.

## Environment and reproduction

Windows 11 build 26300, Intel64 Family 6 Model 183 Stepping 1, 16 logical CPUs, CPython 3.12.8 and scikit-learn 1.5.0. The timed study used 7.957 seconds of wall time and 7.438 seconds of process CPU from model setup through aggregation. It excludes interpreter startup, dependency checks and final file publication. Peak memory was not sampled. Policy timings cover normalized events to in-memory findings. Detector timings cover scoring precomputed features and merging episodes. The first observation is included. Percentiles use nearest rank across 70 runs per variant.

Install the pinned evaluation packages as in the [README](../README.md). Reproduce development with the following commands in PowerShell.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m benchmarks.evaluate_policy --split development
```

The [Ubuntu verification](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52073687886) reproduced the Windows development source, split and prediction digests. CI never generates final examples. To independently reproduce the **published frozen result** from revision `81cde97`, use the following command only for verification. Any future tuning needs a new evaluation set.

```powershell
python -m benchmarks.evaluate_policy --split final --frozen-source f0425d8e3b2935f845bccc33a27d1f125b941e514f745cb6f09844c446cac441
```

The command writes `artifacts/policy-suite-v1-final.json` including seeds, replay IDs, telemetry checksums, labels, intervals, ranked services, tool outcomes and timings. Compare `predictions_sha256` with `d54addcd55919d023a5adbf948724afee68800763f581c8be2ee41483bbe9cb3`. The full export hash also covers machine-specific timings and is expected to vary. Never use these outcomes for model selection.
