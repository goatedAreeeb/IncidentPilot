"""Fixed local limits. No user-supplied host, database, tool or file paths."""

from dataclasses import dataclass

VERSION = "0.2.0"
MAX_BODY_BYTES = 2048
BODY_TIMEOUT = 3.0


@dataclass(frozen=True)
class Limits:
    sessions: int = 8
    runs: int = 8
    investigations: int = 16
    idle_seconds: int = 1800
    workers: int = 2
    pending: int = 8
    job_seconds: float = 10.0


DEFAULT_LIMITS = Limits()
