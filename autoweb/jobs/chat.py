"""Explicitly calibrated private conversation adapters. Never guess a recipient."""
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from . import desktop as ui
from .model import require, web_url

FIELDS = ("identity","conversation","human","assistant","complete","composer","send","attachment")
SAMPLE = "AutoWeb check A. Reply with exactly AutoWeb check B"
ANSWER = "AutoWeb check B"
BLOCKED = "Verify the private chat, account, controls and empty draft locally."
PROCESSES = ("ms-teams.exe", "teams.exe")


def validate_map(config):
    kind = config.get("connector")
    allowed = {"connector","account","thread","private","controls"} | ({"title","app"} if kind=="teams" else {"url"})
    require(set(config)==allowed,"Only use the fields in the local connector guide.")
    controls = config.get("controls")
    required = set(FIELDS)
    if kind=="web" and isinstance(controls,dict) and "file" in controls:
        required.update(("file","sentFile"))
    require(kind in ("teams","web") and isinstance(controls,dict) and set(controls)==required
            and all(isinstance(x,str) and x.strip() and len(x)<=512 for x in controls.values())
            and len(set(controls.values()))==len(required), "Map distinct controls. For web file return include both file and sentFile.")
    require(all(isinstance(config.get(k),str) and config[k].strip() for k in ("account","thread"))
            and config.get("private") is True, "Confirm a private Copilot chat and pin the exact account and conversation.")
    if kind=="teams":
        require(isinstance(config.get("title"),str) and config["title"].strip()
                and Path(config["app"]).name.casefold() in PROCESSES and Path(config["app"]).is_absolute(),
                "Choose an exact Teams pop-out title and executable.")
    else:
        url = config["url"]
        origin = web_url(url)
        require(urlsplit(url).path.strip("/") and not urlsplit(url).fragment and
                (origin.startswith("https://") or origin.startswith("http://127.0.0.1")),
                "Pin the exact approved conversation URL.")


def discover():
    """Report booleans only. Inspect names for two fixed synthetic markers and nothing else."""
    result = dict(windows=os.name=="nt", window=False, human=False, assistant=False,
                  composer=False, send=False, complete=False, attachment=False,
                  receipt=False, ready=False)
    if not result["windows"] or not ui.unlocked():
        return result
    matches = [w for w in ui.windows() if Path(w["app"]).name.casefold() in PROCESSES
               and "copilot" in w["title"].casefold()]
    if len(matches)!=1:
        return result
    result["window"] = True
    with ui.automation() as (api,keep):
        for el in elements(api,keep,matches[0]["hwnd"]):
            if not ui.safe_element(el):
                continue
            label = ui.name(el,23).strip()
            kind = ui.output(el,21,kind=ui.I).value
            result["human"] |= label==SAMPLE
            result["assistant"] |= label==ANSWER
            result["composer"] |= kind==50004
            result["send"] |= kind==50000 and label.casefold() in ("send","send message")
            result["attachment"] |= kind==50000 and label.casefold() in ("attach","attach file","attach files")
    # A plausible button or matching label is never a verified control map.
    return result


def elements(api, keep, hwnd):
    root = keep(ui.output(api,6,ui.w.HWND(hwnd)))
    condition = keep(ui.output(api,21))
    array = keep(ui.output(root,6,ui.I(4),condition))
    count = ui.output(array,3,kind=ui.I).value
    require(0<count<=5000,BLOCKED)
    for i in range(count):
        yield keep(ui.output(array,4,ui.I(i)))


class Chat:
    def __init__(self,config):
        validate_map(config)
        self.config = config
        self.controls = config["controls"]

    def close(self):
        pass

    def probe(self):
        snap = self.read()
        require(snap["human"]==SAMPLE and snap["assistant"]==ANSWER and snap["complete"]
                and not snap["draft"], "Run the two-message synthetic check in the selected private conversation.")
        return dict(ready=True, human=True, assistant=True, complete=True, emptyDraft=True,
                    window=True, send=True, receipt=False, attachmentsAllowed=False)

    def send(self, message, expected, current):
        """No retry, even after a failed readback. Stop/lock must prevent dispatch."""
        before = self.read()
        require(before==expected and not before["draft"] and before["complete"] and current(),BLOCKED)
        self.write("composer",message)
        require(self.read()==dict(before,draft=message) and current(),BLOCKED)
        self.write("send",None)


