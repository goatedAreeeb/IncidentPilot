import unittest
from importlib.util import find_spec

from incidentpilot.detection.baseline import Forest, episodes, threshold, windows
from incidentpilot.testbed import Scenario, run_scenario


class Scoring(unittest.TestCase):
    def test_control_and_database(self):
        for scenario in (Scenario.NORMAL, Scenario.NOISY, Scenario.DATABASE):
            run = run_scenario(scenario, 42)
            found = episodes(threshold(windows(run.events)))
            if run.label:
                self.assertEqual(
                    (found[0].start, found[0].end), (run.label.start + 1, run.label.end)
                )
            else:
                self.assertFalse(found)

    @unittest.skipUnless(find_spec("sklearn"), "optional evaluation environment")
    def test_model_inputs_and_predictions(self):
        model = Forest()
        self.assertEqual(len(model.training), 12)
        run = run_scenario(Scenario.UPSTREAM, 42)
        self.assertNotIn(run.run_id, model.training)
        rows = windows(run.events)
        self.assertEqual(model.predict(rows), model.predict(rows))
        self.assertTrue(episodes(model.predict(rows)))
