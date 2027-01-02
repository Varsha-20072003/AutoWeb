"""Smoke the installed dashboard with a real loopback browser and a temporary workspace."""
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest

from autoweb import Browser,read_data
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import studio
from autoweb.jobs.store import Store, digest


class Dashboard(unittest.TestCase):
    def test_report_rehearse_edit_and_approve(self):
        with tempfile.TemporaryDirectory() as folder:
            runner = Runner(Store(folder))
            server = studio(runner,"sample")
            url = f"http://127.0.0.1:{server.server_port}"
            threads = [threading.Thread(target=fn,daemon=True) for fn in (runner.loop,server.serve_forever)]
            for t in threads:
                t.start()
            try:
                browser = os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
                with Browser(browser,headless=True,profile=None,origins=[url],timeout=10000) as app:
                    page=app.new_page()
                    page.goto(url+"/#sample")
                    page.wait_for("[data-cmd=demo]")
                    page.reload()
                    page.locator("[data-cmd=demo]").click()
                    page.wait_for(".badge.done")
                    row=runner.store.state()["runs"][0]
                    self.assertEqual(read_data(row["output"],sheet="Data")[1]["total"],"12")
                    page.locator("nav [data-id=Automations]").click()
                    page.locator("[data-cmd=edit]").click()
                    page.locator(".row [data-cmd=plan]").click()
                    page.wait_for("dialog[open]")
                    page.locator("[data-cmd=close]").click()
                    page.locator("[data-path=name]").fill("Updated report")
                    page.locator(".row [data-cmd=save]").click()
                    page.locator("[data-cmd=commit][data-id=on]").click()
                    page.wait_for("[data-cmd=edit][data-id=first-report]")
                    self.assertEqual(runner.store.job("first-report")["name"],"Updated report")
                    page.locator("[data-cmd=new]").click()
                    page.locator("[data-cmd=blank]").click()
                    page.locator("[data-path=name]").fill("New report")
                    page.locator("nav [data-id=Activity]").click()
                    page.wait_for("[data-cmd=discard]")
                    page.locator("dialog .bar [data-cmd=close]").click()
                    self.assertEqual(page.locator("[data-path=name]").value(),"New report")
                    page.locator('[data-path="trigger.kind"]').select("weekdays")
                    page.locator("[data-day='5']").click()
                    self.assertEqual(page.locator("[data-day]:checked").count(),6)
                    page.locator('[data-path="trigger.kind"]').select("manual")
                    page.locator("[data-id=sample]").click()
                    page.locator(".row [data-cmd=save]").click()
                    page.locator("[data-cmd=commit][data-id=on]").click()
                    page.wait_for("[data-cmd=edit][data-id=new-report]")
                    self.assertEqual(len(runner.store.state()["runs"]),1)
                    page.locator("nav [data-id=Create]").click()
                    page.locator("nav [data-id=Templates]").click()
                    page.locator("[data-id=copilot-python-assistant]").click()
                    page.locator(".row [data-cmd=save]").click()
                    page.locator("[data-cmd=commit][data-id=on]").click()
                    page.wait_for("[data-cmd=edit][data-id=copilot-python-assistant]")
                    (Path(folder)/"Inbox"/"demo.py").write_text("print('local-only')",encoding="utf-8")
                    page.locator("nav [data-id=Activity]").click()
                    page.locator("nav [data-id=Approvals]").click()
                    page.wait_for("[data-cmd=inspect]",timeout=20000)
                    page.locator("[data-cmd=inspect]").click()
                    page.wait_until({"text":"local-only"})
                    page.locator("[data-id=once]").click()
                    page.locator("nav [data-id=History]").click()
                    for _ in range(80):
                        if page.locator(".badge.done").count()==2:
                            break
                        time.sleep(.2)
                    self.assertEqual(page.locator(".badge.done").count(),2)
                    page.locator("#historySearch").fill("updated")
                    self.assertEqual(page.locator("#runList .badge.done").count(),1)
                    page.locator("nav [data-id=Create]").click()
                    page.locator("nav [data-id=Record]").click()
                    page.wait_for("[data-cmd=record-start]:disabled")
                    page.wait_for("[data-cmd=record-open]:enabled")
            finally:
                runner.command("exit")
                server.shutdown()
                server.server_close()
                for t in threads:
                    t.join(5)


    def test_approved_web_delivery_against_local_composer(self):
        from http.server import HTTPServer,BaseHTTPRequestHandler
        from autoweb.jobs.actions import deliver

        class Composer(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type","text/html")
                self.end_headers()
                self.wfile.write(b"""<!doctype html>
                <p id="account">sample</p><input id="file" type="file">
                <textarea id="message"></textarea><button id="send">Send</button>
                <script>
                const field=document.querySelector('#file');
                field.onchange=()=>{
                  const name=document.createElement('span');
                  name.id='attachment';name.textContent=field.files[0].name;
                  document.body.append(name);
                };
                document.querySelector('#message').oninput=()=>{
                  if(location.pathname.endsWith('/switch'))document.querySelector('#account').textContent='changed';
                };
                document.querySelector('#send').onclick=()=>{
                  const row=document.createElement('p');
                  row.className='receipt';row.textContent=document.querySelector('#message').value;
                  document.body.append(row);
                };
                </script>""")
        server=HTTPServer(("127.0.0.1",0),Composer)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin=f"http://127.0.0.1:{server.server_port}"
        config=dict(url=origin+"/conversation/test",account="sample",accountSelector="#account",
                    fileSelector="#file",messageSelector="#message",attachmentSelector="#attachment",
                    sendSelector="#send",receiptSelector=".receipt",message="Synthetic fixture")
        browser=os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"example.csv"
            file.write_text("demo\n1\n")
            with Browser(browser,headless=True,profile=None,origins=[origin],strict=True,
                         approvals={origin:["deliver"]},upload_dir=folder,timeout=5000) as app:
                page=app.new_page()
                page.goto(config["url"])
                with self.assertRaises(ValueError):
                    deliver(page,dict(config,account="another"),file)
                self.assertEqual(page.locator("#attachment").count(),0)
                original=digest(file)
                file.write_text("demo\n2\n")
                with self.assertRaisesRegex(ValueError,"changed before upload"):
                    deliver(page,config,file,original)
                self.assertEqual(page.locator("#attachment").count(),0)
                deliver(page,config,file,digest(file))
                self.assertEqual(page.locator(".receipt").text(),config["message"])
                with self.assertRaises(ValueError):
                    deliver(page,config,file)
                self.assertEqual(page.locator(".receipt").count(),1)
                switched=dict(config,url=origin+"/conversation/switch")
                page.goto(switched["url"])
                with self.assertRaisesRegex(ValueError,"signed-in work account"):
                    deliver(page,switched,file)
                self.assertEqual(page.locator(".receipt").count(),0)

    def test_guided_setup_preview_and_activate(self):
        with tempfile.TemporaryDirectory() as folder:
            runner=Runner(Store(folder))
            server=studio(runner,"guide")
            url=f"http://127.0.0.1:{server.server_port}"
            threads=[threading.Thread(target=fn,daemon=True) for fn in (runner.loop,server.serve_forever)]
            for t in threads:
                t.start()
            try:
                browser=os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
                with Browser(browser,headless=True,profile=None,origins=[url],timeout=8000) as app:
                    page=app.new_page()
                    page.goto(url+"/#guide")
                    def click(selector):
                        page.locator(selector).click()
                    click("[data-cmd=aw-guide]")
                    click("dialog [data-cmd=aw-goal][data-id='6']")
                    click("[data-cmd=aw-create]")
                    click(".row [data-cmd=save]")
                    click("[data-cmd=commit][data-id=off]")
                    click("[data-cmd=aw-test]")
                    click("[data-cmd=aw-confirmTest]")
                    click("nav [data-id=Reports]")
                    click("[data-cmd=aw-report]")
                    page.wait_until({"text":"North"})
                    click("dialog [data-cmd=close]")
                    click("nav [data-id=Automations]")
                    click("[data-cmd=enable]")
                    page.wait_for("[data-cmd=queue]")
                    self.assertTrue(runner.store.state()["jobs"][0]["enabled"])
            finally:
                runner.closing.set()
                runner.wake.set()
                server.shutdown()
                server.server_close()
                for t in threads:
                    t.join(3)
