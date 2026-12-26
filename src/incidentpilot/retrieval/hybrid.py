"""BM25 and sparse TF-IDF cosine retrieval with reciprocal rank fusion."""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass

from incidentpilot.config import ROOT
from incidentpilot.storage import digest

CORPUS_ID = "f5f5f9ada7fd79ef24bbbcb71a5c105f89bad5212a85d3ee860fea87f9ac92ee"


class UntrustedCorpus(ValueError):
    """The local corpus no longer matches the reviewed data."""


@dataclass(frozen=True)
class Passage:
    id: str
    version: int
    title: str
    passage: str
    sha256: str
    bm25: float
    cosine: float
    fused: float


def _tokens(text: str) -> Counter:
    return Counter(re.findall("[a-z0-9]+", text.lower()))


def read_corpus() -> list[dict]:
    path = ROOT / "runbooks/triage-v1.json"
    if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():
        raise UntrustedCorpus
    with path.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise UntrustedCorpus
    try:
        docs = json.loads(raw)
        if digest(docs) != CORPUS_ID:
            raise UntrustedCorpus
    except (ValueError, RecursionError) as error:
        raise UntrustedCorpus from error
    return docs


def retrieve(query: str) -> list[Passage]:
    if not isinstance(query, str) or not 1 <= len(query) <= 96:
        raise ValueError("invalid query")
    docs = read_corpus()
    vectors = [_tokens(d["title"] + " " + d["passage"]) for d in docs]
    n = len(docs)
    avg = sum(v.total() for v in vectors) / n
    df = Counter(t for v in vectors for t in v)
    weights = {t: math.log((n + 1) / (count + 1)) + 1 for t, count in df.items()}
    terms = _tokens(query)

    def unit(v: Counter) -> dict[str, float]:
        vec = {t: count * weights[t] for t, count in v.items() if t in weights}
        length = math.sqrt(sum(x * x for x in vec.values()))
        return {t: x / length for t, x in vec.items()}

    bm25, cosine = [], []
    q = unit(terms)
    for vec in vectors:
        norm = 1.2 * (0.25 + 0.75 * vec.total() / avg)
        bm25.append(
            sum(
                math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) * vec[t] * 2.2 / (vec[t] + norm)
                for t in terms
                if t in vec
            )
        )
        cosine.append(sum(q.get(t, 0) * x for t, x in unit(vec).items()))
    fusion = [0.0] * n
    for scores in (bm25, cosine):
        for rank, i in enumerate(sorted(range(n), key=lambda i: -scores[i]), 1):
            if scores[i] > 0:
                fusion[i] += 1 / (60 + rank)
    return [
        Passage(**docs[i], sha256=digest(docs[i]), bm25=bm25[i], cosine=cosine[i], fused=fusion[i])
        for i in sorted(range(n), key=lambda i: -fusion[i])
        if fusion[i] > 0
    ][:2]
