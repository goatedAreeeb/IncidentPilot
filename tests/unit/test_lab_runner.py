import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.run_lab import PASSWORDS, run


class LabRunnerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("scripts.run_lab.ROOT", Path(folder)))

    @patch("scripts.run_lab.shutil.which", return_value="docker")
    @patch("scripts.run_lab.subprocess.run")
    def test_isolation_and_cleanup_on_failure(self, process, _docker):
        failure = subprocess.CalledProcessError(1, ["docker"])
        process.side_effect = [None, None, None, None, failure, None]
        with (
            patch.dict(os.environ, {"AWS_PROFILE": "personal", "PILOT_PASSWORD": "existing"}),
            patch("builtins.print"),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            run()
        calls = process.call_args_list
        self.assertEqual(len(calls), 6)
        project = calls[0].args[0][3]
        self.assertRegex(project, "^pilot-[a-f0-9]{24}$")
        self.assertEqual(calls[-1].args[0][-3:], ["down", "--volumes", "--remove-orphans"])
        self.assertEqual(calls[-2].args[0][-1], "fixture")
        for call in calls:
            self.assertEqual(call.args[0][2:4], ["-p", project])
            env = call.kwargs["env"]
            self.assertNotIn("AWS_PROFILE", env)
            self.assertNotEqual(env["PILOT_PASSWORD"], "existing")
            self.assertEqual(len({env[k] for k in PASSWORDS}), len(PASSWORDS))
            self.assertFalse(any(env[k] in call.args[0] for k in PASSWORDS))
            self.assertTrue(call.kwargs["check"])

    @patch("scripts.run_lab.shutil.which", return_value="docker")
    @patch("scripts.run_lab.subprocess.run")
    def test_runs_retrieval_eval_and_tears_down(self, process, _docker):
        with patch("builtins.print"):
            output = run(forest=True)
        self.assertEqual(
            {p.name for p in output.iterdir()}, {"capture.jsonl", "reviews.json", "retrieval.json"}
        )
        self.assertIn("stage2.trace_review", process.call_args_list[-4].args[0])
        self.assertIn("--forest", process.call_args_list[-3].args[0])
        self.assertEqual(process.call_args_list[-2].args[0][-1], "stage2.retrieval_eval")
        self.assertIn("down", process.call_args_list[-1].args[0])
