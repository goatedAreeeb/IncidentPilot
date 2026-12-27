"""Benchmark-only, read-only lead comparators and independent support checks."""

from dataclasses import dataclass
from enum import StrEnum

from incidentpilot.agent.graph import Report, investigate
from incidentpilot.agent.tools import MAX_STEPS, Audit, Request, Session, State, Tool
from incidentpilot.approval.policy import propose
from incidentpilot.detection.baseline import episodes, threshold, windows
from incidentpilot.ingest.schema import Code, Event, Kind
from incidentpilot.rca.graph_ranker import Hypothesis, rank_causes
from incidentpilot.retrieval.hybrid import Passage


class Policy(StrEnum):
    FULL = "full"
    FLAT_ALL = "flat_all"
    LEAD = "lead"
    FLAT = "flat"
    FIRST = "first"
    NO_BOOK = "no_book"


@dataclass(frozen=True)
class Findings:
    status: str
    reason: str
    hypotheses: tuple[Hypothesis, ...]
    evidence: tuple[Event, ...]
    books: tuple[Passage, ...]
    audit: tuple[Audit, ...]


def diagnose(events: tuple[Event, ...], policy: Policy) -> Findings | Report:
    if not isinstance(policy, Policy):
        raise ValueError("unknown policy")
    if policy == Policy.FULL:
        return investigate(events)

    rows = windows(events)
    session = Session(events[0].run_id, events)
    alerts = threshold(rows)
    intervals = episodes(alerts)
    if not intervals:
        return Findings("abstained", "no_sustained_alert", (), (), (), ())
    first = intervals[0]
    ranked = rank_causes(
        [a for a in alerts if first.start <= a.tick < first.end],
        topology=policy not in (Policy.FLAT, Policy.FLAT_ALL),
    )
    if policy == Policy.FIRST:
        ranked = sorted(
            (h for h in ranked if h.code not in (Code.OK, Code.DEPENDENCY)),
            key=lambda h: (h.first_tick, h.service),
        )
    if not ranked or ranked[0].code in (Code.OK, Code.DEPENDENCY):
        return Findings("abstained", "insufficient_local_evidence", (), (), (), ())
    lead = ranked[0]
    verified: list[Hypothesis] = []
    evidence: dict[str, Event] = {}

    def finish(status: str, reason: str, books: tuple[Passage, ...] = ()) -> Findings:
        return Findings(
            status, reason, tuple(verified), tuple(evidence.values()), books, tuple(session.audit)
        )

    for candidate in ranked if policy == Policy.FLAT_ALL else ranked[:1]:
        ids = candidate.evidence_ids + candidate.conflicting_ids
        read = session.call(Request(Tool.EVIDENCE, candidate.service, ids))
        if read.state != State.OK:
            return finish("partial", read.state.value)
        if tuple(e.id for e in read.events) != ids or any(
            e.run_id != events[0].run_id for e in read.events
        ):
            return finish("partial", "unverified_evidence")
        verified.append(candidate)
        evidence.update({e.id: e for e in read.events})
    books = ()
    status = "complete"
    reason = "retrieval_omitted" if policy == Policy.NO_BOOK else "diagnostic_retrieved"
    if policy != Policy.NO_BOOK:
        result = session.call(Request(Tool.RUNBOOK, lead.service, code=lead.code))
        if result.state != State.OK:
            status, reason = "partial", result.state.value
        else:
            books = result.passages[:1]
    if status == "complete" and len(intervals) > 1:
        status, reason = "partial", "first_episode_only"
    return finish(status, reason, books)


def verify_support(h: Hypothesis, index: dict[str, Event]) -> None:
    support = [index[i] for i in h.evidence_ids]
    local = [e for e in support if e.service_id == h.service]
    callers = [e for e in support if e.service_id != h.service]
    if (
        len({e.trace_id for e in support}) != 1
        or len(local) != len(Kind)
        or {e.kind for e in local} != set(Kind)
        or not any(e.kind == Kind.LOG and e.value == h.code for e in local)
        or len(callers) != int(h.caller is not None)
        or any(
            e.service_id != h.caller or e.kind != Kind.LOG or e.value != Code.DEPENDENCY
            for e in callers
        )
        or (h.caller and not any(e.kind == Kind.TRACE and e.value == h.caller for e in local))
        or any(
            e.service_id != h.service or e.kind != Kind.LOG or e.value != Code.OK
            for e in (index[i] for i in h.conflicting_ids)
        )
    ):
        raise ValueError("unsupported claim")


def verify(result: Findings | Report, events: tuple[Event, ...]) -> dict:
    known = {e.id: e for e in events}
    cited = {i for h in result.hypotheses for i in h.evidence_ids + h.conflicting_ids}
    if (
        any(known.get(e.id) != e for e in result.evidence)
        or cited != {e.id for e in result.evidence}
        or len(cited) != len(result.evidence)
        or len(result.audit) > MAX_STEPS
    ):
        raise ValueError("invalid citations or budget")
    for h in result.hypotheses:
        verify_support(h, known)
    if isinstance(result, Report):
        if result.run_id != events[0].run_id or (
            result.status != "complete" and propose(result) is not None
        ):
            raise ValueError("invalid report scope or action eligibility")
        books = result.runbooks
    else:
        books = result.books
    reads = [(a.tool, a.service) for a in result.audit]
    return {
        "status": result.status,
        "reason": result.reason,
        "ranking": [h.service for h in result.hypotheses],
        "book": books[0].id if books else None,
        "citations": len(cited),
        "attempts": len(reads),
        "ok": sum(a.state == State.OK for a in result.audit),
        "timeouts": sum(a.state == State.TIMEOUT for a in result.audit),
        "repeated": len(reads) - len(set(reads)),
    }
