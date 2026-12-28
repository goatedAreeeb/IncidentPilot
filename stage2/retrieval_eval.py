"""Development queries only. Measure free text retrieval without SQLSTATE or gold titles."""

import hashlib
import json
import os
from contextlib import closing

import psycopg

from stage2.evidence import GUIDE_SHA, GUIDES
from stage2.providers import Local
from stage2.store import Index, fuse

QUESTIONS = {
    "55P03": "read stalled behind another session holding a lock",
    "57014": "slow statement exceeded its allowed duration",
    "40P01": "transactions waiting on each other indefinitely",
    "53300": "all client connection slots occupied by idle sessions",
    "40001": "parallel writes made our transaction snapshot stale",
    "23505": "same account identifier inserted twice",
    "23503": "child record references nonexistent parent",
    "25006": "insert failed on replica endpoint",
    "53100": "no remaining space for temporary database files",
    "53200": "insufficient RAM during a large sort",
    "08006": "server unexpectedly closed client socket",
    "57P03": "database still starting up after failover",
    "42P01": "table name cannot be resolved after migration",
    "42703": "field missing after application update",
    "42501": "user lacks permissions to access table",
    "23502": "empty value supplied for a mandatory field",
}


def run():
    if set(QUESTIONS) != set(GUIDES):
        raise ValueError("incomplete development queries")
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
        index = Index(db, models.encoder, models.dimension, models.embed)
        if index.populate() != 0:
            raise RuntimeError("expected the incident's existing index")
        rows = []
        for target, question in QUESTIONS.items():
            words = " OR ".join(w for w in question.split() if len(w) > 3)
            dense, lexical = index.ranks(question, words)
            rows.append(
                dict(
                    target=target, dense=dense[:3], lexical=lexical[:3], hybrid=fuse(dense, lexical)
                )
            )
        metrics = {}
        for name in ("dense", "lexical", "hybrid"):
            ranks = [r[name].index(r["target"]) + 1 if r["target"] in r[name] else 0 for r in rows]
            metrics[name] = dict(
                top1=ranks.count(1),
                top3=sum(bool(x) for x in ranks),
                mrr3=round(sum(1 / r for r in ranks if r) / len(ranks), 4),
            )
        print(
            json.dumps(
                dict(
                    corpus=GUIDE_SHA,
                    encoder=models.encoder,
                    postgres=db.info.server_version,
                    pgvector=db.execute(
                        "SELECT extversion FROM pg_extension WHERE extname='vector'"
                    ).fetchone()[0],
                    questions=hashlib.sha256(
                        json.dumps(QUESTIONS, sort_keys=True).encode()
                    ).hexdigest(),
                    count=len(rows),
                    metrics=metrics,
                    rankings=rows,
                ),
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    run()
