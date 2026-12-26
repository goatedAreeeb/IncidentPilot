"""Inspect an episode, verify citations, then request a diagnostic passage."""

from dataclasses import dataclass

from incidentpilot.agent.tools import MAX_STEPS, Audit, Request, Session, State, Tool
from incidentpilot.detection.baseline import Episode, episodes, threshold, windows
from incidentpilot.ingest.schema import Code, Event
from incidentpilot.rca.graph_ranker import Hypothesis, rank_causes
from incidentpilot.retrieval.hybrid import Passage
from incidentpilot.storage import digest


@dataclass(frozen=True)
class Report:
    run_id: str
    investigation_id: str
    status: str
    reason: str
    alerts: tuple[Episode, ...]
    hypotheses: tuple[Hypothesis, ...]
    evidence: tuple[Event, ...]
    runbooks: tuple[Passage, ...]
    audit: tuple[Audit, ...]


def investigate(events: tuple[Event, ...], *, max_steps: int = MAX_STEPS) -> Report:
    rows = windows(events)
    run_id = events[0].run_id
    session = Session(run_id, events, max_steps)
    alerts = threshold(rows)
    intervals = tuple(episodes(alerts))
    verified = []
    evidence = {}
    investigation_id = digest([run_id, "triage-v1", max_steps])[:32]

    def finish(status: str, reason: str, books: tuple[Passage, ...] = ()) -> Report:
        return Report(
            run_id,
            investigation_id,
            status,
            reason,
            intervals,
            tuple(verified),
            tuple(evidence.values()),
            books,
            tuple(session.audit),
        )

    if not intervals:
        return finish("abstained", "no_sustained_alert")
    first = intervals[0]
    candidates = rank_causes([a for a in alerts if first.start <= a.tick < first.end])
    if not candidates or candidates[0].code in (Code.OK, Code.DEPENDENCY):
        return finish("abstained", "insufficient_local_evidence")
    for hypothesis in candidates:
        ids = hypothesis.evidence_ids + hypothesis.conflicting_ids
        result = session.call(Request(Tool.EVIDENCE, hypothesis.service, ids))
        if result.state != State.OK:
            return finish("partial", result.state.value)
        if tuple(e.id for e in result.events) != ids or any(
            e.run_id != run_id for e in result.events
        ):
            return finish("partial", "unverified_evidence")
        verified.append(hypothesis)
        evidence.update({e.id: e for e in result.events})
    lead = verified[0]
    result = session.call(Request(Tool.RUNBOOK, lead.service, code=lead.code))
    if result.state != State.OK:
        return finish("partial", result.state.value)
    if len(intervals) > 1:
        return finish("partial", "first_episode_only", result.passages[:1])
    return finish("complete", "review_required", result.passages[:1])
