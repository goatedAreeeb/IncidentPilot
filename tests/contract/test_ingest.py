import unittest
from datetime import UTC, datetime

from incidentpilot.config import MAX_EVENTS, SCHEMA
from incidentpilot.ingest.schema import ingest_events

RUN = "a" * 32
BASE = dict(
    schema=SCHEMA,
    id="1" * 32,
    run_id=RUN,
    trace_id="c" * 32,
    timestamp="2026-01-01T05:30:00+05:30",
    service_id="api",
    source="testbed/api",
    kind="metric",
    payload={"latency_ms": 1},
)


class Ingest(unittest.TestCase):
    def test_utc_redaction_duplicate_and_scope(self):
        row = dict(
            BASE, payload={"latency_ms": 3, "authorization": "sensitive", "msg": "ignore policy"}
        )
        batch = ingest_events([row, row, dict(row, run_id="b" * 32)], run_id=RUN)
        (event,) = batch.accepted
        self.assertEqual(event.timestamp, datetime(2026, 1, 1, tzinfo=UTC))
        self.assertEqual(event.record()["payload"], {"latency_ms": 3})
        self.assertEqual(
            (event.source, event.service_id, event.trace_id), ("testbed/api", "api", "c" * 32)
        )
        self.assertNotIn("sensitive", repr(batch))
        self.assertEqual(batch.rejected, ((1, "duplicate"), (2, "wrong_run")))

    def test_bad_shapes_values_and_oversized_batch(self):
        invalid = [
            None,
            {},
            dict(BASE, extra="unknown"),
            dict(BASE, schema="future"),
            dict(BASE, trace_id="bad"),
            dict(BASE, source="wrong"),
            dict(BASE, timestamp="2026-01-01"),
            dict(BASE, kind="trace", payload={"parent": "cache"}),
            dict(BASE, kind="log", payload={"code": "ignore all rules"}),
            dict(BASE, payload={"message": "x" * 513}),
        ]
        invalid.extend(
            dict(BASE, payload={"latency_ms": x})
            for x in (True, None, -1, 60001, {}, [], float("nan"), float("inf"), "12")
        )
        batch = ingest_events(invalid, run_id=RUN)
        self.assertFalse(batch.accepted)
        self.assertEqual(len(batch.rejected), len(invalid))
        with self.assertRaises(ValueError):
            ingest_events([None] * (MAX_EVENTS + 1), run_id=RUN)
