import os
import subprocess
import unittest
from autoweb import AsyncBrowser, AutoWebError, Browser


class BrowserTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(["node", "tests/server.mjs"], stdout=subprocess.PIPE, text=True)
        cls.url = cls.server.stdout.readline().strip()
        cls.opts = dict(browser=os.environ.get("AUTOWEB_BROWSER", "edge" if os.name == "nt" else "chromium"),
                        profile=None, headless=True, origins=[cls.url], timeout=5000)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.server.stdout.close()

    def test_sync(self):
        with Browser(**self.opts) as browser:
            p = browser.new_page()
            p.goto(self.url)
            p.label("Name").fill("Ada €")
            self.assertEqual(p.locator("#name").value(), "Ada €")
            r = p.wait_for_response("/api", trigger=p.role("button", name="Save"))
            self.assertEqual(r["status"], 200)
            p.wait_for("output b")
            self.assertEqual(p.table("table").rows(), [{"Key": "A", "Value": "1"}])
            with self.assertRaises(AutoWebError) as e:
                p.wait_for("#missing", 150)
            self.assertEqual(e.exception.code, "Timeout")
            self.assertEqual(browser.run([1, 2], lambda tab, x, i: x * 2),
                             [{"ok": True, "value": 2}, {"ok": True, "value": 4}])

    def test_collect_visible_rows_after_load(self):
        with Browser(**self.opts) as browser:
            page = browser.new_page()
            page.goto(self.url + "/filtered")
            self.assertEqual(page.table("table").collect(page.locator("#more")), [{"ID": "0001"}])

    async def test_missing_input_leaves_field_unchanged(self):
        async with AsyncBrowser(**self.opts) as browser:
            page = await browser.new_page()
            await page.goto(self.url)
            field = page.label("Name")
            await field.fill("Original")
            for bad in [None, {"name": "A"}, ["A"]]:
                with self.subTest(value=bad):
                    with self.assertRaises(AutoWebError) as error:
                        await field.fill(bad)
                    self.assertEqual(error.exception.code, "Data")
                    self.assertEqual(await field.value(), "Original")

    async def test_async(self):
        async with AsyncBrowser(**self.opts) as browser:
            p = await browser.new_page()
            await p.goto(self.url)
            self.assertEqual(await p.title(), "AutoWeb fixture")
            await p.test_id("save").click()
            await p.wait_for("output b")
            self.assertEqual(await p.locator("b").text(), "Saved")

            async def job(page, item, index):
                await page.goto(self.url)
                return await page.title()

            results = await browser.run([1, 2], job)
            self.assertEqual([r["value"] for r in results], ["AutoWeb fixture"] * 2)
