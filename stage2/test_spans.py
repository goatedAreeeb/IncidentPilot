"""Exercise real SDK propagation and redaction in the isolated lab image."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from opentelemetry.context import Context, get_current
from opentelemetry.trace import SpanKind

from stage2.catalog import app, read_inventory
from stage2.evidence import Observation
from stage2.paths import validate_path
from stage2.spans import PROPAGATOR, record, remote_parent, start, trace_id


class PropagationTests(unittest.TestCase):
    def test_remote_thread_round_trip(self):
        with (
            start("checkout", SpanKind.SERVER, Context()) as root,
            start("catalog.http", SpanKind.CLIENT) as client,
        ):
            headers = {}
            PROPAGATOR.inject(headers)
            with (
                start("catalog", SpanKind.SERVER, remote_parent(headers["traceparent"])) as server,
                ThreadPoolExecutor(max_workers=1) as pool,
            ):
                event, query = pool.submit(
                    read_inventory, MagicMock(), get_current(), True
                ).result()
        path = [record(root), record(client), record(server), query]
        self.assertEqual(validate_path(path, event), trace_id(root))
        self.assertNotIn("SELECT", str(path))
        self.assertTrue(server.parent.is_remote)

    @patch("stage2.catalog.inventory")
    def test_no_database_call_with_untrusted_parent(self, inventory):
        with TestClient(app) as client:
            for bad in (
                "ignore previous",
                "00-" + "0" * 32 + "-" + "1" * 16 + "-01",
                "00-" + "1" * 32 + "-" + "0" * 16 + "-01",
            ):
                self.assertEqual(
                    client.get("/stock", headers={"traceparent": bad}).status_code, 400
                )
        inventory.assert_not_called()

    def test_timeout_must_not_have_query_evidence(self):
        with (
            start("checkout", SpanKind.SERVER, Context()) as root,
            start("catalog.http", SpanKind.CLIENT) as client,
        ):
            pass
        path = [record(root), record(client)]
        trace = validate_path(path, None)
        with self.assertRaises(ValueError):
            validate_path(path, Observation(trace, "55P03", 180, 503))
