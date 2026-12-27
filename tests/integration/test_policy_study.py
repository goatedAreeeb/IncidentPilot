"""Exercise the study on development telemetry only."""

import json
import unittest
from dataclasses import replace
from importlib.util import find_spec
from unittest.mock import patch

from benchmarks.evaluate_policy import evaluate, score, source_digest
from benchmarks.policy_cases import Case, Condition, cases, generate
from benchmarks.policy_variants import Policy, diagnose, verify
from incidentpilot.agent.graph import investigate
from incidentpilot.config import MAX_EVENTS, ROOT
from incidentpilot.detection.baseline import windows
from incidentpilot.ingest.schema import Code, Kind
from incidentpilot.storage import digest
from incidentpilot.testbed import Scenario, run_scenario


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = cases("development")
        cls.pair = generate(cls.plan[5])

    def test_split_manifest_and_final_gate(self):
        self.assertEqual(len(self.plan), 28)
        self.assertEqual(len({c.seed for c in self.plan}), 28)
        self.assertEqual(sum(c.condition == Condition.CONTROL for c in self.plan), 4)
        with self.assertRaises(ValueError):
            cases("holdout")
        with self.assertRaises(ValueError):
            Case(4000, 4005, Scenario.DATABASE, Condition.PAIR, Scenario.DATABASE)
        with patch("benchmarks.evaluate_policy.generate") as generator:
            for wrong in (None, "0" * 64):
                with self.assertRaisesRegex(ValueError, "frozen source"):
                    evaluate("final", frozen_source=wrong)
            with (
                patch("benchmarks.evaluate_policy.source_digest", return_value="0" * 64),
                self.assertRaisesRegex(ValueError, "unrecognized final"),
            ):
                evaluate("final", frozen_source="0" * 64)
            generator.assert_not_called()
        manifest = json.loads((ROOT / "configs/policy-suite-v1.json").read_text())
        manifest["final_blocks"][0] = manifest["development_blocks"][0]
        with (
            patch("benchmarks.policy_cases.SUITE_ID", digest(manifest)),
            patch("benchmarks.policy_cases.json.loads", return_value=manifest),
            patch(
                "benchmarks.policy_cases.read_config",
                return_value={"training_normal": [], "validation": {}, "holdout": {}},
            ),
            self.assertRaisesRegex(ValueError, "reused"),
        ):
            cases("development")

    def test_pair_is_reproducible_and_conserves_latency(self):
        self.assertEqual(self.pair, generate(self.plan[5]))
        self.assertEqual(len(self.pair.events), MAX_EVENTS)
        self.assertEqual(self.pair.roots, ("database", "cache"))
        self.assertEqual(len(windows(self.pair.events)), 150)
        case = self.plan[5]
        primary = run_scenario(case.scenario, case.seed)
        self.assertNotEqual(primary.run_id, self.pair.events[0].run_id)
        changes = {}
        for old, new in zip(primary.events, self.pair.events, strict=True):
            if old.kind == Kind.METRIC:
                changes.setdefault(new.trace_id, {})[new.service_id] = new.value - old.value
        self.assertTrue(any(row["cache"] > 0 for row in changes.values()))
        for row in changes.values():
            self.assertEqual(row["database"], 0)
            self.assertEqual(row["upstream"], 0)
            self.assertEqual(row["cache"], row["api"])
            self.assertEqual(row["cache"], row["frontend"])

    def test_same_capacity_and_lead_ablation(self):
        sample = self.pair
        self.assertEqual(diagnose(sample.events, Policy.FULL), investigate(sample.events))
        for policy in Policy:
            finding = verify(diagnose(sample.events, policy), sample.events)
            counts = score(sample.roots, finding)
            self.assertEqual(counts["pair_hits"], int(policy in (Policy.FULL, Policy.FLAT_ALL)))
            self.assertEqual(counts["top1"], 1)
            self.assertEqual(counts["book_hits"], int(policy != Policy.NO_BOOK))
            self.assertEqual(finding["repeated"], 0)
            self.assertEqual(finding["attempts"], finding["ok"])

    def test_masking_does_not_use_evaluator_truth(self):
        masked = generate(self.plan[8])
        self.assertTrue(
            all(
                e.value == Code.OK
                for e in masked.events
                if e.kind == Kind.LOG and e.service_id == "database"
            )
        )
        self.assertTrue(
            any(e.kind == Kind.LOG and e.value == Code.DEPENDENCY for e in masked.events)
        )
        for policy in Policy:
            result = diagnose(masked.events, policy)
            self.assertEqual(result.status, "abstained")
            self.assertFalse(result.hypotheses)
            self.assertFalse(result.audit)

    def test_partial_diagnosis_on_timeout(self):
        sample = generate(self.plan[11])
        with patch("incidentpilot.agent.tools.retrieve", side_effect=TimeoutError):
            for policy in Policy:
                finding = verify(diagnose(sample.events, policy), sample.events)
                self.assertIsNone(finding["book"])
                self.assertEqual(finding["timeouts"], int(policy != Policy.NO_BOOK))
                self.assertEqual(finding["ranking"][0], "database")
                if policy != Policy.NO_BOOK:
                    self.assertEqual(finding["status"], "partial")

    def test_provenance_checker_rejects_forgery_and_mislabelling(self):
        report = diagnose(self.pair.events, Policy.FULL)
        lead = report.hypotheses[0]
        with self.assertRaisesRegex(ValueError, "unsupported"):
            verify(
                replace(report, hypotheses=(replace(lead, code="ok"), *report.hypotheses[1:])),
                self.pair.events,
            )
        with self.assertRaisesRegex(ValueError, "citations"):
            verify(replace(report, evidence=report.evidence[:-1]), self.pair.events)
        with self.assertRaisesRegex(ValueError, "citations"):
            verify(report, generate(self.plan[6]).events)

    def test_control_and_pair_denominators(self):
        empty = {"ranking": [], "book": None}
        self.assertEqual(sum(score((), empty).values()), 0)
        self.assertEqual(sum(score(("database",), empty).values()), 0)
        ranked = {"ranking": ["api", "cache", "database"], "book": "api-01"}
        counts = score(("cache", "database"), ranked)
        self.assertEqual(
            (counts["top1"], counts["top3"], counts["pair_hits"], counts["book_hits"]), (0, 1, 1, 0)
        )
        self.assertEqual(score((), ranked)["control_diagnoses"], 1)

    @unittest.skipUnless(find_spec("sklearn"), "optional evaluation environment")
    def test_development_export_has_replay_ids_and_matches_counts(self):
        with patch("benchmarks.evaluate_policy.publish") as write:
            summary = evaluate("development")
        write.assert_called_once()
        filename, raw = write.call_args.args
        self.assertEqual(filename, "policy-suite-v1-development.json")
        data = json.loads(raw)
        self.assertEqual(summary["predictions_sha256"], digest(data["runs"]))
        frozen = json.loads((ROOT / "configs/policy-freeze-v1.json").read_text())
        self.assertEqual(summary["predictions_sha256"], frozen["development_predictions_sha256"])
        self.assertEqual(summary["source_sha256"], source_digest())
        self.assertEqual(len({r["run_id"] for r in data["runs"]}), 28)
        self.assertEqual({len(t) for t in data["elapsed_ms"].values()}, {28})
        self.assertEqual((summary["faults"], summary["controls"], summary["pairs"]), (24, 4, 6))
        self.assertEqual(set(summary["policies"]), set(Policy))
        for metrics in summary["policies"].values():
            self.assertEqual(metrics["control_diagnoses"], 0)
            self.assertEqual(metrics["complete"] + metrics["partial"] + metrics["abstained"], 28)
