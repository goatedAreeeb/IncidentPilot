import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.run_lab import PASSWORDS, LabPrerequisiteError, check_engine, find_docker, run


def reply(stdout="", stderr="", status=0):
    return subprocess.CompletedProcess(["docker"], status, stdout, stderr)


class DockerDiscoveryTests(unittest.TestCase):
    @patch("scripts.run_lab.shutil.which", return_value=None)
    @patch("scripts.run_lab.sys.platform", "win32")
    def test_standard_installs_including_redirected_local_app_data(self, _which):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for key, prefix in (
                ("USERPROFILE", "AppData/Local/Programs/DockerDesktop"),
                ("LOCALAPPDATA", "Programs/DockerDesktop"),
                ("ProgramFiles", "Docker/Docker"),
            ):
                home = root / key / "with spaces"
                cli = home / prefix / "resources/bin/docker.exe"
                cli.parent.mkdir(parents=True)
                cli.touch()
                env = {"LOCALAPPDATA": str(root / "redirected"), key: str(home)}
                with self.subTest(key=key), patch.dict(os.environ, env, clear=True):
                    self.assertEqual(find_docker(), str(cli))

    @patch("scripts.run_lab.shutil.which", return_value="custom/docker.exe")
    def test_path_wins(self, _which):
        self.assertEqual(find_docker(), "custom/docker.exe")

    @patch("scripts.run_lab.shutil.which", return_value=None)
    def test_missing_cli_stops_before_compose(self, _which):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch("scripts.run_lab.subprocess.run") as process,
            self.assertRaisesRegex(LabPrerequisiteError, "Docker CLI not found"),
        ):
            run()
        process.assert_not_called()

    @patch("scripts.run_lab.subprocess.run")
    def test_compose_versions_and_engine_errors(self, process):
        for answers, reason in (
            ([reply(status=1)], "Compose v2"),
            ([reply("1.29.2")], "Compose v2"),
            ([reply("v2.40.0"), reply("windows")], "Linux containers"),
            (
                [reply("5.8.1"), reply(stderr="permission denied: private details", status=1)],
                "access denied",
            ),
            (
                [reply("5.8.1"), reply(stderr="socket unavailable", status=1)],
                "engine is unreachable",
            ),
            ([subprocess.TimeoutExpired(["docker"], 20)], "timed out"),
        ):
            process.side_effect = answers
            with (
                self.subTest(reason=reason),
                self.assertRaisesRegex(LabPrerequisiteError, reason) as problem,
            ):
                check_engine("docker", {})
            self.assertNotIn("private details", str(problem.exception))

    @patch("scripts.run_lab.subprocess.run")
    @patch("scripts.run_lab.sys.platform", "win32")
    def test_check_only_uses_cli_folder_for_helpers_without_modifying_parent(self, process):
        process.side_effect = [reply("5.8.1\n"), reply("linux\n"), reply()]
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / "resources/bin/docker.exe"
            with (
                patch("scripts.run_lab.find_docker", return_value=str(cli)),
                patch("scripts.run_lab.ROOT", Path(folder)),
                patch.dict(os.environ, {"PATH": "old", "AWS_PROFILE": "personal"}),
            ):
                self.assertIsNone(run(check_only=True))
                self.assertEqual(os.environ["PATH"], "old")
                self.assertFalse((Path(folder) / "artifacts").exists())
            calls = process.call_args_list
            self.assertEqual(len(calls), 3)
            self.assertEqual(calls[0].args[0][1:], ["compose", "version", "--short"])
            self.assertEqual(calls[1].args[0][1:], ["info", "--format", "{{.OSType}}"])
            self.assertEqual(calls[2].args[0][-2:], ["config", "--quiet"])
            for call in calls:
                self.assertEqual(call.args[0][0], str(cli))
                env = call.kwargs["env"]
                self.assertEqual(env["PATH"], str(cli.parent) + os.pathsep + "old")
                self.assertNotIn("AWS_PROFILE", env)

    @patch("scripts.run_lab.find_docker", return_value="docker")
    @patch("scripts.run_lab.check_engine")
    @patch("scripts.run_lab.subprocess.run")
    def test_missing_forest_dependency_stops_before_download(self, process, _engine, _docker):
        with (
            patch("scripts.run_lab.importlib.import_module", side_effect=ImportError),
            self.assertRaisesRegex(LabPrerequisiteError, "requirements-eval.lock"),
        ):
            run(forest=True)
        process.assert_not_called()


class LabRunnerTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("scripts.run_lab.ROOT", Path(folder)))
        self.enterContext(patch("scripts.run_lab.check_engine"))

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
    def test_optional_study_stops_only_the_lab_model_after_scoring(self, process, _docker):
        with patch("builtins.print"):
            output = run(study=True)
        self.assertTrue((output / "decisions.json").is_file())
        self.assertTrue((output / "outage.json").is_file())
        calls = [c.args[0] for c in process.call_args_list[-4:]]
        self.assertEqual(calls[0][-1], "stage2.decision_eval")
        self.assertEqual(calls[1][-2:], ["stop", "models"])
        self.assertEqual(calls[2][-1], "stage2.outage_check")
        self.assertIn("down", calls[3])
        self.assertTrue(all(c[2:4] == ["-p", output.name] for c in calls))

    @patch("scripts.run_lab.shutil.which", return_value="docker")
    @patch("scripts.run_lab.subprocess.run")
    def test_runs_retrieval_eval_and_tears_down(self, process, _docker):
        with patch("builtins.print"), patch("scripts.run_lab.importlib.import_module"):
            output = run(forest=True)
        self.assertEqual(
            {p.name for p in output.iterdir()}, {"capture.jsonl", "reviews.json", "retrieval.json"}
        )
        self.assertIn("stage2.trace_review", process.call_args_list[-4].args[0])
        self.assertIn("--forest", process.call_args_list[-3].args[0])
        self.assertEqual(process.call_args_list[-2].args[0][-1], "stage2.retrieval_eval")
        self.assertIn("down", process.call_args_list[-1].args[0])
