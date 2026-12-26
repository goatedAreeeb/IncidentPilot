import unittest
from dataclasses import replace
from unittest.mock import patch

from incidentpilot.agent.graph import investigate
from incidentpilot.agent.tools import Result, State
from incidentpilot.detection.baseline import threshold, windows
from incidentpilot.ingest.schema import Code, Kind
from incidentpilot.rca.graph_ranker import rank_causes
from incidentpilot.testbed import Scenario, run_scenario


class Diagnosis(unittest.TestCase):
    def test_topology_bonus_requires_caller_on_same_trace(self):
        alerts = threshold(windows(run_scenario(Scenario.CACHE, 42).events))
        lead = rank_causes(alerts)[0]
        isolated = rank_causes([a for a in alerts if a.service == "cache"])[0]
        disabled = rank_causes(alerts, topology=False)[0]
        self.assertEqual(isolated, disabled)
        self.assertIsNone(isolated.caller)
        self.assertAlmostEqual(lead.score - isolated.score, 0.25)

    def test_root_and_citations(self):
        for scenario, service, book in [
            (Scenario.DATABASE, "database", "db-01"),
            (Scenario.CACHE, "cache", "cache-01"),
            (Scenario.UPSTREAM, "upstream", "up-01"),
        ]:
            run = run_scenario(scenario, 42)
            report = investigate(run.events)
            self.assertEqual(report.status, "complete")
            self.assertEqual(report.hypotheses[0].service, service)
            self.assertEqual(report.hypotheses[0].caller, "api")
            self.assertGreater(report.hypotheses[0].score, report.hypotheses[1].score)
            self.assertEqual(report.runbooks[0].id, book)
            evidence = {e.id: e for e in report.evidence}
            self.assertTrue(set(report.evidence).issubset(set(run.events)))
            for h in report.hypotheses:
                self.assertTrue(h.evidence_ids)
                self.assertEqual(len({evidence[i].trace_id for i in h.evidence_ids}), 1)
                self.assertTrue(all(evidence[i].value == Code.OK for i in h.conflicting_ids))

    def test_no_unsupported_root(self):
        for control in (Scenario.NORMAL, Scenario.NOISY):
            report = investigate(run_scenario(control, 42).events)
            self.assertEqual(report.status, "abstained")
            self.assertFalse(report.hypotheses)
        events = run_scenario(Scenario.UPSTREAM, 42).events
        unexplained = tuple(
            replace(e, value=Code.OK.value) if e.kind == Kind.LOG else e for e in events
        )
        report = investigate(unexplained)
        self.assertEqual(report.reason, "insufficient_local_evidence")
        self.assertFalse(report.hypotheses)

    def test_dropped_citation_stops_report(self):
        with patch("incidentpilot.agent.tools.Session.call", return_value=Result(State.OK)):
            report = investigate(run_scenario(Scenario.CACHE, 42).events)
        self.assertEqual(report.reason, "unverified_evidence")
        self.assertFalse(report.hypotheses)
