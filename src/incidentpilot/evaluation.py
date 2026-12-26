"""Explicit development benchmark. The final research split is not addressable here."""

import math
import os
import platform
import sys
from collections import Counter
from dataclasses import asdict
from importlib.metadata import version
from time import perf_counter

from incidentpilot.config import GENERATOR, ROOT, SCHEMA
from incidentpilot.detection.baseline import (
    CONFIG_ID,
    Episode,
    Forest,
    episodes,
    read_config,
    threshold,
    windows,
)
from incidentpilot.storage import canonical, digest, publish
from incidentpilot.testbed import Scenario, run_scenario


def match(predictions: list[Episode], truth: Episode | None) -> dict[str, int]:
    hit = int(
        truth is not None and any(p.start < truth.end and truth.start < p.end for p in predictions)
    )
    return {"tp": hit, "fp": len(predictions) - hit, "fn": int(truth is not None) - hit}


def summarize(counts: Counter, ms: list[float]) -> dict:
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    times = sorted(ms)
    return dict(
        counts,
        precision=tp / max(1, tp + fp),
        recall=tp / max(1, tp + fn),
        f1=2 * tp / max(1, 2 * tp + fp + fn),
        p50_ms=times[math.ceil(len(ms) * 0.5) - 1],
        p95_ms=times[math.ceil(len(ms) * 0.95) - 1],
    )


def environment() -> dict:
    packages = {}
    for line in (ROOT / "requirements-eval.lock").read_text().splitlines():
        if line and not line.startswith("#"):
            name, expected = line.split("==")
            packages[name] = version(name)
            if packages[name] != expected:
                raise ValueError("dependency version mismatch")
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "packages": packages,
    }


def evaluate(split: str) -> dict:
    if split not in ("validation", "holdout"):
        raise ValueError("invalid development split")
    config = read_config()
    env = environment()
    forest = Forest()
    threshold([])  # Load the frozen rule before timing.
    detectors = {"threshold": threshold, "isolation_forest": forest.predict}
    counts = {name: Counter() for name in detectors}
    latency = {name: [] for name in detectors}
    results = []
    for family, seeds in config[split].items():
        for seed in seeds:
            run = run_scenario(Scenario(family), seed)
            features = windows(run.events)
            predictions = {}
            for name, detect in detectors.items():
                start = perf_counter()
                predictions[name] = episodes(detect(features))
                latency[name].append((perf_counter() - start) * 1000)
            label = run.label
            truth = Episode(label.start, label.end) if label else None
            variants = {}
            for name, prediction in predictions.items():
                score = match(prediction, truth)
                counts[name].update(score)
                variants[name] = {"events": [asdict(e) for e in prediction], **score}
            results.append(
                {
                    "run_id": run.run_id,
                    "seed": seed,
                    "scenario": family,
                    "telemetry_sha256": digest([e.record() for e in run.events]),
                    "label": asdict(label) if label else None,
                    "variants": variants,
                }
            )
    metrics = {k: summarize(counts[k], latency[k]) for k in detectors}
    model_id = digest([CONFIG_ID, forest.training, env["packages"]])
    source_id = digest(
        {
            p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf8")
            for p in (ROOT / "src/incidentpilot").rglob("*.py")
        }
    )
    summary = {
        "experiment_id": "detection-v1-" + split,
        "config_id": CONFIG_ID,
        "model_recipe_sha256": model_id,
        "source_sha256": source_id,
        "dataset": GENERATOR,
        "schema": SCHEMA,
        "split": split,
        "split_id": digest(config[split]),
        "training_runs": len(forest.training),
        "sample_count": len(results),
        "predictions_sha256": digest(results),
        "environment": env,
        "metrics": metrics,
    }
    path = publish(
        f"detection-v1-{split}.json",
        canonical(dict(summary, training=forest.training, runs=results)),
    )
    return dict(summary, artifact=path.name)
