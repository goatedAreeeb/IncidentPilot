import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from incidentpilot.__main__ import main
from incidentpilot.agent.graph import investigate
from incidentpilot.config import ROOT, WINDOWS
from incidentpilot.report import export
from incidentpilot.storage import digest, publish
from incidentpilot.testbed import Scenario, run_scenario


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if "href" in attributes:
            self.links.append(attributes["href"])


class LocalCLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(
            dir=ROOT / "artifacts" if (ROOT / "artifacts").exists() else ROOT
        )
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

        def write(name, content):
            return publish(name, content, directory=self.work)

        self.enterContext(patch("incidentpilot.report.publish", write))
        self.enterContext(patch("incidentpilot.__main__.publish", write))

    def invoke(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(list(args)), 0)
        return json.loads(output.getvalue())

    def test_user_journey_and_all_anchor_targets(self):
        for params, status in [
            ((), "complete"),
            (("cache-down", "--max-steps", "1"), "partial"),
            (("noisy-normal",), "abstained"),
        ]:
            output = self.invoke("demo", *params)
            self.assertEqual(output["status"], status)
            report = json.loads(Path(output["report"]).read_text(encoding="utf8"))
            self.assertEqual(report["status"], status)
            self.assertNotIn("label", report)
            self.assertNotIn("scenario", report)
            page = Path(output["dashboard"]).read_text(encoding="utf8")
            self.assertIn(status.capitalize(), page)
            parser = Links()
            parser.feed(page)
            self.assertNotIn("script", parser.tags)
            self.assertEqual(len(parser.ids), len(set(parser.ids)))
            self.assertEqual(sum(h.startswith("#w") for h in parser.links), WINDOWS)
            for target in parser.links:
                self.assertTrue(target.startswith("#"))
                self.assertIn(target[1:], parser.ids)
            for record in report["evidence"]:
                self.assertEqual(record["run_id"], report["run_id"])
                self.assertIn("#e" + record["id"], parser.links)
            self.assertIn("default-src 'none'", page)

    def test_manifest_integrity_and_regression(self):
        out = self.invoke("replay", "db-pool", "--seed", "42")
        raw = json.loads((self.work / out["file"]).read_text())
        self.assertEqual(digest(raw), out["sha256"])
        self.assertEqual(
            out["sha256"], "f53f226f3e2ffbe537c318e5848af51a14de40feef381f4d22cdd54b3f46afe3"
        )
        self.assertEqual(out["label"]["incident_id"], "eb524b3be896cc5d57725a185fb344ea")
        self.assertNotIn("db-pool", str(raw))

    def test_invalid_seed_and_reference(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(main(["demo", "--seed", "-1"]), 1)
        self.assertIn("error", json.loads(err.getvalue()))
        events = run_scenario(Scenario.CACHE, 42).events
        with self.assertRaises(ValueError):
            export(replace(investigate(events), evidence=()), events)
        self.assertFalse(list(self.work.iterdir()))
        with self.assertRaises(ValueError):
            publish("../outside", "x", directory=self.work)

    def test_parser_does_not_echo_unknown_input(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as failure:
            main(["demo", "untrusted-text"])
        self.assertEqual(failure.exception.code, 2)
        self.assertNotIn("untrusted-text", err.getvalue())

    def test_unrelated_control_cannot_supply_telemetry(self):
        control = investigate(run_scenario(Scenario.NORMAL, 9).events)
        with self.assertRaises(ValueError):
            export(control, run_scenario(Scenario.DATABASE, 9).events)
