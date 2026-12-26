"""Development-only parity check across the Python and loopback HTTP paths."""

import math
import os
import platform
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter, sleep

import httpx

from incidentpilot.agent.graph import investigate
from incidentpilot.api.contracts import Evidence, Finding, InvestigationStatus, RunStatus
from incidentpilot.api.loopback import loopback
from incidentpilot.api.settings import VERSION
from incidentpilot.config import GENERATOR, ROOT, SCHEMA
from incidentpilot.detection.baseline import CONFIG_ID, read_config, threshold, windows
from incidentpilot.report import verified_payload
from incidentpilot.retrieval.hybrid import CORPUS_ID
from incidentpilot.storage import canonical, digest, publish
from incidentpilot.testbed import Scenario, run_scenario


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def poll(client: httpx.Client, path: str) -> dict:
    deadline = perf_counter() + 12
    while perf_counter() < deadline:
        sleep(0.01)
        data = client.get(path).raise_for_status().json()
        if data["status"] in ("queued", "running"):
            continue
        require(data["status"] == "succeeded", "job failed")
        return data
    raise TimeoutError("polling deadline")


def sample(client: httpx.Client, scenario: Scenario, seed: int) -> dict:
    before = perf_counter()
    replay = run_scenario(scenario, seed)
    reference = investigate(replay.events)
    direct = (perf_counter() - before) * 1000

    before = perf_counter()
    path = "/v1/scenarios/runs"
    submission = (
        client.post(
            path,
            headers={"Idempotency-Key": f"replay-{seed}"},
            json={"scenario_id": scenario, "seed": seed},
        )
        .raise_for_status()
        .json()
    )
    run = RunStatus.model_validate(poll(client, path + "/" + submission["run_id"]))
    job = None
    if run.incident:
        submission = (
            client.post(
                f"/v1/incidents/{run.incident.incident_id}/investigations",
                headers={"Idempotency-Key": f"triage-{seed}"},
                json={},
            )
            .raise_for_status()
            .json()
        )
        job = InvestigationStatus.model_validate(
            poll(client, "/v1/investigations/" + submission["job_id"])
        )
    elapsed = (perf_counter() - before) * 1000

    require(run.replay_id == replay.run_id, "mismatched replay")
    rows = windows(replay.events)
    require(len(run.timeline) == len(rows), "incomplete timeline")
    for point, row in zip(run.timeline, rows, strict=True):
        require(
            (point.service, point.tick) == (row.service, row.tick)
            and (point.mean_ms, point.peak_ms, point.error_rate) == row.features(),
            "incorrect timeline",
        )
    require(
        {(x.service, x.tick) for x in run.timeline if x.alert}
        == {(x.service, x.tick) for x in threshold(rows)},
        "alert mismatch",
    )
    direct_payload = Finding.model_validate(verified_payload(reference, replay.events))
    exclusions = {"proposal": {"action_id"}}
    expected = direct_payload.model_dump(mode="json", exclude=exclusions)
    if job is None:
        require(reference.status == "abstained" and not reference.alerts, "missed incident")
    else:
        require(job.receipt is None and job.report is not None, "invalid job state")
        require(
            job.report.model_dump(mode="json", exclude=exclusions) == expected, "report mismatch"
        )
        known = {e.id: e for e in replay.events}
        for event in job.report.evidence:
            actual = client.get(
                f"/v1/evidence/{event.id}", params={"job_id": job.job_id}
            ).raise_for_status()
            require(
                Evidence.model_validate_json(actual.content)
                == event
                == Evidence.model_validate(known[event.id].record()),
                "wrong citation",
            )
    return {
        "replay_id": replay.run_id,
        "scenario": scenario.value,
        "seed": seed,
        "status": reference.status,
        "citations": len(reference.evidence),
        "report_sha256": digest(expected),
        "direct_ms": round(direct, 3),
        "http_ms": round(elapsed, 3),
    }


def percentiles(rows: list[dict], key: str) -> dict:
    values = sorted(r[key] for r in rows)
    return {f"p{q}": values[math.ceil(q * len(values) / 100) - 1] for q in (50, 95)}


def main() -> None:
    validation = read_config()["validation"]
    cases = []
    with loopback() as base, httpx.Client(base_url=base, timeout=4, trust_env=False) as client:
        for family, seeds in validation.items():
            for seed in seeds:
                access = client.post("/v1/sessions", json={}).raise_for_status().json()
                client.headers["Authorization"] = "Bearer " + access["token"]
                try:
                    cases.append(sample(client, Scenario(family), seed))
                finally:
                    client.delete("/v1/sessions/current").raise_for_status()
                    del client.headers["Authorization"]
    files = [
        *(ROOT / "src/incidentpilot").rglob("*.py"),
        *(ROOT / "web/console").glob("*"),
        ROOT / "requirements-api.lock",
        Path(__file__).resolve(),
    ]
    summary = {
        "experiment_id": "console-parity-v1",
        "version": VERSION,
        "source_sha256": digest(
            {
                p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf8")
                for p in files
                if p.is_file()
            }
        ),
        "config_id": CONFIG_ID,
        "corpus_id": CORPUS_ID,
        "split": "validation",
        "split_id": digest(validation),
        "dataset": GENERATOR,
        "schema": SCHEMA,
        "platform": platform.platform(),
        "cpu": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": sys.version.split()[0],
        "packages": {
            name: version(name) for name in ("fastapi", "pydantic", "uvicorn", "starlette", "httpx")
        },
        "count": len(cases),
        "citations": sum(r["citations"] for r in cases),
        "report_digest": digest([r["report_sha256"] for r in cases]),
        "direct_ms": percentiles(cases, "direct_ms"),
        "http_ms": percentiles(cases, "http_ms"),
    }
    publish("console-parity-v1.json", canonical(dict(summary, runs=cases)))
    print(canonical(summary))


if __name__ == "__main__":
    main()
