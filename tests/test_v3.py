import asyncio
import os
import subprocess
import unittest
from unittest.mock import patch

from autoweb import (AsyncBrowser, AutoWebError, Browser, migrate, prepare_rows, render_report)


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = subprocess.Popen(["node", "tests/server.mjs"], stdout=subprocess.PIPE, text=True)
        cls.url = cls.server.stdout.readline().strip()
        cls.opts = dict(browser=os.environ.get("AUTOWEB_BROWSER", "edge" if os.name == "nt" else "chromium"),
                        headless=True, profile=None, origins=[cls.url], timeout=5000)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.server.stdout.close()

    def flow(self, *steps):
        return dict(version=2, url=self.url, steps=list(steps))

    def test_data_mapping(self):
        data = prepare_rows([{"id": "01", "amount": "3"}], transform={"amount": "number"},
                            columns={"id": "ID", "amount": "Qty"}, expected_rows=1)
        self.assertEqual(data, [{"ID": "01", "Qty": 3}])
        with self.assertRaises(AutoWebError):
            prepare_rows([{"id": 2**53}])

    def test_migrate_and_execute(self):
        flow = dict(version=1, url=self.url, steps=[dict(action="text", css="#go")])
        upgraded = migrate(flow)
        self.assertEqual(flow["version"], 1)
        self.assertEqual(upgraded["version"], 2)
        with Browser(**self.opts) as browser:
            self.assertEqual(browser.run_workflow(flow)["total"], 2)
            self.assertEqual(browser.run_workflow(upgraded)["total"], 2)

    def test_approvals_and_reports(self):
        flow = self.flow(dict(action="fill", css="#name", variable="person", approval="edit"),
                         dict(action="click", css="#go", expect="Saved", approval="submit"))
        with Browser(**self.opts, strict=True, approvals={self.url: ["edit", "submit"]}) as browser:
            result = browser.run_workflow(flow, inputs={"person": "private-value"}, network=True)
            self.assertEqual(result["failed"], 0)
            self.assertNotIn("private-value", str(result))
            self.assertTrue(result["network"])
            html = render_report(result)
            self.assertIn("Local".lower(), html.lower())
            self.assertNotIn(self.url, html)
            self.assertNotIn("private-value", html)

    def test_generated_python_executes(self):
        flow = self.flow(dict(action="fill", css="#name", variable="sample"))
        with Browser(**self.opts) as browser:
            page = browser.new_page()
            script = page.generate(flow, browser=self.opts["browser"])
            script = script.replace("with Browser(", "with Browser(profile=None, headless=True, browser=")
        scope = {}
        with patch.dict(os.environ, AW_sample="Demo"):
            exec(script, scope)
        self.assertEqual(scope["result"]["total"], 2)

    def test_loop_variables_do_not_cross_records(self):
        flow = self.flow(dict(action="each"), dict(action="if", variable="row.first", equals=True),
                         dict(action="set", value="one", **{"as": "local"}), dict(action="end"),
                         dict(action="emit", fields={"value": "local"}), dict(action="end"))
        with Browser(**self.opts) as browser:
            with self.assertRaises(AutoWebError) as error:
                browser.run_workflow(flow, rows=[{"first": True}, {"first": False}])
            self.assertEqual(error.exception.code, "Variable")

    async def test_async_loop_and_report(self):
        flow = self.flow(dict(action="each"), dict(action="emit", fields={"ID": "row.id"}), dict(action="end"))
        async with AsyncBrowser(**self.opts) as browser:
            result = await browser.run_workflow(flow, rows=[{"id": "001"}, {"id": "002"}])
            self.assertEqual(result["rows"], [{"ID": "001"}, {"ID": "002"}])
            self.assertEqual(result["total"], 6)

    async def test_async_cancel_closes_owned_tabs(self):
        async with AsyncBrowser(**self.opts) as browser:
            before = len(await browser.pages())
            flow = self.flow(dict(action="wait", css="#absent"))
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(browser.run_workflow(flow), timeout=0.45)
            self.assertEqual(len(await browser.pages()), before)

    async def test_network_and_extended_recording(self):
        async with AsyncBrowser(**self.opts) as browser:
            p, q = await browser.new_page(), await browser.new_page()
            await p.goto(self.url)
            await q.goto(self.url)
            await p.inspect_network()
            await p.record(extended=True)
            await p.label("Name").fill("private-value")
            await p.locator("#go").click(expect="Saved")
            history = await p.network_history()
            self.assertNotIn("val=test", str(history))
            self.assertTrue(history)
            recorder = await p.switch_recording(q)
            await q.locator("#name").press("Control+a")
            flow = await recorder.stop()
            self.assertNotIn("private-value", str(flow))
            self.assertEqual([s["action"] for s in flow["steps"]], ["fill", "click", "tab", "press"])
