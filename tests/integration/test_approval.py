import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from incidentpilot.agent.graph import investigate
from incidentpilot.approval.policy import Conflict, Decision, _simulate, decide, propose
from incidentpilot.config import ROOT
from incidentpilot.testbed import Scenario, run_scenario


class ActionPolicy(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory(dir=ROOT)))
        self.enterContext(patch("incidentpilot.approval.policy.ARTIFACTS", self.work))
        self.simulate = self.enterContext(
            patch("incidentpilot.approval.policy._simulate", wraps=_simulate)
        )
        self.events = run_scenario(Scenario.DATABASE, 42).events
        self.key = propose(investigate(self.events)).action_id

    def test_decline_missing_approval_wrong_scope(self):
        self.assertIsNone(propose(investigate(self.events, max_steps=1)))
        self.assertIsNone(propose(investigate(run_scenario(Scenario.NORMAL, 42).events)))
        with self.assertRaises(ValueError):
            decide(self.events, self.key, None)
        with self.assertRaises(ValueError):
            decide(run_scenario(Scenario.CACHE, 42).events, self.key, Decision.APPROVE)
        self.assertFalse(list(self.work.iterdir()))
        self.assertIsNone(decide(self.events, self.key, Decision.DECLINE)["simulation"])
        with self.assertRaises(Conflict):
            decide(self.events, self.key, Decision.APPROVE)
        self.simulate.assert_not_called()

    def test_approved_once_on_retry(self):
        one = decide(self.events, self.key, Decision.APPROVE)
        self.assertEqual(decide(self.events, self.key, Decision.APPROVE), one)
        self.simulate.assert_called_once()
        self.assertEqual(one["simulation"]["failed_calls_avoided"], 2)
        self.assertEqual(one["simulation"]["successful_calls_lost"], 3)
        with self.assertRaises(Conflict):
            decide(self.events, self.key, Decision.DECLINE)