class Teams(Chat):
    def __init__(self,config):
        super().__init__(config)
        matches = ui.match(ui.windows(),config)
        require(len(matches)==1,BLOCKED)
        self.hwnd = matches[0]["hwnd"]

    def verify(self):
        require(ui.unlocked() and ui.match([ui.info(self.hwnd)],self.config), BLOCKED)

    def read(self):
        self.verify()
        with ui.automation() as (api,keep):
            found = {}
            mapping = {v:k for k,v in self.controls.items()}
            for el in elements(api,keep,self.hwnd):
                key = mapping.get(ui.name(el,29))
                if not key:
                    continue
                require(key!="attachment" and key not in found, BLOCKED)
                if key!="send":
                    require(ui.safe_element(el),BLOCKED)
                if key=="composer":
                    iid = ui.guid("a94cd8b1-0844-4cd6-9d2d-640537ab39e9")
                    pattern = keep(ui.output(el,14,ui.I(10002),ui.c.pointer(iid)))
                    found[key] = ui.name(pattern,4)
                elif key=="send":
                    iid = ui.guid("fb377fbe-8ea6-46d5-9c73-6499642d3059")
                    keep(ui.output(el,14,ui.I(10000),ui.c.pointer(iid)))
                    found[key] = True
                else:
                    found[key] = ui.name(el,23).strip()
        self.verify()
        require(found.get("identity")==self.config["account"] and found.get("conversation")==self.config["thread"]
                and all(k in found for k in ("human","assistant","composer","send")),BLOCKED)
        return dict(human=found["human"],assistant=found["assistant"],
                    complete="complete" in found,draft=found["composer"])

    def write(self,key,value):
        self.verify()
        ui.control(self.hwnd,"#"+self.controls[key],"invoke" if value is None else "fill",value)


class Web(Chat):
    def __init__(self,config, *, browser="edge", headless=False):
        super().__init__(config)
        from ..sync_api import Browser
        origin = web_url(config["url"])
        self.uploaded = None
        self.temp = tempfile.TemporaryDirectory() if "file" in self.controls else None
        self.outbox = Path(self.temp.name) if self.temp else None
        self.browser = Browser(browser,upload_dir=self.outbox,headless=headless,profile=None if headless else "copilot-chat",
                               origins=[origin],strict=True,approvals={origin:["summary"]},timeout=3000,
                               launch_timeout=60000).start()
        try:
            self.page = self.browser.new_page()
            self.page.goto(config["url"])
            self.page.wait_for(self.controls["identity"],timeout=30000)
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            self.browser.close()
        finally:
            if self.temp:
                self.temp.cleanup()

    def one(self,key):
        item = self.page.locator(self.controls[key])
        require(item.count()==1,BLOCKED)
        return item

    def verify(self):
        require(self.page.url()==self.config["url"] and
                self.one("identity").text().strip()==self.config["account"] and
                self.one("conversation").text().strip()==self.config["thread"] and
                (self.one("attachment").text().strip()==self.uploaded if self.uploaded else
                 self.page.locator(self.controls["attachment"]).count()==0),BLOCKED)

    def file_receipt(self, name):
        self.verify()
        loc = self.page.locator(self.controls["sentFile"])
        return loc.count()==1 and loc.text().strip()==name

    def read(self):
        self.verify()
        self.one("send")
        human = self.one("human").text().strip()
        assistant = self.one("assistant").text().strip()
        complete = self.page.locator(self.controls["complete"]).count()
        require(complete<=1,BLOCKED)
        draft = self.one("composer").value()
        require(isinstance(draft,str),BLOCKED)
        self.verify()
        return dict(human=human, assistant=assistant, complete=bool(complete), draft=draft)

    def write(self,key,value):
        self.verify()
        if value is None:
            self.one(key).click(approval="summary")
        else:
            self.one(key).fill(value,approval="summary")


def open_chat(config):
    return Teams(config) if config["connector"]=="teams" else Web(config)
