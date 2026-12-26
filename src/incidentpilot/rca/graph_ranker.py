"""Rank only observed symptoms. A service score is not a calibrated probability."""

from collections.abc import Sequence
from dataclasses import dataclass

from incidentpilot.config import DEPENDENCIES
from incidentpilot.detection.baseline import Window
from incidentpilot.ingest.schema import Code, Kind


@dataclass(frozen=True)
class Hypothesis:
    service: str
    score: float
    first_tick: int
    code: str
    caller: str | None
    evidence_ids: tuple[str, ...]
    conflicting_ids: tuple[str, ...]
    rationale: str


def rank_causes(alerts: Sequence[Window], *, topology: bool = True) -> list[Hypothesis]:
    if not alerts:
        return []
    earliest = min(row.tick for row in alerts)
    callers = {
        (r.service, e.trace_id): e
        for r in alerts
        for e in r.events
        if e.kind == Kind.LOG and e.value == Code.DEPENDENCY
    }
    ranked = []
    for service in sorted({r.service for r in alerts}):
        first = min((r for r in alerts if r.service == service), key=lambda r: r.tick)
        logs = [e for e in first.events if e.kind == Kind.LOG]
        if not logs:
            continue
        error = next((e for e in logs if e.value != Code.OK), logs[0])
        linked = [e for e in first.events if e.trace_id == error.trace_id]
        span = next((e for e in linked if e.kind == Kind.TRACE), None)
        if span is None or not any(e.kind == Kind.METRIC for e in linked):
            continue
        caller = callers.get((str(span.value), span.trace_id)) if topology else None
        if caller and service in DEPENDENCIES[caller.service_id]:
            linked.append(caller)
        else:
            caller = None
        local = error.value not in (Code.OK, Code.DEPENDENCY)
        # Earlier symptoms, a direct error and a corroborating caller on the same trace.
        score = (
            0.2 / (1 + first.tick - earliest)
            + 0.4 * local
            + 0.25 * (caller is not None)
            + 0.15 * first.error_rate
        )
        reason = f"{first.error_rate:.0%} failed requests in the first alert window. "
        if local:
            reason += "The service logged a local error."
        elif error.value == Code.DEPENDENCY:
            reason += "The log points to a dependency."
        else:
            reason += "Latency alone cannot isolate the cause."
        if caller:
            reason += f" {caller.service_id} also failed on this trace."
        contrary = tuple(e.id for e in logs if e.value == Code.OK and e.id != error.id)[:1]
        ranked.append(
            Hypothesis(
                service,
                round(score, 4),
                first.tick,
                str(error.value),
                caller.service_id if caller else None,
                tuple(e.id for e in linked),
                contrary,
                reason,
            )
        )
    return sorted(ranked, key=lambda h: (-h.score, h.first_tick, h.service))
