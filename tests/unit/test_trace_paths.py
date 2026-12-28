import unittest
from copy import deepcopy
from uuid import uuid4

from stage2.evidence import Observation
from stage2.paths import NAMES, validate_path


def spans(milliseconds: int = 1, code: str = "00000") -> dict:
    trace = uuid4().hex
    path = []
    parent = None
    for i, name in enumerate(NAMES):
        key = f"{i + 1:016x}"
        path.append(
            dict(
                trace=trace,
                id=key,
                parent=parent,
                name=name,
                start_ns=(i + 1) * 1_000_000,
                end_ns=(7 - i + milliseconds) * 1_000_000,
            )
        )
        parent = key
    return dict(
        event=dict(
            trace=trace,
            code=code,
            http_status=200 if code == "00000" else 503,
            elapsed_ms=milliseconds,
        ),
        spans=path,
    )


class PathTests(unittest.TestCase):
    def test_chain_and_timeout(self):
        row = spans()
        event = Observation(**row["event"])
        self.assertEqual(validate_path(row["spans"], event), event.trace)
        self.assertEqual(validate_path(row["spans"][:2], None), event.trace)
        with self.assertRaises(ValueError):
            validate_path(row["spans"], None)

    def test_reject_misbound_evidence_or_free_text(self):
        row = spans()
        event = Observation(**row["event"])
        for change in (
            dict(trace=uuid4().hex),
            dict(parent=None),
            dict(id="0" * 16),
            dict(id="1".zfill(16)),
            dict(name="db"),
            dict(start_ns=True),
            dict(end_ns=12_000_000),
            dict(end_ns=7_000_000),
            dict(sql="anything"),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                path = deepcopy(row["spans"])
                path[-1].update(change)
                validate_path(path, event)
