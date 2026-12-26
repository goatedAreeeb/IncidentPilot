# Local replay and diagnosis experiment

**Completed 2026-12-25 · development evidence only**

Project IncidentPilot. Branch `feat/local-triage`. Detector revision `0eced09`. Investigation revision `4cf7c76`. The [machine-readable summary](results-v1.json) records full commit IDs, run IDs, hashes, environment and failures. Replaying the current tree can change the whole-source hash. Compare the prediction hashes for reproducibility across unrelated source edits.

## Question and decision

Does a learned detector improve detection over a persistence rule, and does rewarding corroborating caller failures change root-cause ranking? Use the threshold for the local demo. Isolation Forest produced additional alarms without improving recall. Same-trace caller evidence helps explain propagation, but it showed no ranking gain here. Investigate ambiguous or overlapping faults in a new development suite before drawing a stronger conclusion.

## Inputs and procedure

- Original `stack-v1` synthetic data with `telemetry-v1` normalization. No external data, pretrained weights or paid calls. The simulator is the data source. Each trace contains one request at each of five services. Every request generates a metric, log code and parent trace record. There are 2,250 events per run.
- [Predefined protocol](../benchmarks/PROTOCOL.md) and [detector settings](../configs/detection-v1.json). Config SHA-256 `9fa189ad2c3d526f2140abf8413af517ca1b549136c5992b856293a4c871e683`. Twelve normal training runs (100–111), 20 validation runs (201–220) and 20 held-out development runs (301–320). No seed crosses a split. The eventual final research suite remains uncreated.
- Each split has four examples per fault family plus four normal and four noisy controls. The selected training set yields 360 windows per service. Isolation Forest uses 64 trees per service, contamination 0.02, one job and random state 73. The threshold uses configured per-service mean latency or at least 40% errors. Both require two consecutive qualifying windows. Predictions start at the second window.
- One positive interval overlap earns one match per incident. Extra episodes are false positives. Report micro-averaged precision, recall and F1. The matching rule does not penalize slow detection if some overlap remains. Separate full-interval inspection is necessary.
- Windows 11 build 26300, Intel64 family 6 model 183 stepping 1, 16 logical CPUs. CPython 3.12.8, scikit-learn 1.5.0, NumPy 1.26.4, SciPy 1.17.1, joblib 1.5.3 and threadpoolctl 3.6.0. See [pinned packages](../requirements-eval.lock). No GPU required.

## Detector results

| Split | Detector | TP | FP | FN | Precision | Recall | F1 | P50 ms | P95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Validation | Threshold | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.092 | 0.105 |
| Validation | Isolation Forest | 12 | 2 | 0 | 0.857 | 1.000 | 0.923 | 4.112 | 4.721 |
| Development holdout | Threshold | 12 | 0 | 0 | 1.000 | 1.000 | 1.000 | 0.093 | 0.100 |
| Development holdout | Isolation Forest | 12 | 3 | 0 | 0.800 | 1.000 | 0.889 | 4.217 | 4.590 |

Latency measures detection and episode construction on one precomputed run. Nearest-rank percentiles use 20 calls per detector per split on a single execution. Whole evaluation time for both detectors including fitting and replay was 3.381 s on validation and 3.385 s on holdout. Peak process working set was 127,856,640 and 128,458,752 bytes respectively. These measurements used `perf_counter` around `evaluate(split)` in separate Python processes and `psutil 7.2.2` to read Windows peak working set. Hardware load and interpreter startup affect timings. No statistical superiority claim is justified by four seeds per family.

### Failure analysis

- Validation seed 203 produced an Isolation Forest alert on the healthy API at window 12. The mean was 50 ms with zero errors.
- Validation seed 209 produced an extra cache alert at window 29 after the database recovered. Mean cache latency was 2 ms with zero errors. A two-sided outlier score can flag unusually fast responses. Healthy training data also has no variation in the error feature.
- Holdout noisy controls 305 and 306 produced one false episode each at window 16. Control 307 produced one at window 2. These align with the injected non-incident latency spikes. No changes were selected from these outcomes.

## Investigation results

On validation, the complete policy and the ranker with the caller bonus disabled both scored 12/12 Top-1 and 12/12 Top-3 with 0/8 unsupported diagnoses. All 48 attempted read-only calls succeeded and 132 cited event records matched the corresponding replays. This checks provenance only. Independent human judgments of relevance and unnecessary calls remain outstanding.

From normalized events through in-memory report generation, P50 was 2.556 ms and P95 was 2.977 ms across all 20 validation runs, including abstentions. Replay, JSON and HTML output were excluded. No model tokens were used. The injected fault emits a distinctive local error while its callers emit dependency errors. These clean signals make the ranking task easy. The results do not establish an advantage over other agent architectures or generalization to real outages.

## Reproduction

From the repository root in PowerShell, use the [setup steps](../README.md) and a Python environment with the pinned evaluation packages.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m incidentpilot evaluate --split validation
python -m incidentpilot evaluate --split holdout
python benchmarks\evaluate_rca.py
```

The matched detector commands recreate per-run events, labels, telemetry checksums, model recipe and version metadata under `artifacts/detection-v1-{split}.json`. The RCA command writes `artifacts/triage-v1-validation.json`. The exact model recipe is hashed, and no fitted pickle is retained. Replacing these local outputs does not edit the tracked experiment record.

A fresh Git archive of `4cf7c76` reproduced the validation prediction digest `07987ac4a62f405d6160ec317e271dc2cb5577945276399393c73bff82566a56` and the investigation digest `b1c0ab3ecb08e82bd309661f42fbb265e81d3635d429e2b544fb56026d2b675e`. The default HTML report was byte-identical. The held-out test was left untouched after its recorded evaluation.
