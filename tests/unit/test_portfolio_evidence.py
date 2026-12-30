"""Keep the reviewer-facing claims tied to the recorded evidence."""

import json
import unittest
from copy import deepcopy

from benchmarks.review import ROOT, compare_runs, verify_decisions, verify_snapshot


class EvidenceTests(unittest.TestCase):
    def test_repeats_identify_case_level_disagreement(self):
        original = json.loads((ROOT / "decision-v1.json").read_text(encoding="utf8"))
        repeats = json.loads((ROOT / "decision-repeats-v1.json").read_text(encoding="utf8"))
        self.assertEqual(compare_runs([original, repeats[0]])["current"], [5, 8, 9, 12, 13, 16])
        self.assertGreaterEqual(len(compare_runs([original, *repeats])["current"]), 6)
        with self.assertRaises(ValueError):
            compare_runs([original, original])
        with self.assertRaises(ValueError):
            compare_runs([original, repeats[0] | {"strands": "changed"}])

    def test_dashboard_matches_pinned_data_and_current_assets(self):
        page = (ROOT / "checkout-review.html").read_text(encoding="utf8")
        view = verify_snapshot(page)
        self.assertEqual(view["cases"][2]["event"]["elapsed_ms"], 401)
        self.assertEqual(view["cases"][3]["event"]["elapsed_ms"], 401)
        self.assertEqual(view["cases"][1]["retrieval_route"], "required_read")
        for change in (
            page.replace("example-01", "example-99"),
            page.replace("</body>", "<script></script></body>"),
        ):
            with self.assertRaises(ValueError):
                verify_snapshot(change)

    def test_rescore_decisions_and_reject_metric_or_config_drift(self):
        original = json.loads((ROOT / "decision-v1.json").read_text(encoding="utf8"))
        metrics = verify_decisions(original)
        self.assertEqual(metrics["current_guarded"]["unsupported"], 0)
        self.assertEqual(metrics["rule"]["correct"], 16)
        for key, subkey in (
            ("metrics", "current"),
            ("predictions", "explicit"),
            ("prompts_sha256", "current"),
            ("elapsed_ms", "explicit"),
        ):
            report = deepcopy(original)
            report[key][subkey] = []
            with self.assertRaises(ValueError):
                verify_decisions(report)
