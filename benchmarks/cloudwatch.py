"""Opt-in public CPU benchmark. No AWS account, credentials or live telemetry required."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.request import urlopen

from incidentpilot.config import ROOT
from incidentpilot.evaluation import environment
from incidentpilot.storage import canonical, digest, publish

MANIFEST = json.loads((ROOT / "configs/nab-cpu-v1.json").read_text(encoding="utf8"))
REVISION = "ea702d75cc2258d9d7dd35ca8e5e2539d71f3140"
CACHE = ROOT / "data/local" / ("nab-" + REVISION[:8])
Stamp = tuple[datetime, datetime]


def read(path: str, fetch: bool) -> str:
    if (
        path not in MANIFEST["git_blobs"]
        or ".." in path
        or "\\" in path
        or ":" in path
        or path.startswith("/")
    ):
        raise ValueError("unexpected input path")
    target = CACHE / path
    if target.resolve() != target or not target.is_relative_to(CACHE):
        raise ValueError("unsafe cache path")
    missing = not target.exists()
    if missing and fetch:
        with urlopen(
            f"https://raw.githubusercontent.com/numenta/NAB/{REVISION}/{path}", timeout=25
        ) as response:
            raw = response.read(300001)
    else:
        with target.open("rb") as stream:
            raw = stream.read(300001)
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest()
    if len(raw) > 300000 or blob != MANIFEST["git_blobs"][path]:
        raise ValueError("dataset mismatch")
    if missing:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
    return raw.decode("utf8")


def parse(data: str) -> tuple[list[datetime], list[float]]:
    rows = csv.reader(io.StringIO(data))
    if next(rows, None) != ["timestamp", "value"]:
        raise ValueError("invalid CPU schema")
    stamps, values = [], []
    for timestamp, value in rows:
        t = datetime.fromisoformat(timestamp)
        x = float(value)
        if (stamps and t <= stamps[-1]) or not 0 <= x <= 100:
            raise ValueError("invalid CPU point")
        stamps.append(t)
        values.append(x)
    if len(stamps) < 100:
        raise ValueError("short series")
    return stamps, values


def features(xs: list[float]) -> list[tuple[float, float, float]]:
    return [
        (x, abs(x - xs[max(i - 1, 0)]), abs(x - median(xs[max(i - 12, 0) : i] or [x])))
        for i, x in enumerate(xs)
    ]


def robust(train: list, test: list) -> list[bool]:
    centers = [median(col) for col in zip(*train, strict=True)]
    scales = [
        max(0.1, 1.4826 * median(abs(x - center) for x in col))
        for center, col in zip(centers, zip(*train, strict=True), strict=True)
    ]
    return [
        any(abs(x - c) > 6 * s for x, c, s in zip(row, centers, scales, strict=True))
        for row in test
    ]


def episodes(stamps: list[datetime], flags: list[bool]) -> list[Stamp]:
    result = []
    previous = active = False
    for t, flag in zip(stamps, flags, strict=True):
        if flag and previous:
            if active:
                result[-1] = (result[-1][0], t)
            else:
                result.append((t, t))
        active = previous and flag
        previous = flag
    return result


def match(predicted: list[Stamp], windows: list[Stamp]) -> dict[str, int]:
    left = sorted(windows)
    for start, end in predicted:
        for i, (a, b) in enumerate(left):
            if a <= end and start <= b:
                left.pop(i)
                break
    hits = len(windows) - len(left)
    return {"tp": hits, "fp": len(predicted) - hits, "fn": len(left)}


def study(fetch: bool = False) -> dict:
    from sklearn.ensemble import IsolationForest

    env = environment()
    if MANIFEST["revision"] != REVISION:
        raise ValueError("wrong data revision")
    read("LICENSE.txt", fetch)
    labels = json.loads(read("labels/combined_windows.json", fetch))
    totals = {"mad": Counter(), "isolation_forest": Counter()}
    series = []
    start = perf_counter()
    for name in sorted(p for p in MANIFEST["git_blobs"] if p.endswith(".csv")):
        stamps, values = parse(read(name, fetch))
        cut = len(stamps) // 5
        windows = [
            (datetime.fromisoformat(a), datetime.fromisoformat(b))
            for a, b in labels[name.removeprefix("data/")]
        ]
        valid = [w for w in windows if w[0] >= stamps[cut]]
        index = cut
        for a, b in windows:
            if a < stamps[cut] <= b:
                while index < len(stamps) and stamps[index] <= b:
                    index += 1
        rows = features(values)
        train, test = rows[:cut], rows[index:]
        forest = IsolationForest(
            n_estimators=64, contamination=0.02, random_state=73, n_jobs=1
        ).fit(train)
        results = {}
        for detector, flags in [
            ("mad", robust(train, test)),
            ("isolation_forest", forest.predict(test) == -1),
        ]:
            alarms = episodes(stamps[index:], flags)
            scores = match(alarms, valid)
            totals[detector].update(scores)
            results[detector] = dict(
                scores, episode_digest=digest([(a.isoformat(), b.isoformat()) for a, b in alarms])
            )
        series.append(
            dict(
                file=Path(name).stem,
                observations=len(values),
                calibration=cut,
                scored=len(test),
                labels=len(valid),
                excluded=len(windows) - len(valid),
                detectors=results,
            )
        )
    metrics = {}
    for key, counts in totals.items():
        tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))
        metrics[key] = dict(
            counts,
            precision=tp / max(1, tp + fp),
            recall=tp / max(1, tp + fn),
            f1=2 * tp / max(1, 2 * tp + fp + fn),
        )
    summary = dict(
        experiment="nab-cpu-v1",
        revision=REVISION,
        manifest=digest(MANIFEST),
        seed=73,
        source=digest(Path(__file__).read_text(encoding="utf8")),
        environment=env,
        series=len(series),
        predictions=digest(series),
        metrics=metrics,
        seconds=round(perf_counter() - start, 3),
    )
    for key in ("observations", "calibration", "scored", "labels", "excluded"):
        summary[key] = sum(row[key] for row in series)
    publish("nab-cpu-v1.json", canonical(dict(summary, details=series)))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="allow downloading pinned public NAB inputs"
    )
    try:
        print(canonical(study(parser.parse_args().fetch)))
    except (ImportError, OSError, ValueError) as exc:
        parser.error(str(exc))
