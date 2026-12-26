import unittest
from dataclasses import replace
from unittest.mock import patch

from incidentpilot.detection.baseline import (
    Episode,
    Window,
    episodes,
    read_config,
    threshold,
    windows,
)
from incidentpilot.evaluation import evaluate, match
from incidentpilot.testbed import Scenario, run_scenario


class Detection(unittest.TestCase):
    def test_no_backfill_or_cross_service_confirmation(self):
        base = Window("api", 0, 250, 250, 0, ())
        rows = [base, replace(base, service="frontend", tick=1)]
        self.assertFalse(threshold(rows))
        rows.extend(replace(base, tick=i) for i in (1, 2, 4, 5))
        self.assertEqual(episodes(threshold(rows)), [Episode(1, 3), Episode(5, 6)])

    def test_one_to_one_half_open(self):
        predictions = [Episode(1, 3), Episode(4, 5), Episode(7, 9)]
        self.assertEqual(match(predictions, None), dict(tp=0, fp=3, fn=0))
        self.assertEqual(match(predictions, Episode(3, 4)), dict(tp=0, fp=3, fn=1))
        self.assertEqual(match(predictions, Episode(2, 6)), dict(tp=1, fp=2, fn=0))

    def test_incomplete_and_mixed_rejected(self):
        rows = run_scenario(Scenario.NORMAL, 7).events
        for invalid in (
            rows[1:],
            (*rows[1:], rows[1]),
            (*rows[1:], replace(rows[0], run_id="b" * 32)),
        ):
            with self.assertRaises(ValueError):
                windows(invalid)

    def test_protocol_is_frozen(self):
        cfg = read_config()
        seeds = cfg["training_normal"] + [
            seed for s in ("validation", "holdout") for group in cfg[s].values() for seed in group
        ]
        self.assertEqual(len(seeds), len(set(seeds)))
        with patch("pathlib.Path.read_text", return_value="{}"), self.assertRaises(ValueError):
            read_config()
        with self.assertRaises(ValueError):
            evaluate("final")
