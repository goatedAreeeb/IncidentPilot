import unittest
from dataclasses import asdict
from uuid import uuid4

from benchmarks.cancellations import score
from stage2.evidence import GUIDE_SHA, GUIDES, Observation


class CancellationScoreTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for code in ("00000", "55P03", "57014", "57014", "00000", "57014"):
            event = Observation(uuid4().hex, code, 400, 200 if code == "00000" else 503)
            self.rows.append(
                dict(evidence=asdict(event), corpus=GUIDE_SHA, status="healthy", audit=[])
            )
        self.rows[1].update(
            status="review", guide={"id": "pg-55P03"}, audit=["model", "tool", "model"]
        )
        self.rows[-1].update(
            status="partial", reason="missing_wait_samples", audit=["read_wait_samples"]
        )
        for idx, choice, code, text in (
            (2, "LOCK", "55P03", "The statement was blocked on a lock."),
            (3, "DELAY", "57014", "The statement was cancelled during a sleep delay."),
        ):
            row = self.rows[idx]
            guide = GUIDES[code]
            row.update(
                status="review",
                model_choice=choice,
                guide=dict(id="pg-" + code, title=guide.title, version=1, check=guide.check),
                wait_evidence=dict(
                    id="waits-" + row["evidence"]["trace"],
                    source="pg_stat_activity+pg_blocking_pids",
                    blocked=12 if idx == 2 else 0,
                    sleeping=12 if idx == 3 else 0,
                    other=0,
                ),
                candidates=[code],
                rrf_scores={code: 0.032},
                audit=["read_wait_samples", "model", "inspect_" + choice.lower(), "model"],
                unverified_model_draft=text,
            )

    def test_fixed_code_and_evidence_baselines(self):
        result = score(self.rows)
        self.assertEqual(result["code_only_correct"], 1)
        self.assertEqual(result["wait_rule_correct"], 2)
        self.assertEqual(result["model_choice_correct"], 2)
        self.assertEqual(result["correct_routes_with_draft"], 2)
        self.assertNotIn(self.rows[2]["evidence"]["trace"], str(result))

    def test_dropped_proposal_is_scored_as_a_miss(self):
        row = self.rows[2]
        for key in ("unverified_model_draft", "guide", "model_choice", "candidates", "rrf_scores"):
            del row[key]
        row.update(status="partial", audit=["read_wait_samples", "model"])
        result = score(self.rows)
        self.assertEqual(result["model_choice_correct"], 1)
        self.assertEqual(result["wait_rule_correct"], 2)

    def test_reject_cross_trace_reference(self):
        self.rows[2]["wait_evidence"]["id"] = self.rows[3]["wait_evidence"]["id"]
        with self.assertRaises(ValueError):
            score(self.rows)

    def test_reject_changed_guide(self):
        self.rows[3]["guide"]["check"] = "untrusted"
        with self.assertRaises(ValueError):
            score(self.rows)

    def test_reject_control_leakage(self):
        self.rows[-1]["model_choice"] = "DELAY"
        with self.assertRaises(ValueError):
            score(self.rows)
