"""Session-scoped read-only diagnostics. No dynamic dispatch or execution channel."""

from dataclasses import dataclass
from enum import StrEnum
from time import monotonic

from incidentpilot.config import DEPENDENCIES, MAX_EVENTS
from incidentpilot.ingest.schema import ID, Code, Event
from incidentpilot.retrieval.hybrid import Passage, UntrustedCorpus, retrieve

MAX_STEPS = 8
TIME_LIMIT = 2.0


class Tool(StrEnum):
    EVIDENCE = "evidence"
    RUNBOOK = "runbook"


class State(StrEnum):
    OK = "ok"
    INVALID = "invalid_arguments"
    EXHAUSTED = "step_limit"
    TIMEOUT = "timeout"
    UNAVAILABLE = "unavailable"
    UNTRUSTED = "untrusted_corpus"


@dataclass(frozen=True)
class Request:
    tool: Tool
    service: str
    ids: tuple[str, ...] = ()
    code: str = ""


@dataclass(frozen=True)
class Result:
    state: State
    events: tuple[Event, ...] = ()
    passages: tuple[Passage, ...] = ()


@dataclass(frozen=True)
class Audit:
    tool: str
    service: str
    state: State


class Session:
    def __init__(self, run_id: str, events: tuple[Event, ...], max_steps: int = MAX_STEPS):
        if (
            not isinstance(run_id, str)
            or not ID.fullmatch(run_id)
            or not 0 < len(events) <= MAX_EVENTS
            or any(e.run_id != run_id for e in events)
            or len({e.id for e in events}) != len(events)
        ):
            raise ValueError("invalid session")
        if type(max_steps) is not int or not 1 <= max_steps <= MAX_STEPS:
            raise ValueError("invalid step limit")
        self.deadline = monotonic() + TIME_LIMIT
        self.remaining = max_steps
        self.index = {e.id: e for e in events}
        self.audit: list[Audit] = []

    def call(self, request: Request) -> Result:
        if not self.remaining:
            return Result(State.EXHAUSTED)
        self.remaining -= 1
        valid = (
            isinstance(request, Request)
            and isinstance(request.tool, Tool)
            and isinstance(request.service, str)
            and request.service in DEPENDENCIES
        )
        if monotonic() >= self.deadline:
            result = Result(State.TIMEOUT)
        elif not valid:
            result = Result(State.INVALID)
        else:
            try:
                result = self._read(request)
            except TimeoutError:
                result = Result(State.TIMEOUT)
            except OSError:
                result = Result(State.UNAVAILABLE)
            except UntrustedCorpus:
                result = Result(State.UNTRUSTED)
            if monotonic() >= self.deadline:
                result = Result(State.TIMEOUT)
        self.audit.append(
            Audit(
                request.tool.value if valid else "rejected",
                request.service if valid else "unknown",
                result.state,
            )
        )
        return result

    def _read(self, request: Request) -> Result:
        ids = request.ids
        if not isinstance(ids, tuple) or not isinstance(request.code, str):
            return Result(State.INVALID)
        if request.tool == Tool.EVIDENCE:
            if (
                request.code
                or not 1 <= len(ids) <= 6
                or any(
                    not isinstance(i, str) or not ID.fullmatch(i) or i not in self.index
                    for i in ids
                )
            ):
                return Result(State.INVALID)
            events = tuple(self.index[i] for i in ids)
            if not any(e.service_id == request.service for e in events):
                return Result(State.INVALID)
            return Result(State.OK, events=events)
        if ids or request.code not in {c.value for c in Code}:
            return Result(State.INVALID)
        passages = retrieve(f"{request.service} {request.code}")
        return Result(State.OK if passages else State.UNAVAILABLE, passages=tuple(passages))
