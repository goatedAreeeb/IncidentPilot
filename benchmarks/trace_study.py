"""Score the same-host service lab from a bounded capture. No model or network requests."""

import argparse
import base64
import copy
import hashlib
import json
import math
import os
import platform
from dataclasses import asdict
from pathlib import Path

from benchmarks.cancellations import score
from stage2.evidence import GUIDES, Observation, advisory
from stage2.paths import TEST, TRAIN, validate_path
from stage2.providers import CHAT, EMBED, PINNED
from stage2.triage import DIGEST, parse, route, unique
from stage2.triage import GUIDES as PROCEDURES
from stage2.waits import WaitSamples

SEED = 73
TITLES = (
    "Healthy checkout",
    "Lock timeout",
    "Blocked statement",
    "Delayed statement",
    "Recovery",
    "Missing samples",
    "Caller timeout",
)
TARGETS = (None, "LCKTO", "BLKDL", "SLPDL", None, None, "UP504")


def features(path: list[dict]) -> list[float]:
    """Non-overlapping elapsed milliseconds. Client overhead includes HTTP transport."""
    times = [(s["end_ns"] - s["start_ns"]) / 1e6 for s in path]
    return [outer - inner for outer, inner in zip(times, times[1:] + [0], strict=True)]


def detectors(train: list[list[float]], test: list[list[float]], forest: bool) -> dict:
    """k=3, leave-one-out calibration and a fixed jitter floor. Never train on a fault."""

    def distance(point, pool):
        return sorted(math.dist(point, other) for other in pool)[2]

    cutoff = max(5.0, max(distance(p, train[:i] + train[i + 1 :]) for i, p in enumerate(train)))
    distances = [distance(p, train) for p in test]
    flags = {
        "250 ms threshold": [sum(p) > 250 for p in test],
        "3-nearest neighbors": [d > cutoff for d in distances],
    }
    result = {"knn_limit_ms": cutoff, "knn_distance_ms": distances}
    if forest:
        import sklearn
        from sklearn.ensemble import IsolationForest

        model = IsolationForest(n_estimators=128, random_state=SEED, contamination="auto", n_jobs=1)
        model.fit(train)
        flags["Isolation Forest"] = (model.predict(test) == -1).tolist()
        result["sklearn"] = sklearn.__version__
    # Ground truth comes from fault placement, never the status or the features.
    labels = [False] * TEST + [False, True, True, True, False]
    result["methods"] = {}
    for name, predictions in flags.items():
        tp = sum(p and y for p, y in zip(predictions, labels, strict=True))
        fp = sum(predictions) - tp
        result["methods"][name] = dict(
            tp=tp, fp=fp, fn=3 - tp, tn=TEST + 2 - fp, alarms=predictions
        )
    return result


def procedure(citation: dict, target: str) -> dict:
    candidates = citation["candidates"]
    scores = citation["scores"]
    if (
        not isinstance(candidates, list)
        or not 1 <= len(candidates) <= 3
        or len(set(candidates)) != len(candidates)
        or set(candidates) != set(scores)
        or not set(scores) <= set(PROCEDURES)
        or any(type(v) not in (float, int) or not 0 < v <= 2 / 61 + 1e-8 for v in scores.values())
        or candidates != sorted(scores, key=lambda k: -scores[k])
        or citation["citation"] != target
        or target not in candidates
    ):
        raise ValueError("invalid trace citation")
    return dict(**asdict(PROCEDURES[target]), rank=candidates.index(target) + 1, scores=scores)


