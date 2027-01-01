"""Release candidate integration and negative tests. Use only local synthetic fixtures."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from autoweb import Browser, Job
from autoweb.jobs import chat, copilot, returns
from autoweb.jobs.actions import execute
from autoweb.jobs.model import encode, validate, fingerprint, VERSION
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import Studio, studio
from autoweb.jobs.store import Store
from autoweb.tools.rows import iter_data


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root)
        with patch("autoweb.jobs.runner.capabilities",return_value={"browsers":[],"windows":False}):
            self.r = Runner(self.store)
        self.addCleanup(self.r.command,"exit")
        self.studio = Studio(self.r)
        self.c = self.r.copilot

    def register(self,source=None,columns=None):
        job = Job("Report",source=source).step("read" if source else "sample").step("export",name="out.csv")
        self.store.save(job.spec)
        self.c.dispatch(dict(op="register",alias="report",id="report",columns=columns))
        return job

    def request(self):
        s = self.c.start(dict(tasks=["report"]))
        self.c.accept(encode(copilot.envelope(s["request"],1,s["tasks"]["report"])))
        return self.c.status()["rid"]

    def run_job(self,job):
        self.store.save(job.spec)
        rid = self.store.queue(job.spec["id"])
        self.assertEqual(self.store.claim(),rid)
        execute(self.store,rid)
        return self.store.get(rid)

    def browser_name(self):
        return os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")

    def test_projection_is_scoped_and_tamper_evident(self):
        self.register(columns="region")
        with self.assertRaises(ValueError):
            self.c.start(dict(tasks=["report"],files=["report"]))
        rid = self.request()
        execute(self.store,self.store.claim())
        dest = self.root/"limited.csv"
        scope = self.c.status()["sharing"]["report"]
        returns.prepare(self.store,rid,scope,dest)
        self.assertEqual(list(iter_data(dest)),[dict(region=r) for r in ("North","South","North")])
        for bad in (dict(scope,maximum=1),dict(scope,columns=["missing"])):
            with self.assertRaises(ValueError):
                returns.prepare(self.store,rid,bad,dest)
        Path(self.store.get(rid)["output"]).write_text("region\nwest\n")
        with self.assertRaisesRegex(ValueError,"changed"):
            returns.prepare(self.store,rid,scope,dest)

    def test_cancel_during_digest_and_no_retry_escape(self):
        path = self.root/"data.csv"
        path.write_text("region\nwest\n")
        self.register(path)
        with patch("autoweb.jobs.copilot.digest",side_effect=lambda p:self.c.stop()):
            with self.assertRaisesRegex(ValueError,"session changed"):
                self.request()
        self.assertFalse(self.store.state()["runs"])
        rid = self.request()
        self.c.stop()
        with self.assertRaisesRegex(ValueError,"fresh Copilot"):
            self.store.retry(rid)

    def test_synthetic_attachment_and_destination(self):
        class Local(BaseHTTPRequestHandler):
            def log_message(self,*_):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type","text/html")
                self.end_headers()
                self.wfile.write(f"""<p id="identity">Demo</p><p id="conversation">Private</p>
                    <div id="human">{chat.SAMPLE}</div><p id="assistant">{chat.ANSWER}</p>
                    <p id="complete">Done</p><input type="file" id="file">
                    <textarea id="composer"></textarea><button id="send">Send</button>""".encode()+b"""
                    <script>
                    file.onchange=()=>{
                      const row=document.createElement('p');
                      row.id='attachment';row.textContent=file.files[0].name;
                      document.body.append(row);
                    };
                    send.onclick=()=>{
                      human.textContent=composer.value;composer.value='';
                      attachment.id='sentFile';
                    };
                    </script>""")
        server = ThreadingHTTPServer(("127.0.0.1",0),Local)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        config = dict(url=f"http://127.0.0.1:{server.server_port}/private",account="Demo",thread="Private",
                      controls={k:"#"+k for k in (*chat.FIELDS,"file","sentFile")},connector="web",private=True)
        self.c.dispatch(dict(op="configure",connector="web",config=config))
        channel = chat.Web(config,browser=self.browser_name(),headless=True)
        self.addCleanup(channel.close)
        before = channel.read()
        with self.assertRaises(ValueError):
            returns.send_file(channel,"no",before,lambda:False)
        self.assertFalse(list(channel.outbox.iterdir()))
        sent = returns.send_file(channel,"example",before,lambda:True)
        self.assertEqual(channel.read()["human"],"example")
        self.assertTrue(channel.file_receipt(sent))
        self.assertFalse(channel.file_receipt("older.csv"))
        self.assertFalse(list(channel.outbox.iterdir()))
        self.store.setting("chatReceipt-web",dict(pin=fingerprint([VERSION,config]),at=time.time(),file=True))
        self.assertTrue(self.c.status()["fileTested"])
        self.c.dispatch(dict(op="disconnect",connector="web"))
        self.assertFalse(self.c.status()["fileTested"])

    def test_disk_match_modes_and_input_sealing(self):
        src, ref = self.root/"new.csv",self.root/"old.csv"
        src.write_text("id,name\n001,Alpha\n002,Beta\n003,Gamma\n")
        ref.write_text("id,name\n001,Alpha\n002,b\n005,Epsilon\n")
        for mode,n in (("left",3),("inner",2),("missing",1),("changes",3)):
            job = Job(mode,source=src).match(ref,"id","out.csv",mode)
            run = self.run_job(job)
            self.assertEqual(run["status"],"done",run["message"])
            rows = list(iter_data(run["output"]))
            self.assertEqual(len(rows),n)
            if mode=="changes":
                self.assertEqual([x["change"] for x in rows],["changed","added","removed"])
            if mode=="left":
                self.assertEqual(rows[-1]["match.name"],"")
                self.assertEqual(rows[0]["id"],"001")
        rid = self.store.queue("left")
        ref.write_text("id,name\n001,Beta\n")
        self.assertEqual(self.store.claim(),rid)
        with self.assertRaisesRegex(ValueError,"secondary input changed"):
            execute(self.store,rid)
        self.store.finish(rid,"failed")
        with self.assertRaisesRegex(ValueError,"Secondary inputs changed"):
            self.store.retry(rid)

    def test_combined_folder_snapshot(self):
        folder = self.root/"group"
        folder.mkdir()
        (folder/"one.csv").write_text("id\n1\n")
        job = Job("Combine").step("combine",folder=str(folder),pattern="*.csv").step("export",name="out.csv")
        self.store.save(job.spec)
        rid = self.store.queue("combine")
        (folder/"two.csv").write_text("id\n2\n")
        self.store.claim()
        with self.assertRaisesRegex(ValueError,"input list changed"):
            execute(self.store,rid)

    def test_match_policy_rejects_duplicates_and_xlsx_mismatch(self):
        path = self.root/"input.csv"
        path.write_text("id\n001\n001\n")
        for job in (Job("One",source=path).match(path,"id","out.csv"),
                    Job("Two",source=path).step("stream",key="id",name="out.xlsx"),
                    Job("Three",source=path).step("stream",expected=1,name="out.xlsx")):
            run = self.run_job(job)
            self.assertEqual(run["status"],"failed")
            self.assertFalse(list(Path(run["output"]).glob("out.*")))

    def test_create_barriers_are_distinct(self):
        from tools.sql_script import parse_script,schedule
        group = "-- autoweb:parallel start\nSELECT 1;\nSELECT 2;\n-- autoweb:parallel end\n"
        create = "CREATE TABLE demo.temp.one AS SELECT 3;\n"
        text = create+group+create
        with self.assertRaisesRegex(ValueError,"distinct"):
            schedule(text,parse_script(text),2,True)
        text = create+group+create.replace("one","two")
        self.assertEqual(schedule(text,parse_script(text),2,True),{2:2,3:2})

    def test_nested_branches_and_false_side(self):
        job = (Job("Branches").step("sample").if_rows(4).step("delay",seconds=100)
               .otherwise().if_rows(3).step("export",name="yes.csv")
               .otherwise().step("export",name="no.csv").end_if().end_if())
        with patch("autoweb.jobs.actions.time.sleep") as timer:
            run = self.run_job(job)
            timer.assert_not_called()
        self.assertEqual(run["status"],"done")
        self.assertEqual(Path(run["output"]).name,"yes.csv")
        self.assertFalse(Path(run["output"]).with_name("no.csv").exists())
        for broken in (Job("A").if_rows(),Job("B").otherwise(),
                       Job("C").if_rows().step("sample").otherwise().end_if(),
                       Job("D").step("guard",minimum=2,skip=1).if_rows().step("sample").end_if()):
            with self.assertRaises(ValueError):
                validate(broken.spec)

    def test_drafts_have_no_execute_grant_and_ignore_late_updates(self):
        save = self.studio.library.dispatch
        token = "f"*32
        job = Job("draft").step("sample").spec
        request = dict(op="draft",job=job,id=token,sequence=2)
        self.assertTrue(save(request))
        self.assertFalse(save(dict(request,sequence=1)))
        self.assertEqual(save(dict(op="openDraft",id=token))["job"],job)
        self.assertEqual(self.store.state()["jobs"],[])
        save(dict(op="deleteDraft",id=token))
        self.assertFalse(save(dict(request,sequence=3)))
        self.assertEqual(self.studio.library.state()["drafts"],[])
        with self.assertRaises(ValueError):
            save(dict(op="place",kind="url",id="portal",value="https://example.invalid/?secret=test"))

    def test_real_studio_recovery_favorites_and_locations(self):
        self.register()
        src = self.root/"example.csv"
        src.write_text("id\n1\n")
        self.studio.library.dispatch(dict(op="place",kind="file",id="example",value=str(src)))
        server = studio(self.r,"example")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:"+str(server.server_port)
        with Browser(self.browser_name(),headless=True,profile=None,origins=[url],timeout=7000) as app:
            page = app.new_page()
            page.goto(url+"/#example")
            click = lambda css: page.locator(css).click()
            click("nav [data-id=Automations]")
            click("[data-cmd=lib-favorite]")
            page.wait_until({"text":"Unpin"})
            click("[data-cmd=edit]")
            page.locator('[data-place=source]').select("example")
            self.assertEqual(page.locator('[data-path=source]').value(),str(src))
            click("[data-id=if_rows]")
            click("[data-id=sample]")
            click("[data-id=end_if]")
            click("nav [data-id=Home]")
            click("[data-cmd=leaveDraft]")
            page.wait_for("[data-cmd=lib-openDraft]")
            self.assertEqual(page.locator("[data-cmd=queue]").count(),1)
            self.store.save(Job("Report").step("sample").spec)
            click("nav [data-id=Library]")
            page.wait_for("[data-cmd=lib-openDraft]")
            click("[data-cmd=lib-openDraft]")
            page.wait_for("[data-path=name]")
            self.assertEqual(page.locator("[data-path=id]").value(),"")
            self.assertEqual(page.locator("[data-step]").count(),5)
            self.assertEqual(self.store.state()["runs"],[])
