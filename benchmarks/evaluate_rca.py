"""Matched development-only RCA comparison. Does same-trace corroboration help?"""

import math
import platform
from time import perf_counter

from incidentpilot.agent.graph import investigate
from incidentpilot.agent.tools import State
from incidentpilot.detection.baseline import CONFIG_ID, read_config, threshold, windows
from incidentpilot.rca.graph_ranker import rank_causes
from incidentpilot.retrieval.hybrid import CORPUS_ID
from incidentpilot.storage import canonical, digest, publish
from incidentpilot.testbed import Scenario, run_scenario


def compare() -> dict:
    split = read_config()["validation"]
    records = []
    latency = []
    for scenario, seeds in split.items():
        for seed in seeds:
            run = run_scenario(Scenario(scenario), seed)
            start = perf_counter()
            report = investigate(run.events)
            latency.append((perf_counter() - start) * 1000)
            if report.status == "partial":
                raise RuntimeError("partial report in ablation")
            alerts = threshold(windows(run.events))
            if len(report.alerts) > 1:
                raise ValueError("single episode protocol")
            with_graph = [h.service for h in report.hypotheses]
            without_graph = [h.service for h in rank_causes(alerts, topology=False)]
            known = set(run.events)
            if not all(e in known for e in report.evidence):
                raise ValueError("citation outside run")
            records.append(
                {
                    "run_id": run.run_id,
                    "seed": seed,
                    "scenario": scenario,
                    "truth": run.label.service if run.label else None,
                    "with_graph": with_graph,
                    "without_graph": without_graph,
                    "calls": len(report.audit),
                    "ok": sum(a.state == State.OK for a in report.audit),
                    "cited": len(report.evidence),
                }
            )
    labelled = [r for r in records if r["truth"]]
    controls = [r for r in records if not r["truth"]]
    latency.sort()
    summary = {
        "experiment_id": "triage-v1-validation",
        "split_id": digest(split),
        "config_id": CONFIG_ID,
        "corpus_id": CORPUS_ID,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "predictions_sha256": digest(records),
        "labelled": len(labelled),
        "controls": len(controls),
        "calls": sum(r["calls"] for r in records),
        "ok": sum(r["ok"] for r in records),
        "cited": sum(r["cited"] for r in records),
        "p50_ms": latency[math.ceil(len(latency) * 0.5) - 1],
        "p95_ms": latency[math.ceil(len(latency) * 0.95) - 1],
    }
    for variant in ("with_graph", "without_graph"):
        summary[variant] = {
            "top1_hits": sum(r["truth"] in r[variant][:1] for r in labelled),
            "top3_hits": sum(r["truth"] in r[variant][:3] for r in labelled),
            "false_diagnoses": sum(bool(r[variant]) for r in controls),
        }
    publish("triage-v1-validation.json", canonical(dict(summary, runs=records)))
    return summary


if __name__ == "__main__":
    print(canonical(compare()))
