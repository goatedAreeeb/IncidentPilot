import unittest
from threading import Event

from incidentpilot.config import EPOCH, MAX_EVENTS, WINDOW
from incidentpilot.ingest.schema import Code, Kind
from incidentpilot.testbed import Cancelled, Scenario, run_scenario, stop_scenario


class Testbed(unittest.TestCase):
    def test_reproducible_fault_propagation_and_recovery(self):
        for scenario, service, code in [
            (Scenario.DATABASE, "database", Code.POOL_WAIT),
            (Scenario.CACHE, "cache", Code.CACHE_MISS),
            (Scenario.UPSTREAM, "upstream", Code.TIMEOUT),
        ]:
            with self.subTest(scenario=scenario):
                run = run_scenario(scenario, 42)
                self.assertEqual(run, run_scenario(scenario, 42))
                self.assertEqual(len(run.events), MAX_EVENTS)
                self.assertEqual((run.label.service, run.label.family), (service, scenario.value))
                self.assertNotEqual(run.run_id, run_scenario(scenario, 43).run_id)
                bad = [e for e in run.events if e.kind == Kind.LOG and e.value != Code.OK]
                self.assertEqual({e.service_id for e in bad}, {service, "api", "frontend"})
                self.assertEqual(
                    {(e.timestamp - EPOCH) // WINDOW for e in bad},
                    set(range(run.label.start, run.label.end)),
                )
                for e in bad:
                    self.assertEqual(e.value, code if e.service_id == service else Code.DEPENDENCY)
                    self.assertNotIn("label", e.record())

    def test_controls_cancel_and_seed_validation(self):
        for scenario in (Scenario.NORMAL, Scenario.NOISY):
            run = run_scenario(scenario, 42)
            self.assertIsNone(run.label)
            self.assertTrue(all(e.value == Code.OK for e in run.events if e.kind == Kind.LOG))
        signal = Event()
        stop_scenario(signal)
        with self.assertRaises(Cancelled):
            run_scenario(Scenario.NORMAL, 0, stop=signal)
        for seed in (-1, True, 2**32, 0.5):
            with self.assertRaises(ValueError):
                run_scenario(Scenario.NORMAL, seed)
