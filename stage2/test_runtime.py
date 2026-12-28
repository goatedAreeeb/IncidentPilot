"""Run inside the lab image against the real SDK and isolated API transport."""

import json
import unittest
from dataclasses import asdict
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from stage2.evidence import Observation
from stage2.runtime import app, capacity, db_settings
from stage2.store import fuse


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
