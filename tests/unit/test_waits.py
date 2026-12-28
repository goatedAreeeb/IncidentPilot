"""Only corroborated waits can justify the selected follow-up check."""

import unittest

from stage2.evidence import DraftRejected
from stage2.waits import Check, WaitSamples, cancellation_draft, parse_check


class WaitEvidenceTests(unittest.TestCase):
    def test_only_supported_events(self):
        self.assertIs(WaitSamples(2, 0, 0).supported_check(), Check.LOCK)
        self.assertIs(WaitSamples(0, 9, 3).supported_check(), Check.DELAY)
        for row in [(0, 0, 0), (0, 0, 12), (1, 0, 0), (0, 1, 0), (5, 1, 0), (1, 6, 1)]:
            with self.subTest(row=row):
                self.assertIsNone(WaitSamples(*row).supported_check())

    def test_invalid_sample_counts(self):
        for row in [(-1, 0, 1), (0, 13, 0), (7, 5, 1), (False, 0, 0), (0, 2.0, 0), (0, 0, "1")]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                WaitSamples(*row)

    def test_route_is_an_enum(self):
        self.assertIs(parse_check(" LOCK\n"), Check.LOCK)
        self.assertIs(parse_check("delay"), Check.DELAY)
        for text in ("LOCK; DROP", "UNKNOWN", "delay or lock", "inspect_lock", "", "LOCK\nDELAY"):
            with self.subTest(text=text):
                self.assertIsNone(parse_check(text))

    def test_queries_contain_no_answer_keys(self):
        for choice in Check:
            self.assertNotIn(choice.guide_code, choice.query)
            self.assertNotIn("57014", choice.query)

    def test_draft_requires_compatible_signal_and_original_identifier(self):
        lock = "The cancelled statement was blocked waiting for a lock."
        delay = "The statement was cancelled during a sleep delay."
        self.assertEqual(cancellation_draft(lock, Check.LOCK), lock)
        self.assertEqual(cancellation_draft(delay, Check.DELAY), delay)
        for choice, text in (
            (Check.LOCK, delay),
            (Check.DELAY, lock),
            (Check.LOCK, lock + " Check for deadlock."),
            (Check.LOCK, lock + " SQLSTATE 55P03."),
            (Check.DELAY, delay + " Kill the session."),
            (Check.LOCK, lock + delay),
            (Check.DELAY, "The statement was cancelled."),
        ):
            with self.subTest(text=text), self.assertRaises(DraftRejected):
                cancellation_draft(text, choice)
