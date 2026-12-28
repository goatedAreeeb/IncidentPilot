"""Closed lab telemetry contract shared by the services and offline replay."""

import re
from uuid import UUID

from stage2.evidence import Observation

NAMES = ("checkout", "catalog.http", "catalog", "inventory.read")
TRAIN = 32
TEST = 12


def validate_path(spans: list[dict], event: Observation | None) -> str:
    """Same-host nested clocks only. A read timeout has no authenticated child reply."""
    names = NAMES if event is not None else NAMES[:2]
    if type(spans) is not list or len(spans) != len(names):
        raise ValueError("incomplete span tree")
    trace = event.trace if event else None
    seen = set()
    parent = None
    low, high = 1, 2**63 - 1
    for span, name in zip(spans, names, strict=True):
        if type(span) is not dict or set(span) != {
            "name",
            "trace",
            "id",
            "parent",
            "start_ns",
            "end_ns",
        }:
            raise ValueError("unexpected span fields")
        if trace is None:
            trace = span["trace"]
        start, end, key = span["start_ns"], span["end_ns"], span["id"]
        if (
            type(trace) is not str
            or not re.fullmatch("[0-9a-f]{32}", trace)
            or UUID(trace).version != 4
            or span["trace"] != trace
            or span["name"] != name
            or type(key) is not str
            or not re.fullmatch("[0-9a-f]{16}", key)
            or not int(key, 16)
            or key in seen
            or span["parent"] != parent
            or type(start) is not int
            or type(end) is not int
            or not low <= start < end <= high
            or end - start > 10_000_000_000
        ):
            raise ValueError("invalid span tree")
        seen.add(key)
        parent, low, high = key, start, end
    if event and abs((high - low) / 1e6 - event.elapsed_ms) > 1:
        raise ValueError("query interval disagrees with observation")
    return trace
