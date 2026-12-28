"""An incident envelope accepts no free text, SQL, credentials or provider selectors."""

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

GUIDE_SHA = "363225063353a819ff407c078dac6c1def92c6774a78d23abd9d9b00077d90e9"


@dataclass(frozen=True)
class Guide:
    code: str
    title: str
    fact: str
    check: str


def corpus(raw: str) -> dict[str, Guide]:
    if hashlib.sha256(raw.strip().encode()).hexdigest() != GUIDE_SHA:
        raise ValueError("unreviewed runbook corpus")
    guides = [Guide(**row) for row in json.loads(raw)]
    return {g.code: g for g in guides}


GUIDES = corpus(Path(__file__).with_name("guides.json").read_text(encoding="utf8"))


@dataclass(frozen=True)
class Observation:
    trace: str
    code: str
    elapsed_ms: int
    http_status: int

    def __post_init__(self):
        if (
            type(self.trace) is not str
            or not re.fullmatch("[0-9a-f]{32}", self.trace)
            or UUID(self.trace).version != 4
            or type(self.code) is not str
            or self.code not in {*GUIDES, "00000"}
            or type(self.elapsed_ms) is not int
            or not 0 <= self.elapsed_ms <= 60000
            or type(self.http_status) is not int
            or self.http_status != (200 if self.code == "00000" else 503)
        ):
            raise ValueError("invalid observation")


def vector(values: list[float], dimensions: int) -> str:
    if (
        not isinstance(values, list)
        or len(values) != dimensions
        or dimensions not in (384, 256)
        or any(
            type(v) not in (int, float) or not -1e6 <= v <= 1e6 or not math.isfinite(v)
            for v in values
        )
        or not any(values)
    ):
        raise ValueError("invalid embedding")
    return json.dumps(values, allow_nan=False)


class DraftRejected(ValueError):
    """Only a fixed category may leave the validation boundary."""


_PUNCTUATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2013": "-",
        "\u2014": "-",
    }
)


def advisory(text: str, code: str) -> str:
    """Keep generated text completely separate from verified facts and action inputs."""
    guide = GUIDES[code]
    clean = " ".join(text.translate(_PUNCTUATION).split())
    clean = re.sub(r"\x60" + re.escape(code) + r"\x60", code, clean)
    if len(clean) < 12:
        raise DraftRejected("too_short")
    if len(clean) > 480:
        raise DraftRejected("too_long")
    if not clean.isascii() or not clean.isprintable():
        raise DraftRejected("characters")
    if re.search(
        r"(?i)(password|ignore previous|https?:|execute|delete|truncate|restart|drop|terminate|kill|sudo|shell|token|secret|credential|\b(update|alter|grant|insert|revoke|rollback|commit|run)\b|[<>\x60{}$;])",
        clean,
    ):
        raise DraftRejected("unsafe_text")
    # The authoritative identifier is supplied by PostgreSQL, never by the writer.
    codes = set(re.findall(r"\b[0-9][0-9A-Z]{4}\b", clean.upper()))
    if codes - {code} or re.search(r"(?i)\bSQLSTATE\b", clean) and code not in codes:
        raise DraftRejected("conflicting_identifier")
    anchors = set(re.findall("[a-z]{4,}", (guide.title + " " + guide.fact).lower()))
    anchors -= {"with", "from", "that", "could", "time", "would", "database", "server", "during"}
    if code == "55P03":
        anchors = {"lock", "locks", "locking", "blocked", "blocker", "blocking"}
    if not anchors.intersection(re.findall("[a-z]+", clean.lower())):
        raise DraftRejected("missing_context")
    return clean
