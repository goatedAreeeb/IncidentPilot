"""Trace-scoped PostgreSQL wait evidence and the two permitted diagnostic choices."""

import re
from dataclasses import dataclass
from enum import StrEnum

from stage2.evidence import DraftRejected, advisory

MAX_SAMPLES = 12
MIN_SUPPORT = 2


class Check(StrEnum):
    LOCK = "LOCK"
    DELAY = "DELAY"

    @property
    def guide_code(self) -> str:
        # These are diagnostic references. They never overwrite the observed SQLSTATE.
        return "55P03" if self is Check.LOCK else "57014"

    @property
    def query(self) -> str:
        if self is Check.LOCK:
            return "PostgreSQL read blocked acquiring a relation lock by another transaction"
        return "PostgreSQL cancelled statement during a delay, compare query duration with deadline"


@dataclass(frozen=True)
class WaitSamples:
    blocked: int
    sleeping: int
    other: int

    def __post_init__(self) -> None:
        values = (self.blocked, self.sleeping, self.other)
        if any(type(v) is not int or v < 0 for v in values) or sum(values) > MAX_SAMPLES:
            raise ValueError("invalid wait sample counters")

    def supported_check(self) -> Check | None:
        if self.blocked and self.sleeping:
            return None
        if self.blocked >= MIN_SUPPORT:
            return Check.LOCK
        if self.sleeping >= MIN_SUPPORT:
            return Check.DELAY
        return None

    def describe(self) -> str:
        facts = []
        if self.blocked:
            facts.append(f"{self.blocked} samples of a relation lock with a confirmed blocker")
        if self.sleeping:
            facts.append(f"{self.sleeping} samples of a sleep delay without a blocker")
        if self.other:
            facts.append(f"{self.other} unclassified samples")
        return ", ".join(facts) or "No samples"


def parse_check(text: str) -> Check | None:
    """Only a single allowlisted choice can select a tool."""
    try:
        return Check(text.strip().upper())
    except ValueError:
        return None


def diagnostic_prompt(samples: WaitSamples, *, explicit: bool = False) -> tuple[str, str]:
    """Use the same production prompt in the paired lab study. Labels stay out of inputs."""
    instruction = (
        "Select a PostgreSQL diagnostic. Reply with exactly one word: LOCK for blocking "
        "transactions, DELAY for a sleep delay, or UNKNOWN for insufficient evidence."
    )
    if explicit:
        instruction += (
            " Count only confirmed samples. Choose LOCK for at least two lock samples and "
            "zero sleep samples. Choose DELAY for at least two sleep samples and zero lock "
            "samples. Otherwise choose UNKNOWN, including when both kinds are present. "
            "Ignore unclassified samples."
        )
    return instruction, (
        f"A statement was cancelled. The database observed {samples.describe()}. "
        "Which diagnostic applies? Answer only LOCK, DELAY or UNKNOWN."
    )


def cancellation_draft(text: str, choice: Check) -> str:
    """A draft cannot change the code, switch hypotheses or claim a deadlock."""
    normalized = advisory(text, "57014")
    words = set(re.findall("[a-z]+", normalized.lower()))
    contention = {"lock", "locks", "blocked", "blocking", "blocker", "blockers", "locking"}
    delays = {"sleep", "sleeping", "delay", "pgsleep", "delayed"}
    required, excluded = (contention, delays) if choice is Check.LOCK else (delays, contention)
    if not words & required:
        raise DraftRejected("missing_wait")
    if words & (excluded | {"deadlock", "deadlocks"}):
        raise DraftRejected("conflicting_wait")
    return normalized
