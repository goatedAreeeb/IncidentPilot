"""Correlate only measured paths and verified diagnostics. Never accept free-text queries."""

import hashlib
import json
from pathlib import Path

from stage2.evidence import Guide, Observation
from stage2.paths import validate_path
from stage2.waits import Check, WaitSamples

DIGEST = "a1c74cbc28bc4da6d9502769eff5cec60e551ef642a36620f77d5e543f82287e"
QUERIES = {
    "UP504": "caller read timeout without an upstream reply from catalog",
    "LCKTO": "inventory lock acquisition timeout propagated to checkout",
    "BLKDL": "catalog statement cancelled during a blocked relation lock with blocker samples",
    "SLPDL": "catalog statement cancelled during sleep delay without blockers",
}


def load_guides(text: str) -> dict[str, Guide]:
    if hashlib.sha256(text.strip().encode()).hexdigest() != DIGEST:
        raise ValueError("unexpected trace corpus")
    return {row["code"]: Guide(**row) for row in json.loads(text)}


GUIDES = load_guides(Path(__file__).with_name("trace_guides.json").read_text(encoding="utf8"))


def route(row: dict) -> tuple[str, str | None]:
    """Return a trace and allowed procedure, or abstain. A 504 never goes to a SQL tool."""
    if "evidence" not in row:
        if set(row) != {"spans", "reason"} or row["reason"] != "catalog_read_timeout":
            raise ValueError("missing observation")
        trace = validate_path(row["spans"], None)
        call = row["spans"][1]
        if call["end_ns"] - call["start_ns"] < 60_000_000:
            raise ValueError("timeout budget not exhausted")
        return trace, "UP504"
    event = Observation(**row["evidence"])
    if "spans" not in row:
        if row["status"] != "partial" or row["reason"] != "missing_wait_samples":
            raise ValueError("missing trace")
        return event.trace, None
    validate_path(row["spans"], event)
    if row["status"] != "review":
        return event.trace, None
    if event.code == "55P03" and row["guide"]["id"] == "pg-55P03":
        return event.trace, "LCKTO"
    if event.code != "57014":
        raise ValueError("unrecognized review")
    evidence = row["wait_evidence"]
    samples = WaitSamples(evidence["blocked"], evidence["sleeping"], evidence["other"])
    choice = Check(row["model_choice"])
    if (
        evidence["id"] != "waits-" + event.trace
        or evidence["source"] != "pg_stat_activity+pg_blocking_pids"
        or samples.supported_check() != choice
        or row["guide"]["id"] != "pg-" + choice.guide_code
    ):
        raise ValueError("unsupported diagnostic")
    return event.trace, "BLKDL" if choice is Check.LOCK else "SLPDL"


def unique(pairs: list[tuple[str, object]]) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate field")
    return row


def parse(raw: bytes) -> tuple[dict, list[dict]]:
    lines = raw.splitlines()
    if len(raw) > 131072 or len(lines) != 7:
        raise ValueError("expected one bounded lab capture")
    traffic, *reports = [json.loads(line, object_pairs_hook=unique) for line in lines]
    return traffic, reports
