# IncidentPilot — Data and Machine Learning Specification

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

## Stage 2 sources

The [NAB CPU study](../experiments/CLOUDWATCH.md) uses pinned public CloudWatch series and anomaly windows for detection. The [Strands lab](STAGE_2.md) uses its own measured SQLSTATE events, 16 original guides and development queries. Neither study changes the frozen policy data. The public metrics have no verified textual diagnoses and must not serve as language-model training targets.

## Frozen MVP dataset

Original synthetic stack-v1 only. The [detector manifest](../configs/detection-v1.json) and [development rules](../benchmarks/PROTOCOL.md) describe the first experiment. The [policy manifest](../configs/policy-suite-v1.json) adds 28 development and 70 separate final cases with disjoint seeds. The [protocol](../benchmarks/POLICY_PROTOCOL.md) describes the synthetic transformations, timing boundaries and metrics. The [published final comparison](../experiments/POLICY_STUDY.md) is now closed to tuning. No external datasets, pretrained weights or employer inputs were used.

## Data provenance and admissibility

LogHub is suitable for detector benchmarking; create separate seeded local fault-injection scenarios for end-to-end RCA. Persist event_id, timestamp, service_id, trace_id, metric/log type, redacted payload and provenance. Fault labels exist only in benchmark metadata.

Reference sources (verify their current terms before downloading and before publication):

- https://github.com/logpai/loghub
- https://opentelemetry.io/docs/

Version a manifest with dataset source, license or usage restrictions, retrieval date, checksum, preprocessing version, feature schema and exact split. Keep data acquisition repeatable and document deletion/retention rules. Do not upload protected data or commit large/downloaded artifacts.

## Splits, target definition and leakage controls

Split by complete replay run; reserve independent fault instances and scenarios for final testing. Avoid adjacent-window leakage and prevent fault injection labels from reaching runtime agents. Use LogHub splits appropriate to its log-session labels.

Before any training or prompt tuning, define labels and units, sample grouping, exclusions, target semantics, validation/calibration/test use, and freeze a machine-readable split manifest. Use training-fitted transforms only where applicable. Check duplicates, malformed records and missing values. Record actual counts, do not invent dataset statistics.

## Model and system experiment matrix

| Candidate / baseline | Implementation and comparison |
| --- | --- |
| Threshold / robust z-score | Classical anomaly baseline trained/tuned only on normal development windows. |
| Isolation Forest | Unsupervised window-feature detector; compare against threshold baseline. |
| XGBoost | Optional supervised detector with incident labels; split by replay run. |
| Topology-aware RCA ranker | Interpretable scoring of initial anomaly, propagation, dependency and corroboration weights. |
| Agent policies | Single agent and bounded multi-step orchestration using the same diagnostic tools. |

### Training and evaluation procedure

1. Run data validation and exploratory analysis; inspect representative samples and target distributions.
2. Establish the simplest reproducible baseline with fixed split/config and a documented metric implementation.
3. Add candidate models or algorithms one at a time. Keep input feature/window/candidate budgets comparable where possible.
4. Tune only on training/validation; calibration has a separate designated role. Do not use final test outputs to choose hyperparameters.
5. Record library/environment versions, seeds, code revision, model identifiers, hyperparameters, hardware and artifact hash.
6. Run held-out evaluation after design freeze, record sample counts, confidence intervals or grouped/seed variation where appropriate, and representative failure examples.
7. Keep negative results and relevant ablations; do not claim improvements unless reproduced under stated conditions.

## Required evaluation metrics

| Metric | Protocol |
| --- | --- |
| Event precision/recall/F1 | Match detected and true incident windows via a fixed matching policy before testing. |
| RCA Top-1 / Top-3 | Correct root service in ranked list against injected fault label. |
| Evidence correctness | Manual/source-ID checks for whether cited telemetry supports each hypothesis. |
| Tool and policy reliability | Completed tool calls, policy violations, approval bypass attempts, retries. |
| Latency and efficiency | P50/P95 elapsed investigation time, tool count, token usage; distinguish cold starts. |

## Result artifact schema

```yaml
experiment_id: null
project: IncidentPilot
git_commit: null
dataset_manifest_id: null
split_id: null
config_id: null
model_or_policy_id: null
seed: null
environment: null
hardware: null
sample_count: null
metrics: {}
artifact_hashes: []
failure_examples: []
limitations: []
```

Null fields are placeholders, not measured results. Store actual manifests and reports separately from restricted or bulky artifacts. Use `templates/EXPERIMENT_REPORT.md` for narrative results.
