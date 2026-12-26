"""Causal tumbling windows shared by threshold and Isolation Forest."""

import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from statistics import fmean

from incidentpilot.config import DEPENDENCIES, EPOCH, MAX_EVENTS, REQUESTS, ROOT, WINDOW, WINDOWS
from incidentpilot.ingest.schema import Code, Event, Kind
from incidentpilot.storage import digest

CONFIG_ID = "9fa189ad2c3d526f2140abf8413af517ca1b549136c5992b856293a4c871e683"


def read_config() -> dict:
    config = json.loads((ROOT / "configs/detection-v1.json").read_text(encoding="utf8"))
    if digest(config) != CONFIG_ID:
        raise ValueError("unrecognized detector configuration")
    return config


@dataclass(frozen=True)
class Window:
    service: str
    tick: int
    mean_ms: float
    peak_ms: float
    error_rate: float
    events: tuple[Event, ...]

    def features(self) -> tuple[float, float, float]:
        return self.mean_ms, self.peak_ms, self.error_rate


@dataclass(frozen=True)
class Episode:
    start: int
    end: int


def windows(events: Sequence[Event]) -> list[Window]:
    """Reject incomplete or misaligned measurements instead of imputing them."""
    if (
        len(events) != MAX_EVENTS
        or len({e.run_id for e in events}) != 1
        or len({e.id for e in events}) != MAX_EVENTS
    ):
        raise ValueError("invalid run")
    grouped: dict[tuple[str, int], list[Event]] = defaultdict(list)
    times = {}
    for event in events:
        tick = (event.timestamp - EPOCH) // WINDOW
        if not 0 <= tick < WINDOWS or event.service_id not in DEPENDENCIES:
            raise ValueError("outside stack")
        if times.setdefault(event.trace_id, event.timestamp) != event.timestamp:
            raise ValueError("inconsistent trace")
        grouped[event.service_id, tick].append(event)
    if len(times) != WINDOWS * REQUESTS:
        raise ValueError("invalid request count")
    output = []
    for service in DEPENDENCIES:
        for tick in range(WINDOWS):
            rows = grouped[service, tick]
            keys = {(e.kind, e.trace_id) for e in rows}
            traces = {e.trace_id for e in rows}
            if (
                len(traces) != REQUESTS
                or len(keys) != len(Kind) * REQUESTS
                or len(rows) != len(keys)
            ):
                raise ValueError("incomplete window")
            latency = [float(e.value) for e in rows if e.kind == Kind.METRIC]
            errors = sum(e.kind == Kind.LOG and e.value != Code.OK for e in rows)
            output.append(
                Window(service, tick, fmean(latency), max(latency), errors / REQUESTS, tuple(rows))
            )
    return output


def persistent(rows: Sequence[Window], flags: Iterable[bool], count: int) -> list[Window]:
    active = {(row.service, row.tick) for row, flag in zip(rows, flags, strict=True) if flag}
    return [row for row in rows if all((row.service, row.tick - i) in active for i in range(count))]


@cache
def _rule() -> tuple[dict[str, float], float, int]:
    cfg = read_config()
    return cfg["mean_ms"], cfg["error_rate"], cfg["persistence"]


def threshold(rows: Sequence[Window]) -> list[Window]:
    limits, error_rate, count = _rule()
    flags = (r.mean_ms >= limits[r.service] or r.error_rate >= error_rate for r in rows)
    return persistent(rows, flags, count)


def episodes(alerts: Iterable[Window]) -> list[Episode]:
    result: list[Episode] = []
    for tick in sorted({a.tick for a in alerts}):
        if result and tick == result[-1].end:
            result[-1] = Episode(result[-1].start, tick + 1)
        else:
            result.append(Episode(tick, tick + 1))
    return result


class Forest:
    """Fit only from the frozen training generator, never from a caller's evaluation data."""

    def __init__(self) -> None:
        from sklearn.ensemble import IsolationForest

        from incidentpilot.testbed import Scenario, run_scenario

        cfg = read_config()
        self.training = {}
        features = defaultdict(list)
        for seed in cfg["training_normal"]:
            run = run_scenario(Scenario.NORMAL, seed)
            self.training[run.run_id] = digest([e.record() for e in run.events])
            for row in windows(run.events):
                features[row.service].append(row.features())
        self.models = {
            key: IsolationForest(**cfg["forest"]).fit(values) for key, values in features.items()
        }
        self.persistence = cfg["persistence"]

    def predict(self, rows: Sequence[Window]) -> list[Window]:
        abnormal = set()
        for service, model in self.models.items():
            subset = [row for row in rows if row.service == service]
            flags = model.predict([row.features() for row in subset])
            abnormal.update(
                (r.service, r.tick) for r, flag in zip(subset, flags, strict=True) if flag == -1
            )
        return persistent(rows, ((r.service, r.tick) in abnormal for r in rows), self.persistence)
