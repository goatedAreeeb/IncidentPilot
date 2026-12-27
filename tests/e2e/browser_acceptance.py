"""Rendered console checks. Run explicitly with the optional browser dependencies."""

import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

from incidentpilot.api.loopback import loopback
from incidentpilot.config import ARTIFACTS, ROOT

REPLAY = "55917fe1f020861f0303a342331e12e0"
TRACE = "0b6caf444bd9bb95fba78290d4868e59"
STORAGE = "incidentpilot.console.v1"


class BrowserAcceptance(unittest.TestCase):
    browser: Browser
    page: Page

    @classmethod
    def setUpClass(cls) -> None:
        runner = cls.enterClassContext(sync_playwright())
        cls.browser = runner.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)
        print("Chromium", cls.browser.version)

    def setUp(self) -> None:
        temporary = self.enterContext(TemporaryDirectory(dir=ROOT, prefix="browser-test-"))
        self.enterContext(patch("incidentpilot.approval.policy.ARTIFACTS", Path(temporary)))
        self.origin = self.enterContext(loopback())
        context = self.browser.new_context(
            viewport={"width": 1366, "height": 900}, service_workers="block"
        )
        self.addCleanup(context.close)
        self.errors: list[str] = []

        def restrict(route: Route) -> None:
            if route.request.url.startswith(self.origin + "/"):
                route.continue_()
            else:
                self.errors.append("unexpected outbound request")
                route.abort()

        context.route("**/*", restrict)
        self.page = context.new_page()
        self.page.set_default_timeout(6000)
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.ui = self.page.locator

    def tearDown(self) -> None:
        self.assertEqual(self.errors, [])

    def capture(self, name: str) -> None:
        folder = ARTIFACTS / "browser"
        folder.mkdir(parents=True, exist_ok=True)
        if folder.resolve() != ROOT / "artifacts" / "browser":
            raise ValueError("unexpected screenshot folder")
        # No storage state, network traffic or session tokens in the artifact.
        png = self.page.screenshot(full_page=True, animations="disabled")
        (folder / f"{name}.png").write_bytes(png)

    def start(self) -> None:
        self.page.goto(self.origin)
        expect(self.ui("#lead")).to_have_text("Suspected database issue")
        expect(self.ui("#result")).to_be_visible()
        expect(self.ui("#onset")).to_have_text("02:10")
        expect(self.ui("#bars button")).to_have_count(30)
        expect(self.ui("#map button")).to_have_count(5)
        expect(self.ui("#review")).to_be_visible()
        expect(self.ui("#error")).to_be_hidden()

    def check_width(self) -> None:
        self.assertTrue(
            self.page.evaluate(
                "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
        )
        for selector in ("#scenario", "#history", "#submit", "#bars", "#map", "#ranks"):
            element = self.ui(selector)
            expect(element).to_be_visible()
            self.assertTrue(
                element.evaluate(
                    "e => e.getBoundingClientRect().left >= 0 && "
                    "e.getBoundingClientRect().right <= window.innerWidth"
                ),
                selector,
            )

    def export(self) -> dict:
        with self.page.expect_download() as pending:
            self.ui("#download").click()
        download = pending.value
        self.assertEqual(download.suggested_filename, REPLAY + ".investigation.json")
        raw = download.path().read_text(encoding="utf-8")
        # Compare within the disposable browser without printing the bearer token.
        leaked = self.page.evaluate(
            "([key, text]) => text.includes(JSON.parse(sessionStorage.getItem(key)).token)",
            [STORAGE, raw],
        )
        self.assertFalse(leaked)
        return json.loads(raw)

    def test_keyboard_navigation_and_citations(self) -> None:
        self.start()
        self.check_width()
        self.capture("desktop")
        key = self.page.keyboard.press
        key("Tab")
        expect(self.ui(".skip")).to_be_focused()
        expect(self.ui(".skip")).to_have_css("outline-style", "solid")
        key("Enter")
        expect(self.ui("#analysis")).to_be_focused()
        key("Tab")
        link = self.ui("#ranks button").first
        expect(link).to_be_focused()
        key("Enter")
        expect(self.ui("#source")).to_be_visible()
        record = self.ui("#record")
        for value in (TRACE, REPLAY, "pool_wait", "dependency_error", "testbed/database"):
            expect(record).to_contain_text(value)
        key("Escape")
        expect(link).to_be_focused()
        key("Shift+Tab")
        expect(self.ui("#bars button").nth(13)).to_be_focused()
        for press, index, clock in (
            ("Home", 0, "00:00"),
            ("End", 29, "04:50"),
            ("ArrowLeft", 28, "04:40"),
            ("ArrowRight", 29, "04:50"),
        ):
            key(press)
            bar = self.ui("#bars button").nth(index)
            expect(bar).to_be_focused()
            expect(bar).to_have_attribute("aria-pressed", "true")
            expect(bar).to_have_accessible_name(re.compile(clock))
            expect(self.ui("#clock")).to_contain_text(clock)
            expect(self.ui('#bars [tabindex="0"]')).to_have_count(1)
        expect(self.ui(".readout")).to_have_attribute("aria-live", "polite")
        database = self.ui('[data-service="database"]')
        database.focus()
        key("Space")
        expect(database).to_have_attribute("aria-pressed", "true")
        expect(self.ui("#latency")).to_contain_text("Database")
        expect(self.ui("#runbook")).to_contain_text("Database pool wait")

    def test_phone_layout_and_approval(self) -> None:
        self.page.set_viewport_size({"width": 360, "height": 800})
        self.start()
        self.check_width()
        self.capture("phone")
        self.ui(".audit summary").click()
        self.ui("#runbook summary").click()
        self.check_width()
        self.ui("#ranks button").first.click()
        expect(self.ui("#record")).to_contain_text(TRACE)
        self.assertTrue(self.ui("#source").evaluate("e => e.scrollWidth <= e.clientWidth"))
        self.page.keyboard.press("Escape")
        self.ui("#review").click()
        expect(self.ui("#scope")).to_contain_text("Database")
        expect(self.ui("#scope")).to_contain_text("02:10")
        expect(self.ui("#decision [data-close]")).to_be_focused()
        self.ui("#approve").click()
        expect(self.ui("#proposal")).to_contain_text("2 failed calls avoided")
        expect(self.ui("#proposal")).to_contain_text("3 successful calls lost")
        expect(self.ui("#review")).to_be_hidden()
        self.check_width()

    def test_history_export_and_explicit_decline(self) -> None:
        self.start()
        first = self.export()
        self.assertIsNone(first["job"]["receipt"])
        expect(self.ui("#count")).to_contain_text("4 calls")
        self.ui("#steps").fill("1")
        self.ui("#submit").click()
        expect(self.ui("#reason")).to_contain_text("step limit")
        expect(self.ui("#review")).to_be_hidden()
        expect(self.ui("#count")).to_have_text("1 call / 1 allowed")
        self.ui("#scenario").select_option("noisy-normal")
        self.ui("#seed").fill("99")
        self.ui("#submit").click()
        expect(self.ui("#lead")).to_have_text("No sustained alert")
        expect(self.ui("#review")).to_be_hidden()
        expect(self.ui("#ranks button")).to_have_count(0)
        options = self.ui("#history option")
        expect(options).to_have_count(3)
        self.assertEqual(len(set(options.all_text_contents())), 3)
        self.ui("#history").select_option(index=2)
        expect(self.ui("#scenario")).to_have_value("db-pool")
        expect(self.ui("#seed")).to_have_value("42")
        expect(self.ui("#steps")).to_have_value("8")
        self.ui("#review").click()
        self.ui("#decision [data-close]").click()
        self.assertIsNone(self.export()["job"]["receipt"])
        self.ui("#review").press("Enter")
        self.ui("#decline").press("Space")
        expect(self.ui("#proposal")).to_have_text(re.compile("Simulation declined"))
        expect(self.ui("#proposal")).to_be_focused()
        self.page.reload()
        expect(self.ui("#proposal")).to_contain_text("Simulation declined")
        expect(self.ui("#review")).to_be_hidden()
        restored = self.export()
        self.assertEqual(restored["run"], first["run"])
        self.assertEqual(restored["job"]["report"], first["job"]["report"])
        self.assertEqual(restored["job"]["receipt"]["decision"], "decline")
        self.assertIsNone(restored["job"]["receipt"]["simulation"])
        self.ui("#reset").click()
        self.ui("#confirmEnd").click()
        expect(self.ui("#reset")).to_have_text("New session")
        expect(self.ui("#result")).to_be_hidden()
        expect(self.ui("#download")).to_be_hidden()
        expect(self.ui("#ranks")).to_be_empty()
        self.assertTrue(self.page.evaluate("k => sessionStorage.getItem(k) === null", STORAGE))

    def test_timeout_is_visible_and_recovery_is_possible(self) -> None:
        with patch("incidentpilot.agent.tools.retrieve", side_effect=TimeoutError):
            self.page.goto(self.origin)
            expect(self.ui("#outcome")).to_have_text("Partial investigation")
            expect(self.ui("#audit")).to_contain_text("timeout")
            expect(self.ui("#review")).to_be_hidden()
            self.capture("partial")
        self.ui("#submit").click()
        expect(self.ui("#review")).to_be_visible()
        expect(self.ui("#audit")).not_to_contain_text("timeout")

    def test_damaged_or_disabled_tab_storage(self) -> None:
        self.start()
        self.page.evaluate("k => sessionStorage.setItem(k, '{invalid')", STORAGE)
        self.page.reload()
        expect(self.ui("#lead")).to_have_text("Suspected database issue")
        self.page.add_init_script(
            "Object.defineProperty(window,'sessionStorage',{get() {throw new Error('blocked')}})"
        )
        self.page.goto(self.origin)
        expect(self.ui("#storageNotice")).to_be_visible()
        expect(self.ui("#lead")).to_have_text("Suspected database issue")
        self.ui("#reset").click()
        self.ui("#confirmEnd").click()
        expect(self.ui("#reset")).to_have_text("New session")


if __name__ == "__main__":
    unittest.main()