def analyze(raw: bytes, reviews: bytes, forest: bool = False) -> dict:
    traffic, reports = parse(raw)
    diagnostics = score(reports)
    if len(reviews) > 16384:
        raise ValueError("oversize review")
    checks = json.loads(reviews, object_pairs_hook=unique)
    encoder = EMBED + "@" + PINNED[EMBED]
    model = CHAT + "@" + PINNED[CHAT]
    if (
        checks["corpus"] != DIGEST
        or checks["encoder"] != encoder
        or any(row["model"] != model or row["encoder"] != encoder for row in reports)
        or set(traffic) != {"train", "test", "timeout"}
        or len(traffic["train"]) != TRAIN
        or len(traffic["test"]) != TEST
    ):
        raise ValueError("unexpected lab configuration")
    seen = set()

    def claim(trace: str):
        if trace in seen:
            raise ValueError("overlapping traces")
        seen.add(trace)

    def controls(group: str):
        values = []
        for row in traffic[group]:
            event = Observation(**row["event"])
            if event.code != "00000":
                raise ValueError("contaminated controls")
            claim(validate_path(row["spans"], event))
            values.append(features(row["spans"]))
        return values

    train = controls("train")
    test = controls("test")
    cases = []
    results = checks["results"].copy()
    for row, target, title in zip([*reports, traffic["timeout"]], TARGETS, TITLES, strict=True):
        trace, allowed = route(row)
        claim(trace)
        if target != allowed:
            raise ValueError("route disagrees with fault placement")
        path = row.get("spans", [])
        if len(path) == 4:
            test.append(features(path))
        detail = dict(
            trace=trace,
            title=title,
            spans=path,
            status=row.get("status", "partial"),
            audit=row.get("audit", []),
        )
        if "evidence" in row:
            detail["event"] = row["evidence"]
            duration = row.get("investigation_ms")
            if type(duration) is not int or duration < 0:
                raise ValueError("invalid investigation latency")
            detail["investigation_ms"] = duration
        if target:
            detail["procedure"] = procedure(results.pop(trace), target)
        if row.get("status") == "review":
            code = "55P03" if target in ("LCKTO", "BLKDL") else "57014"
            guide = GUIDES[code]
            if row["guide"] != dict(
                id="pg-" + code, title=guide.title, version=1, check=guide.check
            ):
                raise ValueError("incorrect guide version")
            expected_routes = (
                {"required_read", "model"} if target == "LCKTO" else {"verified_model_choice"}
            )
            candidates = row["candidates"]
            if (
                row.get("retrieval_route") not in expected_routes
                or not isinstance(candidates, list)
                or not 1 <= len(candidates) <= 3
                or code not in candidates
                or len(set(candidates)) != len(candidates)
                or not set(candidates) <= set(GUIDES)
            ):
                raise ValueError("unsupported retrieval route or candidates")
            detail.update(
                guide=row["guide"],
                guide_rank=candidates.index(code) + 1,
                retrieval_route=row["retrieval_route"],
                draft=advisory(row["unverified_model_draft"], row["evidence"]["code"]),
            )
            if "model_choice" in row:
                waits = row["wait_evidence"]
                rule = WaitSamples(
                    waits["blocked"], waits["sleeping"], waits["other"]
                ).supported_check()
                if rule is None or row.get("wait_rule", rule.value) != rule.value:
                    raise ValueError("inconsistent wait rule")
                detail.update(
                    choice=row["model_choice"],
                    rule=rule.value,
                    waits={k: waits[k] for k in ("blocked", "sleeping", "other")},
                )
        cases.append(detail)
    if results:
        raise ValueError("unbound procedure")
    detection = detectors(train, test, forest)
    for i, case in enumerate(cases[:5], TEST):
        case["alarms"] = [name for name, m in detection["methods"].items() if m["alarms"][i]]
    return dict(
        cases=cases,
        diagnostics=diagnostics,
        detection=detection,
        manifest=dict(
            version=1,
            trace_corpus=DIGEST,
            model=model,
            encoder=encoder,
            seed=SEED,
            train=TRAIN,
            test=TEST + 5,
            platform=platform.system(),
            architecture=platform.machine(),
            cpus=os.cpu_count(),
            python=platform.python_version(),
            capture_sha256=hashlib.sha256(raw).hexdigest(),
            review_sha256=hashlib.sha256(reviews).hexdigest(),
        ),
    )


def example_view(result: dict) -> dict:
    """Replace identifiers in a reviewed, controlled lab result before sharing."""
    view = copy.deepcopy(result)
    view["manifest"]["identifiers"] = "Example aliases, measured durations"
    for i, case in enumerate(view["cases"], 1):
        alias = f"example-{i:02d}"
        case["trace"] = alias
        if "event" in case:
            case["event"]["trace"] = alias
        for j, span in enumerate(case["spans"], 1):
            span.update(trace=alias, id=f"s{j}", parent=f"s{j - 1}" if j > 1 else None)
    return view


def render(result: dict) -> str:
    """Render a portable snapshot with a single hash-pinned script and no network access."""
    assets = Path(__file__).resolve().parents[1] / "web" / "traces"
    html = (assets / "dashboard.html").read_text(encoding="utf8")
    script = (assets / "dashboard.js").read_text(encoding="utf8")
    style = (assets / "dashboard.css").read_text(encoding="utf8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    view = copy.deepcopy(result)
    # Keep epoch nanoseconds out of JS numbers, which lose precision beyond 53 bits.
    for case in view["cases"]:
        if case["spans"]:
            origin = case["spans"][0]["start_ns"]
            for span in case["spans"]:
                span["start_ns"] -= origin
                span["end_ns"] -= origin
    data = json.dumps(view, allow_nan=False).replace("<", "\\u003c")
    return (
        html.replace("__HASH__", digest)
        .replace("__SCRIPT__", script)
        .replace("__STYLE__", style)
        .replace("__DATA__", data)
    )


def read(path: Path, cap: int) -> bytes:
    with path.open("rb") as f:
        return f.read(cap + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--forest", action="store_true")
    args = parser.parse_args()
    folder = args.directory
    raw = read(folder / "capture.jsonl", 131072)
    reviews = read(folder / "reviews.json", 16384)
    result = analyze(raw, reviews, args.forest)
    (folder / "dashboard.html").write_text(render(result), encoding="utf8", newline="\n")
    (folder / "study.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    (folder / "observations.jsonl").write_bytes(b"\n".join(raw.splitlines()[1:]) + b"\n")
    (folder / "diagnostics.json").write_text(
        json.dumps(result["diagnostics"], indent=2), encoding="utf8"
    )
    print(
        json.dumps(
            {
                "manifest": result["manifest"],
                "detection": result["detection"],
                "ranks": [r["procedure"]["rank"] for r in result["cases"] if "procedure" in r],
            }
        )
    )


if __name__ == "__main__":
    main()
