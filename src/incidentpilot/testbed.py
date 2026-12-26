"""A synchronous, cancellable, discrete-time service simulation."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from random import Random
from threading import Event as StopSignal

from incidentpilot.config import EPOCH, GENERATOR, REQUESTS, WINDOW, WINDOWS
from incidentpilot.ingest.schema import Code, Event, Kind, ingest_events
from incidentpilot.storage import digest


class Scenario(StrEnum):
    NORMAL = "normal"
    NOISY = "noisy-normal"
    DATABASE = "db-pool"
    CACHE = "cache-down"
    UPSTREAM = "upstream-timeout"


@dataclass(frozen=True)
class Response:
    ms: int
    code: Code = Code.OK


def _pool_exhausted(healthy: Response, rng: Random) -> Response:
    return Response(healthy.ms + rng.randint(180, 320), Code.POOL_WAIT)


def _cache_unavailable(healthy: Response, rng: Random) -> Response:
    return Response(healthy.ms + rng.randint(60, 145), Code.CACHE_MISS)


def _upstream_timeout(healthy: Response, rng: Random) -> Response:
    return Response(500 + rng.randrange(30), Code.TIMEOUT)


FAULTS: dict[Scenario, tuple[str, Callable[[Response, Random], Response]]] = {
    Scenario.DATABASE: ("database", _pool_exhausted),
    Scenario.CACHE: ("cache", _cache_unavailable),
    Scenario.UPSTREAM: ("upstream", _upstream_timeout),
}


@dataclass(frozen=True)
class Label:
    incident_id: str
    family: str
    service: str
    start: int
    end: int  # exclusive


@dataclass(frozen=True)
class Replay:
    run_id: str
    events: tuple[Event, ...]
    label: Label | None  # evaluation metadata only


class Cancelled(Exception):
    """No partial replay may be published."""


def stop_scenario(signal: StopSignal) -> None:
    signal.set()


def _traffic(
    rng: Random, jitter: Random, fault: Scenario | None, spike: bool
) -> dict[str, Response]:
    # Independent clocks keep healthy latency draws paired across experiments.
    leaves = {
        "database": Response(rng.randint(10, 26)),
        "cache": Response(rng.randint(1, 7)),
        "upstream": Response(rng.randint(21, 44)),
    }
    if spike:
        leaves["upstream"] = Response(220)
    if fault:
        service, inject = FAULTS[fault]
        leaves[service] = inject(leaves[service], jitter)
    status = Code.DEPENDENCY if any(r.code != Code.OK for r in leaves.values()) else Code.OK
    api = Response(sum(r.ms for r in leaves.values()) + rng.randint(3, 9), status)
    return {**leaves, "api": api, "frontend": Response(api.ms + rng.randint(2, 7), status)}


def run_scenario(scenario: Scenario, seed: int, *, stop: StopSignal | None = None) -> Replay:
    if not isinstance(scenario, Scenario) or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("invalid scenario or seed")
    run_id = digest([GENERATOR, scenario.value, seed])[:32]
    rng = Random(seed)
    jitter = Random(seed + 2**32)
    start = jitter.randint(6, 14)
    end = start + jitter.randint(4, 9)
    severity = jitter.choice((2, 3, 5))
    label = None
    if scenario in FAULTS:
        label = Label(
            digest([run_id, start, end])[:32], scenario.value, FAULTS[scenario][0], start, end
        )
    records = []
    for tick in range(WINDOWS):
        if stop and stop.is_set():
            raise Cancelled
        for request in range(REQUESTS):
            trace = digest([run_id, tick, request])[:32]
            stamp = EPOCH + tick * WINDOW + timedelta(seconds=request)
            active = label and start <= tick < end and request < severity
            spike = scenario == Scenario.NOISY and tick % 7 == 2 and request == 0
            responses = _traffic(rng, jitter, scenario if active else None, spike)
            for service, response in responses.items():
                parent = {"frontend": "root", "api": "frontend"}.get(service, "api")
                for kind, value in (
                    (Kind.METRIC, response.ms),
                    (Kind.LOG, response.code.value),
                    (Kind.TRACE, parent),
                ):
                    event_id = digest([trace, service, kind])[:32]
                    records.append(
                        Event(
                            event_id,
                            run_id,
                            trace,
                            stamp,
                            service,
                            kind,
                            f"testbed/{service}",
                            value,
                        ).record()
                    )
    batch = ingest_events(records, run_id=run_id)
    if stop and stop.is_set():
        raise Cancelled
    if batch.rejected:
        raise RuntimeError("testbed generated invalid telemetry")
    return Replay(run_id, batch.accepted, label)
