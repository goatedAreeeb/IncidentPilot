"""Replay an open circuit on a copy of one window only after an explicit decision."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from incidentpilot.agent.graph import Report, investigate
from incidentpilot.config import ARTIFACTS, DEPENDENCIES
from incidentpilot.detection.baseline import windows
from incidentpilot.ingest.schema import Code, Event, Kind
from incidentpilot.storage import canonical, digest

ACTION = "simulate-open-circuit-v1"


class Decision(StrEnum):
    APPROVE = "approve"
    DECLINE = "decline"


class Conflict(ValueError):
    """A prior decision is immutable for this proposed action."""


@dataclass(frozen=True)
class Proposal:
    action_id: str
    action: str
    service: str
    run_id: str
    tick: int


def propose(report: Report, *, scope: str = "") -> Proposal | None:
    if report.status != "complete" or not report.hypotheses:
        return None
    h = report.hypotheses[0]
    if h.service not in DEPENDENCIES["api"]:
        return None
    key = digest([ACTION, report.run_id, h.service, h.first_tick, h.evidence_ids])[:32]
    if scope:
        key = digest(["console-v1", scope, key])[:32]
    return Proposal(key, ACTION, h.service, report.run_id, h.first_tick)


def _simulate(action: Proposal, events: tuple[Event, ...]) -> dict:
    row = next(r for r in windows(events) if r.service == action.service and r.tick == action.tick)
    # A fully open circuit rejects every attempt, including those that would succeed.
    # No fallback or recovery is inferred from the new routing decisions.
    attempts = [e for e in row.events if e.kind == Kind.LOG]
    return {
        "rejected_trace_ids": [e.trace_id for e in attempts],
        "failed_calls_avoided": sum(e.value != Code.OK for e in attempts),
        "successful_calls_lost": sum(e.value == Code.OK for e in attempts),
    }


def _ledger() -> Path:
    ARTIFACTS.mkdir(exist_ok=True)
    ledger = ARTIFACTS / "decisions.sqlite3"
    if ARTIFACTS.is_symlink() or ARTIFACTS.is_junction() or ledger.is_symlink():
        raise ValueError("unsafe ledger path")
    return ledger


def check_ledger() -> None:
    """Check database availability without storing a decision."""
    with closing(sqlite3.connect(_ledger(), timeout=0.1)) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, receipt TEXT NOT NULL)"
        )
        db.execute("SELECT id, receipt FROM decisions LIMIT 0")
        db.rollback()


def decide(
    events: tuple[Event, ...], action_id: str, decision: Decision, *, scope: str = ""
) -> dict:
    """The action key deduplicates even concurrent retries in one local SQLite ledger."""
    if not isinstance(decision, Decision):
        raise ValueError("explicit decision required")
    action = propose(investigate(events), scope=scope)
    if action is None or action_id != action.action_id:
        raise ValueError("unknown action for this run")
    with closing(sqlite3.connect(_ledger(), timeout=2)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, receipt TEXT NOT NULL)"
        )
        prior = db.execute("SELECT receipt FROM decisions WHERE id=?", (action_id,)).fetchone()
        if prior:
            receipt = json.loads(prior[0])
            if receipt["decision"] != decision.value:
                raise Conflict
            return receipt
        receipt = {
            **asdict(action),
            "decision": decision.value,
            "actor": "local-operator",
            "decided_at": datetime.now(UTC).isoformat(),
            "simulation": _simulate(action, events) if decision == Decision.APPROVE else None,
        }
        db.execute("INSERT INTO decisions VALUES (?,?)", (action_id, canonical(receipt)))
        return receipt
