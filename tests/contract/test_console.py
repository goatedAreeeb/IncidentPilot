import re
import shutil
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from incidentpilot.agent.graph import investigate
from incidentpilot.approval.policy import _simulate
from incidentpilot.config import ROOT

HAS_CONSOLE = all(find_spec(mod) for mod in ("fastapi", "httpx", "uvicorn"))
if HAS_CONSOLE:
    import httpx

    from incidentpilot.api.contracts import RunInput
    from incidentpilot.api.loopback import loopback
    from incidentpilot.api.settings import Limits
    from incidentpilot.api.workspace import Failure, Registry

RUNS = "/v1/scenarios/runs"
JOBS = "/v1/investigations"
DB = {"scenario_id": "db-pool", "seed": 42}


@unittest.skipUnless(HAS_CONSOLE, "optional console packages")
class Console(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory(dir=ROOT)))
        self.enterContext(patch("incidentpilot.approval.policy.ARTIFACTS", self.directory))
        origin = self.enterContext(loopback())
        self.client = self.enterContext(httpx.Client(base_url=origin, timeout=4, trust_env=False))
        self.a = self.start()

    def start(self):
        r = self.client.post("/v1/sessions", json={})
        self.assertEqual(r.status_code, 201, r.text)
        return {"Authorization": "Bearer " + r.json()["token"]}

    @unittest.skipUnless(shutil.which("node"), "Node.js 20+ for the dashboard client")
    def test_console_client_over_http(self):
        completed = subprocess.run(
            [
                shutil.which("node"),
                str(ROOT / "tests/e2e/console_flow.mjs"),
                str(self.client.base_url),
            ],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=25,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("verified-session", completed.stdout)

    def test_served_assets_and_openapi(self):
        html = self.client.get("/")
        self.assertEqual(html.status_code, 200)
        self.assertIn("frame-ancestors 'none'", html.headers["content-security-policy"])
        self.assertEqual(self.client.get("/ready").json()["status"], "ready")
        for asset in ("console.css", "console.js", "client.mjs"):
            r = self.client.get("/" + asset)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.content, (ROOT / "web/console" / asset).read_bytes())
        script = self.client.get("/console.js").text
        targets = set(re.findall(r'\$\("([a-zA-Z]+)"\)', script))
        self.assertGreater(len(targets), 30)
        self.assertFalse(targets - set(re.findall(r'id="([^"]+)"', html.text)))
        spec = self.client.get("/openapi.json").json()
        self.assertEqual(spec["info"]["version"], "0.2.0")
        for path in (
            RUNS,
            JOBS + "/{job_id}",
            "/v1/evidence/{event_id}",
            "/v1/actions/{action_id}/approval",
        ):
            for method in spec["paths"][path].values():
                self.assertIn("security", method)
                self.assertIn("422", method["responses"])
        self.assertEqual(
            self.client.get("/v1/incidents?limit=2&limit=3", headers=self.a).status_code, 400
        )

    def post(self, path, body, auth, key="test-key-1"):
        return self.client.post(path, json=body, headers={**auth, "Idempotency-Key": key})

    def wait_for(self, path, auth):
        end = time.monotonic() + 4
        while time.monotonic() < end:
            response = self.client.get(path, headers=auth)
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            if data["status"] not in {"queued", "running"}:
                return data
            time.sleep(0.005)
        self.fail("worker did not return a terminal state")

    def replay(self, auth, seed=42, scenario="db-pool"):
        response = self.post(
            RUNS, dict(seed=seed, scenario_id=scenario), auth, f"replay-{scenario}-{seed}"
        )
        self.assertEqual(response.status_code, 202, response.text)
        return self.wait_for(RUNS + "/" + response.json()["run_id"], auth)

    def diagnose(self, incident, auth, steps=8):
        path = f"/v1/incidents/{incident['incident_id']}/investigations"
        key = f"diagnose-{incident['incident_id']}-{steps}"
        response = self.post(path, {"max_steps": steps}, auth, key)
        self.assertEqual(response.status_code, 202, response.text)
        job_id = response.json()["job_id"]
        self.assertEqual(self.post(path, {"max_steps": steps}, auth, key).json()["job_id"], job_id)
        self.assertEqual(self.post(path, {"max_steps": 7}, auth, key).status_code, 409)
        return self.wait_for(JOBS + "/" + job_id, auth)

    def test_validation_and_safe_errors(self):
        c = self.client
        key = {"Idempotency-Key": "abcdefgh", **self.a}
        cases = [
            (self.post(RUNS, DB, {}), 401),
            (c.post(RUNS, json=DB, headers=self.a), 422),
            (self.post(RUNS, dict(DB, seed=True), self.a), 422),
            (self.post(RUNS, dict(DB, seed="42"), self.a), 422),
            (self.post(RUNS, dict(DB, scenario_id="private-text"), self.a), 422),
            (self.post(RUNS, dict(DB, scope="private-text"), self.a), 422),
            (c.post("/v1/sessions", json={"token": "private-text"}), 422),
            (c.post(RUNS, json=DB, headers={**key, "Origin": "https://other.invalid"}), 403),
            (c.get("/health", headers={"host": "other.invalid"}), 403),
            (c.post(RUNS, content=b"{}", headers=key), 415),
            (
                c.post(
                    RUNS,
                    content=b'{"seed":2,"seed":1}',
                    headers={**key, "Content-Type": "application/json"},
                ),
                422,
            ),
            (c.post(RUNS, json={"data": "a" * 2049}, headers=key), 413),
            (c.get(RUNS + "/invalid", headers=self.a), 422),
            (c.get("/v1/incidents?limit=0", headers=self.a), 422),
            (c.get("/v1/incidents?status=closed", headers=self.a), 422),
            (c.get("/v1/incidents?scope=private-text", headers=self.a), 422),
            (c.get("/health?token=private-text"), 422),
            (c.get(JOBS + "/" + "0" * 32, headers=self.a), 404),
            (c.get("/artifacts/decisions.sqlite3", headers=self.a), 404),
        ]
        for response, expected in cases:
            self.assertEqual(response.status_code, expected, response.text)
            self.assertNotIn("private-text", response.text)
            self.assertEqual(
                response.json()["error"]["request_id"], response.headers["x-request-id"]
            )
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_scope_and_machine_contract(self):
        other = self.start()
        run = self.replay(self.a)
        self.assertEqual(len(run["timeline"]), 150)
        self.assertNotIn("label", run)
        incident = run["incident"]
        self.assertEqual(incident["opened_tick"], 13)
        self.assertEqual(self.client.get("/v1/incidents", headers=other).json()["items"], [])
        self.assertEqual(
            self.client.get(RUNS + "/" + run["run_id"], headers=other).status_code, 404
        )
        path = f"/v1/incidents/{incident['incident_id']}/investigations"
        self.assertEqual(self.post(path, {}, other).status_code, 404)
        self.assertEqual(self.post(path, {"max_steps": 9}, self.a).status_code, 422)
        self.assertEqual(self.post(path, {"policy_id": "unreviewed"}, self.a).status_code, 422)
        job = self.diagnose(incident, self.a)
        self.assertEqual(job["status"], "succeeded")
        report = job["report"]
        self.assertEqual(report["run_id"], run["replay_id"])
        self.assertEqual(report["hypotheses"][0]["service"], "database")
        self.assertNotIn("label", report)
        self.assertEqual(
            self.client.get(JOBS + "/" + job["job_id"], headers=other).status_code, 404
        )
        for event in report["evidence"]:
            url = "/v1/evidence/" + event["id"] + "?job_id=" + job["job_id"]
            self.assertEqual(self.client.get(url, headers=self.a).json(), event)
            self.assertEqual(self.client.get(url, headers=other).status_code, 404)
        self.assertEqual(
            self.client.get(
                "/v1/evidence/" + "0" * 32 + "?job_id=" + job["job_id"], headers=self.a
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete("/v1/sessions/current", headers=self.a).status_code, 204
        )
        self.assertEqual(
            self.client.get(JOBS + "/" + job["job_id"], headers=self.a).status_code, 401
        )

    def test_idempotency_pagination_and_controls(self):
        def start(_):
            return self.post(RUNS, DB, self.a).json()["run_id"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(start, range(8)))
        self.assertEqual(len(set(ids)), 1)
        first = self.wait_for(RUNS + "/" + ids[0], self.a)
        self.assertEqual(self.post(RUNS, dict(DB, seed=9), self.a).status_code, 409)
        second = self.replay(self.a, scenario="cache-down")
        clear = self.replay(self.a, scenario="noisy-normal")
        self.assertIsNone(clear["incident"])
        result = self.client.get("/v1/incidents?limit=1", headers=self.a).json()
        self.assertEqual(result["items"], [first["incident"]])
        result = self.client.get(
            "/v1/incidents?cursor=" + result["next_cursor"], headers=self.a
        ).json()
        self.assertEqual(result, {"items": [second["incident"]], "next_cursor": None})

    def test_partial_and_tool_failure_never_allow_decision(self):
        incident = self.replay(self.a)["incident"]
        one = self.diagnose(incident, self.a, 1)
        self.assertEqual(one["report"]["reason"], "step_limit")
        with patch("incidentpilot.agent.tools.retrieve", side_effect=TimeoutError):
            failed = self.diagnose(incident, self.a, 6)
        self.assertEqual(failed["report"]["audit"][-1]["state"], "timeout")
        for job in (one, failed):
            self.assertEqual(job["report"]["status"], "partial")
            self.assertIsNone(job["report"]["proposal"])
            path = "/v1/actions/" + "0" * 32 + "/approval"
            r = self.post(path, {"job_id": job["job_id"], "decision": "approve"}, self.a)
            self.assertEqual(r.status_code, 404)
        self.assertFalse(list(self.directory.iterdir()))

    def test_decision_is_session_bound_and_once_only(self):
        a = self.diagnose(self.replay(self.a)["incident"], self.a)
        other = self.start()
        b = self.diagnose(self.replay(other)["incident"], other)
        key = a["report"]["proposal"]["action_id"]
        self.assertNotEqual(b["report"]["proposal"]["action_id"], key)
        path = "/v1/actions/" + key + "/approval"
        body = {"job_id": a["job_id"], "decision": "approve"}
        self.assertEqual(self.post(path, body, other).status_code, 404)
        self.assertEqual(self.post(path, dict(body, decision=True), self.a).status_code, 422)
        self.assertEqual(self.post(path, dict(body, job_id=b["job_id"]), other).status_code, 404)
        with (
            patch("incidentpilot.approval.policy._simulate", wraps=_simulate) as simulate,
            ThreadPoolExecutor(max_workers=4) as pool,
        ):
            receipts = list(pool.map(lambda _: self.post(path, body, self.a).json(), range(4)))
            simulate.assert_called_once()
        self.assertTrue(all(r == receipts[0] for r in receipts))
        self.assertEqual(receipts[0]["simulation"]["successful_calls_lost"], 3)
        self.assertEqual(
            self.client.get(JOBS + "/" + a["job_id"], headers=self.a).json()["receipt"], receipts[0]
        )
        self.assertEqual(self.post(path, dict(body, decision="decline"), self.a).status_code, 409)
        self.assertIsNone(
            self.client.get(JOBS + "/" + b["job_id"], headers=other).json()["receipt"]
        )

    def test_identical_replay_keeps_decision_within_the_session(self):
        first = self.replay(self.a)
        job = self.diagnose(first["incident"], self.a)
        action_id = job["report"]["proposal"]["action_id"]
        path = f"/v1/actions/{action_id}/approval"
        refusal = {"job_id": job["job_id"], "decision": "decline"}
        receipt = self.post(path, refusal, self.a).json()
        self.assertEqual(receipt["decision"], "decline")
        second_id = self.post(RUNS, DB, self.a, "another-run").json()["run_id"]
        second = self.wait_for(RUNS + "/" + second_id, self.a)
        self.assertNotEqual(first["run_id"], second_id)
        self.assertEqual(first["replay_id"], second["replay_id"])
        again = self.diagnose(second["incident"], self.a)
        self.assertEqual(again["receipt"], receipt)
        approval = {"job_id": again["job_id"], "decision": "approve"}
        with patch("incidentpilot.approval.policy._simulate") as simulate:
            self.assertEqual(self.post(path, approval, self.a).status_code, 409)
            simulate.assert_not_called()

    def test_cancellation_cannot_publish_a_late_result(self):
        started, release = Event(), Event()
        from incidentpilot.api.workspace import generate

        def blocked(task, body):
            data = generate(task, body)
            started.set()
            release.wait(3)
            return data

        with patch("incidentpilot.api.workspace.generate", side_effect=blocked):
            path = RUNS + "/" + self.post(RUNS, DB, self.a).json()["run_id"]
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(
                    self.client.delete(path, headers=self.a).json()["status"], "cancelled"
                )
            finally:
                release.set()
        self.assertEqual(self.wait_for(path, self.a)["status"], "cancelled")
        self.assertFalse(self.client.get("/v1/incidents", headers=self.a).json()["items"])

    def test_worker_error_and_dependency_health(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        with patch("incidentpilot.api.routes.read_config", side_effect=OSError("private-text")):
            r = self.client.get("/ready")
            self.assertEqual(r.status_code, 503)
            self.assertNotIn("private-text", r.text)
        with (
            patch("incidentpilot.api.workspace.generate", side_effect=RuntimeError("private-text")),
            self.assertLogs("incidentpilot.api.workspace"),
        ):
            run = self.replay(self.a)
        self.assertEqual((run["status"], run["error"]), ("failed", "JOB_FAILED"))
        self.assertFalse(run["timeline"])

    def test_cancel_investigation_is_terminal_and_retries_keep_the_same_job(self):
        incident = self.replay(self.a)["incident"]
        started, release = Event(), Event()

        def blocked(events, **kwargs):
            result = investigate(events, **kwargs)
            started.set()
            release.wait(3)
            return result

        with patch("incidentpilot.api.workspace.investigate", side_effect=blocked):
            path = f"/v1/incidents/{incident['incident_id']}/investigations"
            job_id = self.post(path, {}, self.a).json()["job_id"]
            url = JOBS + "/" + job_id
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(
                    self.client.delete(url, headers=self.a).json()["status"], "cancelled"
                )
            finally:
                release.set()
        repeated = self.post(path, {}, self.a).json()
        self.assertEqual(
            (repeated["job_id"], repeated["status"], repeated["report"]),
            (job_id, "cancelled", None),
        )
        self.assertEqual(self.client.delete(url, headers=self.a).json(), repeated)

    def test_unavailable_ledger_does_not_record_success(self):
        job = self.diagnose(self.replay(self.a)["incident"], self.a)
        url = "/v1/actions/" + job["report"]["proposal"]["action_id"] + "/approval"
        body = {"decision": "approve", "job_id": job["job_id"]}
        with (
            patch("incidentpilot.approval.policy._ledger", side_effect=OSError("private-text")),
            patch("incidentpilot.approval.policy._simulate") as simulate,
        ):
            response = self.post(url, body, self.a)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private-text", response.text)
            self.assertEqual(self.client.get("/ready").status_code, 503)
            self.assertIsNone(
                self.client.get(JOBS + "/" + job["job_id"], headers=self.a).json()["receipt"]
            )
            simulate.assert_not_called()
        self.assertEqual(self.post(url, body, self.a).status_code, 200)

    def test_budget_deadline_and_expiry(self):
        now = [0]
        registry = Registry(
            Limits(sessions=1, runs=1, workers=1, pending=1, idle_seconds=20, job_seconds=3),
            clock=lambda: now[0],
        )
        self.addCleanup(registry.close)
        token = registry.create().token
        with self.assertRaises(Failure) as full:
            registry.create()
        self.assertEqual(full.exception.status, 429)
        entered, release = Event(), Event()

        def stuck(*_):
            entered.set()
            release.wait(3)

        with patch("incidentpilot.api.workspace.generate", side_effect=stuck):
            try:
                run = registry.submit_run(token, "one", RunInput(**DB))
                self.assertTrue(entered.wait(2))
                with self.assertRaises(Failure) as limited:
                    registry.submit_run(token, "two", RunInput(**DB))
                self.assertEqual(limited.exception.status, 429)
                now[0] = 4
                self.assertEqual(registry.run(token, run.run_id).error, "JOB_TIMEOUT")
                now[0] = 25
                with self.assertRaises(Failure) as expired:
                    registry.run(token, run.run_id)
                self.assertEqual(expired.exception.status, 401)
            finally:
                release.set()
