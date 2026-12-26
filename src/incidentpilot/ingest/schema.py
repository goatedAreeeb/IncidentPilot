"""Normalize a bounded batch at the trust boundary. Never echo rejected input."""

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from incidentpilot.config import DEPENDENCIES, MAX_EVENTS, SCHEMA

ID = re.compile("[0-9a-f]{32}")
FIELDS = {
    "schema",
    "id",
    "run_id",
    "trace_id",
    "timestamp",
    "service_id",
    "kind",
    "source",
    "payload",
}


class Kind(StrEnum):
    METRIC = "metric"
    TRACE = "trace"
    LOG = "log"


class Code(StrEnum):
    OK = "ok"
    POOL_WAIT = "pool_wait"
    CACHE_MISS = "cache_miss"
    TIMEOUT = "timeout"
    DEPENDENCY = "dependency_error"


@dataclass(frozen=True, slots=True)
class Event:
    id: str
    run_id: str
    trace_id: str
    timestamp: datetime
    service_id: str
    kind: Kind
    source: str
    value: float | str

    def record(self) -> dict[str, object]:
        key = {Kind.METRIC: "latency_ms", Kind.TRACE: "parent", Kind.LOG: "code"}[self.kind]
        return {
            "schema": SCHEMA,
            "id": self.id,
            "run_id": self.run_id,
            "trace_id": self.trace_id,
            "timestamp": self.timestamp.isoformat(),
            "service_id": self.service_id,
            "kind": self.kind.value,
            "source": self.source,
            "payload": {key: self.value},
        }


@dataclass(frozen=True, slots=True)
class Batch:
    accepted: tuple[Event, ...]
    rejected: tuple[tuple[int, str], ...]


def _normalize(record: object) -> Event:
    if not isinstance(record, Mapping) or record.keys() != FIELDS or record["schema"] != SCHEMA:
        raise ValueError("schema")
    for key in FIELDS - {"payload"}:
        if not isinstance(record[key], str) or not 1 <= len(record[key]) <= 64:
            raise ValueError("field")
    if any(not ID.fullmatch(record[key]) for key in ("id", "run_id", "trace_id")):
        raise ValueError("id")
    service = record["service_id"]
    if service not in DEPENDENCIES or record["source"] != f"testbed/{service}":
        raise ValueError("provenance")
    stamp = datetime.fromisoformat(record["timestamp"])
    if stamp.tzinfo is None:
        raise ValueError("time")
    stamp = stamp.astimezone(UTC)
    kind = Kind(record["kind"])
    payload = record["payload"]
    if not isinstance(payload, dict) or not 1 <= len(payload) <= 8:
        raise ValueError("payload")
    # Drop all free text, credentials and unrecognized attributes before storage.
    if any(
        not isinstance(k, str)
        or len(k) > 64
        or type(v) not in (int, float, str)
        or (isinstance(v, str) and len(v) > 512)
        for k, v in payload.items()
    ):
        raise ValueError("size")
    if kind == Kind.METRIC:
        value = payload["latency_ms"]
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 60000:
            raise ValueError("measurement")
        value = float(value)
    elif kind == Kind.LOG:
        value = Code(payload["code"]).value
    else:
        value = payload["parent"]
        parents = {p for p, children in DEPENDENCIES.items() if service in children} or {"root"}
        if value not in parents:
            raise ValueError("edge")
    return Event(
        record["id"],
        record["run_id"],
        record["trace_id"],
        stamp,
        service,
        kind,
        record["source"],
        value,
    )


def ingest_events(records: Iterable[object], *, run_id: str) -> Batch:
    if not isinstance(run_id, str) or not ID.fullmatch(run_id):
        raise ValueError("invalid run ID")
    accepted: list[Event] = []
    rejected: list[tuple[int, str]] = []
    seen: set[str] = set()
    for i, record in enumerate(records):
        if i >= MAX_EVENTS:
            raise ValueError("batch limit exceeded")
        try:
            event = _normalize(record)
        except (KeyError, ValueError, TypeError, OverflowError):
            rejected.append((i, "invalid_record"))
            continue
        if event.run_id != run_id:
            rejected.append((i, "wrong_run"))
        elif event.id in seen:
            rejected.append((i, "duplicate"))
        else:
            seen.add(event.id)
            accepted.append(event)
    return Batch(tuple(accepted), tuple(rejected))
