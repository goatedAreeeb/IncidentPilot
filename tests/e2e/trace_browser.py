"""Review the measured lab artifact from disk, with networking disabled."""

import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

OUTPUT = Path("artifacts/live").resolve()


class TraceBrowser(unittest.TestCase):
    def setUp(self):
        runner = self.enterContext(sync_playwright())
        browser = runner.chromium.launch(headless=True)
        self.addCleanup(browser.close)
        self.page = browser.new_page(offline=True, viewport={"width": 1320, "height": 998})
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on(
            "request",
            lambda request: (
                self.errors.append(request.url) if not request.url.startswith("file:") else None
            ),
        )
        self.page.goto((OUTPUT / "dashboard.html").as_uri())
        expect(self.page.locator("#list button")).to_have_count(7)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def test_backed_diagnoses_and_keyboard_navigation(self):
        page = self.page
        expect(page.locator("#chart .track")).to_have_count(4)
        expect(page.locator("#sources")).to_contain_text("trace-BLKDL")
        expect(page.locator("#draft")).to_contain_text("Unverified model draft")
        expect(page.locator("#metrics tr")).to_have_count(3)
        page.screenshot(path=OUTPUT / "desktop.png", full_page=True)
        page.get_by_role("button", name="Delayed statement").press("Enter")
        expect(page.locator("#sources")).to_contain_text("trace-SLPDL")
        expect(page.locator("#sources")).to_contain_text("pg-57014")
        page.get_by_text("Trace and agent history").click()
        expect(page.locator("#history")).to_contain_text("inspect_delay")
        page.get_by_role("button", name="Recovery").click()
        expect(page.locator("#sources")).to_be_empty()
        expect(page.locator("#draft")).to_be_empty()
        expect(page.locator("#history")).not_to_contain_text("inspect_delay")

    def test_incomplete_traces_on_phone(self):
        page = self.page
        page.set_viewport_size({"width": 360, "height": 800})
        page.get_by_role("button", name="Missing samples").click()
        expect(page.locator("#chart .track")).to_have_count(0)
        expect(page.locator("#sources")).to_be_empty()
        page.get_by_role("button", name="Caller timeout").click()
        expect(page.locator("#chart .track")).to_have_count(2)
        expect(page.locator("#sources")).to_contain_text("trace-UP504")
        expect(page.locator("#case")).not_to_contain_text("SQLSTATE")
        expect(page.locator("#draft")).to_be_empty()
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        page.screenshot(path=OUTPUT / "mobile.png", full_page=True)


if __name__ == "__main__":
    unittest.main()
