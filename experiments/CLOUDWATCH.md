# CPU anomaly detection on real AWS measurements

**NAB CPU v1, 2026-12-28.** Can a simple statistical detector or the existing Isolation Forest recipe avoid excessive alerts outside the simulator? Neither met that operational goal. This is a new benchmark of detection only. It does not measure incident cause, model-generated diagnosis or remediation.

We used [NAB's public CloudWatch series](https://github.com/numenta/NAB/tree/ea702d75cc2258d9d7dd35ca8e5e2539d71f3140/data/realAWSCloudwatch) from eight EC2 and two RDS machines, pinned by [manifest](../configs/nab-cpu-v1.json). The [protocol](../benchmarks/NAB_PROTOCOL.md) defines chronological scoring before evaluation. See [measurements](nab-cpu-v1.json) for per-machine counts, file IDs, feature code digest, timing and package versions. No raw readings or fitted weights are tracked.

| Method | Events found / 15 | Unmatched alarms | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Median absolute deviation | 12 | 593 | 1.98% | 80.00% | 0.0387 |
| Isolation Forest | 14 | 720 | 1.91% | 93.33% | 0.0374 |

40,320 observations included 8,060 calibration points, 32,233 scoring points and 27 ignored boundary points. One of 16 label windows began before scoring. The threshold here is a CPU baseline fitted from unlabelled history. The simulator's application latency and error thresholds would have incompatible units. Multiple alarms inside one label are penalised. Unmatched episodes can reflect missing labels, fragmentation or changes in normal operation. Labels do not establish whether each alert deserved a page.

- RDS e47b3b accounted for 314 unmatched forest alarms and 230 threshold alarms. Its median rose from 13.666 to 17.0825. The scoring median exceeded the calibration maximum of 16.
- EC2 fe7f93 contributed 237 unmatched threshold alarms. The forest missed one of its two eligible anomalies.
- EC2 c6585a had no annotated windows. The forest emitted 23 alarms and the threshold emitted 11.

Keep this evaluation fixed. Assess seasonal residuals, alert grouping and alarms per host-day on fresh streams before adopting an alerting policy. Treat the ten series as different workloads. Fifteen events are insufficient to claim superiority.

## Reproduction

Use CPython 3.12.8 with the [evaluation lock](../requirements-eval.lock) installed. The first invocation fetches public files and their MIT notice. Subsequent runs can omit `--fetch`. The software verifies upstream Git blob identifiers for every file. Inputs stay in ignored `data/local/nab-ea702d75`. Removing that dedicated directory removes the cached dataset. The original run used the same verified files transferred through GitHub. No AWS call was made.

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m benchmarks.cloudwatch --fetch
```

The Windows 11 run took 0.642 s with cached data, CPython 3.12.8, scikit-learn 1.5.0, seed 73 and 16 logical CPUs on Intel64 Family 6 Model 183. The timer includes fitting, detection and scoring after package checks and label loading. Output is `artifacts/nab-cpu-v1.json`. Compare the predictions digest, independent of host and timing, with the tracked result.
