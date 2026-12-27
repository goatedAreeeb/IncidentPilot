"""Disjoint synthetic case blocks. Only the evaluator can see incident labels."""

import json
from dataclasses import dataclass, replace
from enum import StrEnum

from incidentpilot.config import GENERATOR, ROOT
from incidentpilot.detection.baseline import Episode, read_config
from incidentpilot.ingest.schema import Code, Event, Kind, ingest_events
from incidentpilot.storage import digest
from incidentpilot.testbed import FAULTS, Scenario, run_scenario

SUITE_ID = "49a741233b52aeb5a37686ebb4d5292360c487a61a8549abb9cdd7428b6f0c8f"


class Condition(StrEnum):
    CONTROL = "control"
    SINGLE = "single"
    PAIR = "pair"
    MASKED = "masked-log"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class Case:
    block: int
    seed: int
    scenario: Scenario
    condition: Condition
    secondary: Scenario | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.condition, Condition)
            or not isinstance(self.scenario, Scenario)
            or type(self.seed) is not int
            or not 0 <= self.seed < 2**32
            or (self.condition == Condition.CONTROL) != (self.scenario not in FAULTS)
            or (self.condition == Condition.PAIR) != (self.secondary is not None)
            or (
                self.secondary is not None
                and (
                    not isinstance(self.secondary, Scenario)
                    or self.secondary not in FAULTS
                    or self.secondary == self.scenario
                )
            )
        ):
            raise ValueError("invalid policy case")


@dataclass(frozen=True)
class Sample:
    events: tuple[Event, ...]
    roots: tuple[str, ...]
    interval: Episode | None


def cases(split: str) -> list[Case]:
    if split not in ("development", "final"):
        raise ValueError("unknown policy split")
    config = json.loads((ROOT / "configs/policy-suite-v1.json").read_text(encoding="utf8"))
    if digest(config) != SUITE_ID or config["generator"] != GENERATOR:
        raise ValueError("unrecognized policy suite")
    previous = read_config()
    used = set(previous["training_normal"])
    for key in ("validation", "holdout"):
        for seeds in previous[key].values():
            used.update(seeds)
    result = []
    for name in ("development", "final"):
        for block in config[name + "_blocks"]:
            for offset, (family, condition, *extra) in enumerate(config["strata"]):
                seed = block + offset
                if seed in used:
                    raise ValueError("reused replay seed")
                used.add(seed)
                if name == split:
                    result.append(
                        Case(
                            block,
                            seed,
                            Scenario(family),
                            Condition(condition),
                            *(Scenario(s) for s in extra),
                        )
                    )
    return result


def _overlay(events: tuple[Event, ...], case: Case, interval: Episode) -> tuple[Event, ...]:
    # Both generator calls share healthy traffic, fault interval and affected requests.
    if case.secondary is None:
        raise ValueError("missing second fault")
    second = run_scenario(case.secondary, case.seed)
    label = second.label
    if not label or interval != Episode(label.start, label.end):
        raise ValueError("unaligned injections")
    deltas = {}
    combined = []
    for original, other in zip(events, second.events, strict=True):
        if (original.timestamp, original.service_id, original.kind) != (
            other.timestamp,
            other.service_id,
            other.kind,
        ):
            raise ValueError("unaligned telemetry")
        if original.service_id == label.service:
            if original.kind == Kind.METRIC:
                deltas[original.trace_id] = float(other.value) - float(original.value)
            original = replace(original, value=other.value)
        elif original.service_id in ("api", "frontend") and original.kind == Kind.LOG:
            if original.value != other.value:
                raise ValueError("different affected requests")
        combined.append(original)
    return tuple(
        replace(e, value=float(e.value) + deltas[e.trace_id])
        if e.service_id in ("api", "frontend") and e.kind == Kind.METRIC
        else e
        for e in combined
    )


def generate(case: Case) -> Sample:
    base = run_scenario(case.scenario, case.seed)
    events = base.events
    interval = None
    roots = ()
    if base.label:
        interval = Episode(base.label.start, base.label.end)
        roots = (base.label.service,)
        if case.secondary is not None:
            events = _overlay(events, case, interval)
            roots += (FAULTS[case.secondary][0],)
        if case.condition == Condition.MASKED:
            events = tuple(
                replace(e, value=Code.OK.value)
                if e.service_id in roots and e.kind == Kind.LOG
                else e
                for e in events
            )

    # Identifiers carry no readable scenario, severity, label or condition.
    run_id = digest([SUITE_ID, case.seed, case.scenario, case.condition, case.secondary])[:32]
    traces = {
        e.trace_id: digest([run_id, e.timestamp.isoformat()])[:32]
        for e in events
        if e.service_id == "api" and e.kind == Kind.TRACE
    }
    records = (
        replace(
            e,
            run_id=run_id,
            trace_id=traces[e.trace_id],
            id=digest([traces[e.trace_id], e.service_id, e.kind])[:32],
        ).record()
        for e in events
    )
    batch = ingest_events(records, run_id=run_id)
    if batch.rejected:
        raise ValueError("invalid benchmark observations")
    return Sample(batch.accepted, roots, interval)
