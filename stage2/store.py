"""Scoped persistence and exact hybrid retrieval for the small curated collection."""

import json
from collections import Counter
from collections.abc import Callable
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from stage2.evidence import GUIDE_SHA, GUIDES, Guide, Observation, vector
from stage2.waits import Check, WaitSamples


def body(g: Guide) -> str:
    return f"{g.code} {g.title}. {g.fact} {g.check}"


def scores(dense: list[str], lexical: list[str]) -> Counter[str]:
    ranks = Counter()
    for ranking in (dense, lexical):
        for i, code in enumerate(ranking, 1):
            ranks[code] += 1 / (60 + i)
    return ranks


def fuse(dense: list[str], lexical: list[str]) -> list[str]:
    ranks = scores(dense, lexical)
    return sorted(ranks, key=lambda k: (-ranks[k], k))[:3]


class Index:
    digest = GUIDE_SHA
    guides = GUIDES

    def __init__(
        self,
        db: psycopg.Connection,
        encoder: str,
        dimension: int,
        embed: Callable[[str], list[float]],
    ):
        self.db = db
        self.encoder = encoder
        self.dimension = dimension
        self.embed = embed
        self.scope = (self.digest, encoder)

    def populate(self) -> int:
        saved = dict(
            self.db.execute(
                "SELECT code,body FROM pilot.guides WHERE corpus=%s AND encoder=%s", self.scope
            )
        )
        if any(k not in self.guides or text != body(self.guides[k]) for k, text in saved.items()):
            raise ValueError("index content mismatch")
        vectors = []
        for code, g in self.guides.items():
            if code not in saved:
                text = body(g)
                vectors.append((*self.scope, code, text, vector(self.embed(text), self.dimension)))
        if vectors:
            with self.db.transaction(), self.db.cursor() as cur:
                cur.executemany(
                    "INSERT INTO pilot.guides(corpus,encoder,code,body,embedding) VALUES (%s,%s,%s,%s,%s::vector) ON CONFLICT DO NOTHING",
                    vectors,
                )
        return len(vectors)

    def search(self, code: str) -> list[str]:
        if code not in self.guides:
            raise ValueError("unknown error code")
        dense, lexical = self.ranks(f"PostgreSQL {code} {self.guides[code].title}", code)
        return fuse(dense, lexical)

    def diagnostic_search(self, check: Check) -> dict[str, float]:
        query = check.query
        words = " OR ".join(w for w in query.split() if len(w) > 3)
        dense, lexical = self.ranks(query, words)
        ranks = scores(dense, lexical)
        return {key: round(ranks[key], 8) for key in fuse(dense, lexical)}

    def cancel_waits(self, event: Observation) -> WaitSamples | None:
        if event.code != "57014":
            raise ValueError("not a cancellation")
        row = self.db.execute(
            "SELECT blocked, sleeping, other FROM pilot.cancel_waits(%s,%s)",
            (UUID(event.trace), event.elapsed_ms),
        ).fetchone()
        return WaitSamples(*row) if row else None

    def ranks(self, query: str, keywords: str) -> tuple[list[str], list[str]]:
        point = vector(self.embed(query), self.dimension)
        # All distances are exact. No approximate index is justified at this corpus size.
        dense = self.db.execute(
            """
            SELECT code,body FROM pilot.guides WHERE corpus=%s AND encoder=%s
            ORDER BY embedding <=> %s::vector, code LIMIT 5
        """,
            (*self.scope, point),
        ).fetchall()
        words = self.db.execute(
            """
            SELECT code,body FROM pilot.guides,websearch_to_tsquery('simple',%s) q
            WHERE corpus=%s AND encoder=%s AND to_tsvector('simple',body) @@ q
            ORDER BY ts_rank_cd(to_tsvector('simple',body),q) DESC,code LIMIT 5
        """,
            (keywords, *self.scope),
        ).fetchall()
        if not dense or any(
            k not in self.guides or text != body(self.guides[k]) for k, text in dense + words
        ):
            raise ValueError("untrusted index or missing embeddings")
        return [k for k, _ in dense], [k for k, _ in words]

    def save(self, report: dict) -> None:
        self.db.execute(
            "INSERT INTO pilot.reports(trace,report) VALUES (%s,%s)",
            (
                UUID(report["evidence"]["trace"]),
                Jsonb(report, dumps=lambda obj: json.dumps(obj, allow_nan=False)),
            ),
        )
