"""Lab-only cross-service retrieval over one bounded capture, after agent verification."""

import json
import os
import sys
from contextlib import closing

import psycopg

from stage2.providers import Local
from stage2.store import Index, fuse, scores
from stage2.triage import DIGEST, GUIDES, QUERIES, parse, route


class TraceIndex(Index):
    digest = DIGEST
    guides = GUIDES


def retrieve(index: TraceIndex, code: str) -> dict:
    query = QUERIES[code]
    dense, lexical = index.ranks(query, " OR ".join(w for w in query.split() if len(w) > 3))
    ranks = scores(dense, lexical)
    top = fuse(dense, lexical)
    return dict(
        candidates=top,
        scores={key: round(ranks[key], 8) for key in top},
        citation=code if code in top else None,
    )


def run() -> None:
    traffic, reports = parse(sys.stdin.buffer.read(131073))
    requests = [route(row) for row in [*reports, traffic["timeout"]]]
    if len({trace for trace, _ in requests}) != 7:
        raise ValueError("duplicate trace")
    with (
        closing(Local()) as models,
        psycopg.connect(
            host="db",
            dbname="pilot_lab",
            user="investigator",
            password=os.environ["PILOT_PASSWORD"],
            autocommit=True,
            connect_timeout=3,
            options="-c statement_timeout=4000",
        ) as db,
    ):
        index = TraceIndex(db, models.encoder, models.dimension, models.embed)
        index.populate()
        results = {trace: retrieve(index, code) for trace, code in requests if code}
        print(json.dumps(dict(corpus=DIGEST, encoder=models.encoder, results=results)))
        if any(result["citation"] is None for result in results.values()):
            raise RuntimeError("supported trace procedure absent from top three")


if __name__ == "__main__":
    run()
