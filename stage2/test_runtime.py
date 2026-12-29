"""Run inside the lab image against the real SDK and isolated API transport."""

import asyncio
import json
import unittest
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from stage2.evidence import Observation
from stage2.investigate import investigate
from stage2.providers import Local, ModelUnavailable
from stage2.runtime import app, capacity, db_settings
from stage2.store import fuse
from stage2.waits import WaitSamples


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.event = Observation(uuid4().hex, "55P03", 181, 503)
        self.payload = asdict(self.event)

    def test_no_discovery_or_shell_routes(self):
        self.assertEqual(self.client.get("/ping").json()["status"], "Healthy")
        for path in ("/docs", "/openapi.json", "/execute", "/reports"):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_transport_restricts_input(self):
        with patch("stage2.runtime.execute") as worker:
            for payload in (
                self.payload | {"prompt": "external instruction"},
                self.payload | {"code": "XYZ"},
                [],
            ):
                r = self.client.post("/invocations", json=payload)
                self.assertEqual(r.status_code, 422)
                self.assertNotIn("instruction", r.text)
            raw = json.dumps(self.payload).replace("{", '{"code":"55P03",')
            for data, status in [(raw, 422), ("x" * 1025, 413)]:
                r = self.client.post(
                    "/invocations", content=data, headers={"Content-Type": "application/json"}
                )
                self.assertEqual(r.status_code, status)
            self.assertEqual(self.client.post("/invocations", content="x").status_code, 415)
            worker.assert_not_called()

    def test_errors_are_redacted(self):
        with patch("stage2.runtime.execute", side_effect=ValueError("private details")):
            result = self.client.post("/invocations", json=self.payload)
            self.assertEqual(result.status_code, 503)
            self.assertNotIn("private", result.text)

    def test_bounded_admission(self):
        with capacity, capacity:
            self.assertEqual(self.client.post("/invocations", json=self.payload).status_code, 429)

    def test_cloud_requires_explicit_approval(self):
        with (
            patch.dict("os.environ", {}, clear=True),
            self.assertRaisesRegex(RuntimeError, "disabled"),
        ):
            db_settings(True)

    def test_rank_fusion(self):
        self.assertEqual(fuse(["57014", "55P03", "53100"], ["55P03"])[0], "55P03")


class CancellationTests(unittest.TestCase):
    def setUp(self):
        self.event = Observation(uuid4().hex, "57014", 401, 503)
        self.provider = SimpleNamespace(model=Mock(), name="offline", encoder="test")
        self.index = Mock()

    def test_no_lab_source_or_insufficient_evidence_skips_model(self):
        cloud = asyncio.run(investigate(self.event, self.index, self.provider))
        self.assertEqual(cloud["reason"], "wait_source_unavailable")
        self.index.cancel_waits.assert_not_called()
        for samples, reason in (
            (None, "missing_wait_samples"),
            (WaitSamples(3, 1, 0), "ambiguous_wait_samples"),
        ):
            self.index.cancel_waits.return_value = samples
            report = asyncio.run(investigate(self.event, self.index, self.provider, lab_waits=True))
            self.assertEqual(report["reason"], reason)
            self.assertEqual(report["audit"], ["read_wait_samples"])
        self.provider.model.assert_not_called()
        self.index.populate.assert_not_called()

    def test_probe_errors_do_not_leak(self):
        self.index.cancel_waits.side_effect = RuntimeError("private SQL text")
        report = asyncio.run(investigate(self.event, self.index, self.provider, lab_waits=True))
        self.assertEqual(report["status"], "partial")
        self.assertNotIn("private", json.dumps(report))
        self.provider.model.assert_not_called()

    def test_local_readiness_is_independent_of_model_availability(self):
        with patch("httpx.Client") as client:
            provider = Local()
            http = client.return_value
            http.get.return_value.json.return_value = {"models": []}
            healthy = Observation(uuid4().hex, "00000", 1, 200)
            self.assertEqual(
                asyncio.run(investigate(healthy, self.index, provider))["status"], "healthy"
            )
            self.index.cancel_waits.return_value = None
            missing = asyncio.run(investigate(self.event, self.index, provider, lab_waits=True))
            self.assertEqual(missing["reason"], "missing_wait_samples")
            http.get.assert_not_called()
            self.index.cancel_waits.return_value = WaitSamples(0, 5, 1)
            partial = asyncio.run(investigate(self.event, self.index, provider, lab_waits=True))
            self.assertEqual(partial["reason"], "model_unavailable")
            self.assertEqual(partial["wait_rule"], "DELAY")
            self.assertNotIn("model_choice", partial)
            self.assertEqual(partial["audit"], ["read_wait_samples"])
            with self.assertRaises(ModelUnavailable):
                provider.embed("read")
            http.post.assert_not_called()
            self.index.diagnostic_search.assert_not_called()

    def test_initial_index_failure_returns_redacted_report(self):
        self.index.populate.side_effect = RuntimeError("private database details")
        event = Observation(uuid4().hex, "55P03", 180, 503)
        report = asyncio.run(investigate(event, self.index, self.provider))
        self.assertEqual(report["reason"], "provider_or_tool_failure")
        self.assertEqual(report["status"], "partial")
        self.assertNotIn("private", json.dumps(report))
        self.provider.model.assert_not_called()

    def test_reject_untrusted_or_contradictory_choice_before_tool(self):
        class Reply(str):
            stop_reason = "end_turn"

        self.index.cancel_waits.return_value = WaitSamples(8, 0, 0)
        for choice, reason in (
            ("DELAY", "choice_conflicts_with_samples"),
            ("LOCK and DROP", "no_valid_diagnostic_choice"),
        ):
            with patch("strands.Agent") as agent:
                agent.return_value.invoke_async = AsyncMock(return_value=Reply(choice))
                report = asyncio.run(
                    investigate(self.event, self.index, self.provider, lab_waits=True)
                )
                self.assertEqual(report["reason"], reason)
                self.assertNotIn("guide", report)
                self.assertNotIn("unverified_model_draft", report)
                self.index.diagnostic_search.assert_not_called()
