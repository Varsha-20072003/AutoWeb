"""Synthetic local workflows. No work portal, real Copilot or external API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from autoweb import CopilotSession, Job
from autoweb.jobs import chat, copilot
from autoweb.jobs.actions import execute
from autoweb.jobs.capacity import capacity, resources, available
from autoweb.jobs.model import encode, validate
from autoweb.jobs.runner import Runner
from autoweb.jobs.server import Studio, studio
from autoweb.jobs.store import Store
from autoweb.tools.sheets import read_sheet, stream_workbook


def response(state, alias):
    return encode(copilot.envelope(state["request"],state["round"],state["tasks"][alias]))


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.root = self.store.root
        with patch("autoweb.jobs.runner.capabilities",return_value={"browsers":[],"windows":False}):
            self.runner = Runner(self.store)
        self.addCleanup(self.runner.command,"exit")
        self.api = Studio(self.runner)
        self.c = self.runner.copilot
        self.record("sample")

    def record(self,alias,job=None,source=""):
        job = (job or Job(alias).step("sample").export_excel("result.xlsx")).spec
        self.store.save(job)
        self.c.dispatch(dict(op="register",alias=alias,id=job["id"],source=source))

    def start(self,*tasks,**options):
        return self.c.start(dict(tasks=list(tasks or ["sample"]),**options))

    def finish(self):
        rid = self.store.claim()
        self.assertTrue(rid)
        execute(self.store,rid)
        self.assertEqual(self.store.get(rid)["status"],"done")
        return self.c.status()

    def test_exact_workflows_limit_replay_and_approval(self):
        for i in range(6):
            self.record("task"+str(i))
        tasks = ["task"+str(i) for i in range(6)]
        with self.assertRaises(ValueError):
            self.start(*tasks,maximum=6)
        s = self.start(*tasks,summary=True)
        self.assertNotIn(str(self.root),s["instructions"])
        for i in range(5):
            old = response(s,tasks[i])
            self.c.accept(old)
            with self.assertRaises(ValueError):
                self.c.accept(old)
            s = self.finish()
            self.assertEqual(json.loads(s["packet"])["round"],i+1)
            with self.assertRaises(ValueError):
                self.c.accept(response(s,tasks[i]))
        self.assertEqual(s["phase"],"finished")
        self.assertEqual(len(s["receipts"]),5)
        self.assertIsNone(json.loads(s["packet"])["next"])
        with self.assertRaises(ValueError):
            self.c.accept(response(s,tasks[5]))
        self.assertNotEqual(s["request"],self.start()["request"])

    def test_reject_changed_scope_or_data(self):
        path = self.root/"private.csv"
        path.write_text("id\n001\n")
        self.record("daily",Job("internal",source=str(path)).step("read").export_excel("local.xlsx"))
        s = self.start("daily")
        valid = response(s,"daily")
        self.assertNotIn("private",s["instructions"])
        for bad in (valid+valid,"please run "+valid,valid.replace("daily","sample"),valid.replace('"round":1','"round":true'),
                    valid.replace('"round":1','"round":2,"round":1'),valid.replace(s["request"],"other"),
                    valid.replace("local_only","approved_summary"),valid.replace("run_job","python"),
                    valid.replace("daily","../../folder"),valid.replace("{", '{"args":[],'), "x"*16385,
                    "[]","{}"):
            with self.assertRaises(ValueError):
                self.c.accept(bad)
        path.write_text("id\n002\n")
        with self.assertRaisesRegex(ValueError,"input changed"):
            self.c.accept(valid)
        self.assertEqual(self.store.state()["runs"],[])
        self.c.stop()
        with self.assertRaises(ValueError):
            self.record("execute",Job("Script",source=str(path)).step("python"))
        self.c.dispatch(dict(op="forget",alias="daily"))
        with self.assertRaises(ValueError):
            self.start("daily")

    def test_stop_and_restart(self):
        s = self.start()
        self.c.accept(response(s,"sample"))
        rid = self.c.status()["rid"]
        self.c.stop()
        self.assertEqual(self.store.get(rid)["status"],"cancelled")
        s = self.start()
        self.c.accept(response(s,"sample"))
        self.c.save(phase="sending")
        self.store.recover()
        self.assertEqual(copilot.Assistant(self.runner).state["phase"],"uncertain")
        self.assertIsNone(self.store.claim())

    def test_no_implicit_downstream_work(self):
        self.store.save(Job("follow").trigger("after",job="sample").step("read").spec)
        s = self.start()
        self.c.accept(response(s,"sample"))
        self.assertFalse(self.finish()["packet"])
        self.store.tick()
        self.assertIsNone(self.store.claim())

    def lookup(self, text="account_number\n001\n002\n001\n003\n"):
        path = self.root/"list.csv"
        path.write_text(text)
        job = Job("Test Lookup",source=str(path)).step("lookup",url="https://example.invalid/sqllab/",
            template="SELECT account_number,amount FROM fixture WHERE account_number IN (:accounts);",
            name="report.xlsx",database="test",catalog="test",schema="test",batch=2)
        self.record("balance_lookup",job,"reports/x.csv")
        s = self.start("balance_lookup",summary=True)
        self.assertIn("reports/x.csv",s["instructions"])
        self.assertNotIn("fixture",s["instructions"])
        self.c.accept(response(s,"balance_lookup"))
        self.assertEqual(self.c.status()["phase"],"review")
        rid = self.c.status()["rid"]
        self.store.review(rid,"once",self.store.get(rid)["approval"])
        return rid

    def test_batch_lookup_preserves_duplicates_and_leading_zeros(self):
        rid = self.lookup()
        def lab(path,limit,dest,**options):
            self.assertEqual(limit,1000)
            self.assertTrue(options["each"])
            script = path.read_text()
            self.assertEqual(script.count("'001'"),1)
            self.assertEqual(len(options["expected_steps"]),2)
            files = [dest.with_name(x+".csv") for x in ("a","b")]
            for file, value in zip(files,("001,15","003,=2")):
                file.write_text("account_number,amount\n"+value+"\n")
            return files
        with patch("autoweb.jobs.lookup.run_script",side_effect=lab):
            s = self.finish()
        output = self.store.get(rid)["output"]
        data = read_sheet(output,"Data")
        self.assertEqual([r["account_number"] for r in data],["001","002","001","003"])
        self.assertEqual(data[1]["match_status"],"missing")
        self.assertEqual(data[3]["amount"],"=2")
        self.assertEqual(json.loads(s["packet"])["counts"],dict(rows=4,unique=3,duplicates=1,matched=2,missing=1))
        self.assertNotIn("account_number",s["packet"])
        self.assertFalse(list(Path(output).parent.rglob("*.sql")))

    def test_malformed_input_never_reaches_sql(self):
        rid = self.lookup("account_number\n001\n2' OR 1=1\n")
        self.store.claim()
        with patch("autoweb.jobs.lookup.run_script") as sql:
            execute(self.store,rid)
            sql.assert_not_called()
        self.assertEqual(self.store.get(rid)["status"],"failed")
        self.assertEqual(self.c.status()["phase"],"held")

    def test_wrong_batch_is_held(self):
        rid = self.lookup()
        self.store.claim()
        bad = self.root/"bad.csv"
        bad.write_text("account_number,amount\n003,15\n")
        with patch("autoweb.jobs.lookup.run_script",return_value=[bad,bad]):
            execute(self.store,rid)
        self.assertEqual(self.store.get(rid)["status"],"uncertain")
        self.assertFalse(self.c.status()["packet"])
        self.assertFalse(list(self.root.rglob("*.xlsx")))

    def test_select_only(self):
        self.lookup()
        spec = self.store.job("test-lookup")
        for sql in ("SELECT 1; DELETE FROM x WHERE a IN (:accounts)",
                    "SELECT ':accounts'", "SELECT 1 -- IN (:accounts)",
                    "CREATE TABLE y AS SELECT 1 WHERE 1 IN (:accounts)"):
            spec["steps"][0]["template"] = sql
            with self.assertRaises(ValueError):
                validate(spec)

    def test_stream_split_and_atomicity(self):
        target = self.root/"large.xlsx"
        with patch("autoweb.tools.sheets.SHEET_ROWS",2):
            stream_workbook(target,({"id":str(n),"x":"=2<&"} for n in range(5)))
        self.assertEqual(read_sheet(target,"Data 3"),[{"id":"4","x":"=2<&"}])
        old = target.read_bytes()
        with self.assertRaises(ValueError):
            stream_workbook(target,[{"id":1},{"oops":2}])
        self.assertEqual(target.read_bytes(),old)

    def test_worker_supervision(self):
        ids = []
        for n in ("alpha","beta","gamma"):
            self.store.save(Job(n).step("delay",seconds=2).spec)
            ids.append(self.store.queue(n))
        self.runner.step()
        self.assertEqual(list(self.runner.workers),ids[:2])
        self.api.dispatch("cancelRun",dict(id=ids[0]))
        self.assertEqual(self.store.get(ids[0])["status"],"uncertain")
        self.runner.step()
        self.assertEqual(list(self.runner.workers),ids[1:])
        self.runner.command("stop")
        self.assertFalse(self.runner.workers)

    def test_capacity(self):
        for bad in ({"workers":True},{"workers":9},{"sql":2},{"files":5}):
            with self.assertRaises(ValueError):
                capacity(bad)
        web = lambda name,profile: Job(name).step("monitor",url="https://example.invalid",profile=profile).spec
        held = [resources(web("one","jobs"))]
        self.assertFalse(available(web("two","jobs"),held,capacity()))
        self.assertTrue(available(web("two","jobs-extra"),held,capacity()))
        self.assertFalse(available(Job("Desktop").step("desktop").spec,held,capacity()))
        self.assertFalse(available(Job("one").step("delay").spec,held,capacity()))
        for i in range(3):
            self.store.queue("sample")
        self.assertTrue(self.store.claim(limits=capacity()))
        self.assertIsNone(self.store.claim(limits=capacity()))

    def test_session_api_over_loopback(self):
        token = "a"*48
        server = studio(self.runner,token)
        self.addCleanup(server.server_close)
        t = threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(server.shutdown)
        (self.root/"session.json").write_text(encode(dict(port=server.server_port,token=token)))
        with patch.dict(os.environ,AUTOWEB_HOME=str(self.root)):
            client = CopilotSession(connector="manual",tasks=["sample"])
            self.assertEqual(client.connect()["phase"],"idle")
            s = client.start()
            self.assertEqual(client.submit(response(s,"sample"))["phase"],"queued")
            client.stop()
            self.assertEqual(client.status()["phase"],"stopped")

    def test_two_round_chat_mock_and_no_unverified_send(self):
        class Mock(chat.Chat):
            def __init__(self):
                self.sample = dict(human=chat.SAMPLE,assistant=chat.ANSWER,complete=True,draft="")
                self.sent = []

            def read(self):
                return self.sample.copy()

            def write(self,key,value):
                if key=="composer":
                    self.sample["draft"] = value
                else:
                    self.sent.append(self.sample["draft"])
                    self.sample.update(human=self.sample["draft"],draft="")

        mock = Mock()
        self.record("second")
        config = {"connector":"teams"}
        self.store.setting("chat-teams",config)
        with self.assertRaisesRegex(ValueError,"synthetic return"):
            self.start("sample","second",connector="teams",summary=True)
        self.store.setting("chatReceipt-teams",dict(at=time.time(),pin=copilot.fingerprint([copilot.VERSION,config])))

        def until(phase):
            for _ in range(120):
                state = self.c.status()
                if state["phase"]==phase:
                    return state
                time.sleep(.05)
            self.fail(str(state["phase"]))

        with patch("autoweb.jobs.chat.open_chat",return_value=mock):
            self.start("sample","second",connector="teams",summary=True)
            s = until("waiting")
            mock.sample.update(human="AutoWeb "+s["request"]+" Test workflow",assistant=response(s,"sample"))
            until("queued")
            self.finish()
            s = until("waiting")
            mock.sample.update(assistant=response(s,"second"))
            until("queued")
            mock.sample.update(draft="unsent work")
            self.finish()
            until("uncertain")
            self.assertEqual(len(mock.sent),1)
            self.assertEqual(json.loads(mock.sent[0])["task"],"sample")
            self.assertEqual(mock.sample["draft"],"unsent work")

    def test_headless_chat_fixture(self):
        class Local(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type","text/html")
                self.end_headers()
                self.wfile.write(f"""<div id="identity">demo</div><div id="conversation">synthetic</div>
                    <div id="human">{chat.SAMPLE}</div><div id="assistant">{chat.ANSWER}</div>
                    <div id="complete">Complete</div><textarea id="composer"></textarea>
                    <button id="send" onclick="human.textContent=composer.value;composer.value=''">Send</button>""".encode())
        server = ThreadingHTTPServer(("127.0.0.1",0),Local)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        config = dict(url=f"http://127.0.0.1:{server.server_port}/private",account="demo",thread="synthetic",
                      controls={k:"#"+k for k in chat.FIELDS},connector="web",private=True)
        browser = os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
        channel = chat.Web(config,browser=browser,headless=True)
        self.addCleanup(channel.close)
        self.assertTrue(channel.probe()["ready"])
        snapshot = channel.read()
        with self.assertRaises(ValueError):
            channel.send("hello",snapshot,lambda: False)
        channel.send("receipt",snapshot,lambda: True)
        self.assertEqual(channel.read()["human"],"receipt")
        config["account"] = "unknown"
        with self.assertRaises(ValueError):
            channel.read()

    def test_browser_guide_manual_round(self):
        from autoweb import Browser
        server = studio(self.runner,"sample")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.shutdown)
        url = "http://127.0.0.1:"+str(server.server_port)
        browser = os.environ.get("AUTOWEB_BROWSER","edge" if os.name=="nt" else "chromium")
        with Browser(browser,headless=True,profile=None,origins=[url],timeout=8000) as app:
            page = app.new_page()
            page.goto(url+"/#sample")
            click = lambda css: page.locator(css).click()
            click("nav [data-id=Create]")
            click('nav [data-id=Copilot]')
            click('[data-cmd=cp-start]')
            click('[data-cp-task=sample]')
            click('[data-cmd=cp-begin]')
            page.wait_for('[data-cmd=cp-doc]')
            click('[data-cmd=cp-submit]')
            page.locator('#cpReply').fill(response(self.c.status(),"sample"))
            click('[data-cmd=cp-run]')
            page.wait_for('[data-cmd=inspect]')
            self.assertEqual(self.c.status()["phase"],"queued")
            self.assertEqual(self.finish()["phase"],"finished")
            click('nav [data-id=Settings]')
            click('[data-cmd=limits]')
            page.locator('[data-limit=workers]').fill("3")
            click('[data-cmd=limitSave]')
            page.wait_until({"text":"3 workers"})
            self.assertEqual(self.runner.limits["workers"],3)

    def test_parallel_permissions_and_identity(self):
        from tools import sql_script as script
        site = "https://example.invalid/sqllab/"
        sql = self.root/"test.sql"
        text = "SELECT '-- autoweb:parallel start';\n-- autoweb:parallel start\nSELECT 1;\nSELECT 2;\n-- autoweb:parallel end"
        sql.write_text(text)
        self.assertEqual(script.parallel_groups(text),{2:2,3:2})
        for malformed in (text.rstrip("end"), text.replace("2;","2"), text.replace("start\n","end\n")):
            with self.assertRaises(ValueError):
                script.parallel_groups(malformed)
        with patch.object(script,"CONFIG",self.root/"site.json"),patch.object(script,"_run_export") as export:
            with self.assertRaisesRegex(ValueError,"test-parallel"):
                script.run_script(sql,url=site,each=True,parallel=3)
            export.assert_not_called()
            def pilot(job,path):
                paths = []
                for step in job["steps"]:
                    expected = step["sql"].split("'")[1]
                    dest = path.with_name(str(step["number"])+".csv")
                    dest.write_text("autoweb_probe\n"+expected+"\n")
                    paths.append(dest)
                return paths
            export.side_effect = pilot
            script.test_parallel(site)
            script.verified_width(site,"edge",3)
            for browser,width in (("chrome",3),("edge",4)):
                with self.assertRaises(ValueError):
                    script.verified_width(site,browser,width)
            export.side_effect = None
            script.run_script(sql,url=site,each=True,parallel=3)
            self.assertEqual([s["group"] for s in export.call_args.args[0]["steps"]],[None,2,2])
            export.side_effect = lambda job,path:pilot(job,path)[::-1]
            with self.assertRaisesRegex(ValueError,"wrong editor"):
                script.test_parallel(site)
            with self.assertRaises(ValueError):
                script.verified_width(site,"edge",2)
            sql.write_text(text.replace("SELECT 2","CREATE TABLE x AS SELECT 2"))
            with self.assertRaisesRegex(ValueError,"SELECT-only"):
                script.run_script(sql,url=site,each=True,parallel=3,allow_create=True)

    def test_monthly_boundaries(self):
        from datetime import datetime
        from autoweb.jobs.store import due_time,next_time
        now = datetime(2024,3,2).timestamp()
        for day, prior, upcoming in (
            (31,datetime(2024,2,29,9),datetime(2024,3,31,9)),
            ("last-weekday",datetime(2024,2,29,9),datetime(2024,3,29,9)),
            ("first-weekday",datetime(2024,3,1,9),datetime(2024,4,1,9))):
            job = validate(Job("Monthly").trigger("monthly",day=day,time="09:00").step("sample").spec)
            self.assertEqual(due_time(job["trigger"],now,now),prior.timestamp())
            self.assertEqual(next_time(job["trigger"],now,now),upcoming.timestamp())

    def test_temporary_return_permission_bound_to_configuration(self):
        config = dict(connector="teams",thread="synthetic")
        self.store.setting("chat-teams",config)
        class Pilot(chat.Chat):
            def __init__(self):
                self.s = dict(human=chat.SAMPLE,assistant=chat.ANSWER,complete=True,draft="")
            def read(self):
                return self.s.copy()
            def write(self,key,value):
                if key=="composer":
                    self.s["draft"] = value
                else:
                    self.s.update(human=self.s["draft"],draft="")
        with patch("autoweb.jobs.chat.open_chat",side_effect=lambda _:Pilot()):
            self.assertFalse(copilot.check(self.store,"teams")["receipt"])
            self.assertTrue(copilot.check(self.store,"teams",True)["receipt"])
        self.assertTrue(copilot.verified(self.store,config))
        self.assertFalse(copilot.verified(self.store,dict(config,thread="other")))
        with patch("time.time",return_value=time.time()+8*86400):
            self.assertFalse(copilot.verified(self.store,config))
