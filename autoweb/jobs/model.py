"""The shared job contract. A definition carries no execution grants."""
from datetime import date
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
VERSION = (ROOT / "VERSION").read_text().strip()
TRIGGERS = ("manual", "watch", "interval", "daily", "weekdays", "monthly", "startup", "after", "after_all", "application")
BROWSERS = ("edge", "chrome", "chromium")
LIMITS = (10, 100, 1000, 10000, 100000, 1000000, 2000000)
DESKTOP = ("launch", "focus", "wait", "move", "minimize", "maximize", "restore", "close",
           "excelRefresh", "invoke", "fill", "click", "double", "drag", "scroll", "shortcut", "copy", "paste")
# Field names drive both the visual editor and the machine-readable action guide.
ACTIONS = {
    "collect": ("Combine verified reports from prerequisite tasks", "sheet"),
    "delta": ("Keep new and changed rows since the last successful run", "key column"),
    "checkpoint": ("Save local progress for a verified retry", ""),
    "quality": ("Check numeric columns, dates and totals", "numbers date total equals"),
    "workbook": ("Create a formatted Excel chart and total", "column key name pivot highlightBelow"),
    "mail": ("Prepare an unsent email draft", "subject message"),
    "match": ("Match large tables on disk", "file key mode name required expected"),
    "stream": ("Stream and validate a large table", "name required key expected"),
    "sample": ("Load three sample rows", ""),
    "read": ("Read the input table", "sheet"),
    "validate": ("Check columns, unique keys and counts", "required key minimum expected"),
    "clean": ("Trim and remove duplicates", "key"),
    "filter": ("Keep matching rows", "column equals"),
    "sort": ("Sort by column", "column descending"),
    "map": ("Keep and rename columns", "columns"),
    "calculate": ("Calculate two numeric columns", "left operator right column"),
    "group": ("Count and total by group", "key column"),
    "compare": ("Compare to a second file", "file key"),
    "join": ("Match rows by unique ID", "file key"),
    "merge": ("Append a matching table", "file"),
    "combine": ("Combine matching files in a folder", "folder pattern"),
    "export": ("Save a report in this run", "name"),
    "split": ("Split into smaller CSV files", "size"),
    "archive": ("Archive a copy of the input", ""),
    "copy": ("Copy the input with a new name", "name"),
    "lookup": ("Match a CSV against reviewed SQL and export Excel", "url browser database catalog schema template key batch parallel name"),
    "sql": ("Run reviewed SQL in SQL Lab", "url browser limit create each parallel database catalog schema bindings"),
    "python": ("Run reviewed Python with your account permissions", "args"),
    "monitor": ("Check visible website text", "url browser profile css contains"),
    "download": ("Download from an approved page", "url browser profile css name"),
    "web": ("Run a recorded browser workflow", "browser profile flow inputs approvals"),
    "desktop": ("Control an approved Windows application", "action app title control value x y width height endX endY dpi seconds alternatives"),
    "delay": ("Wait for a fixed number of seconds", "seconds"),
    "if_rows": ("If the table has at least this many rows", "minimum"),
    "otherwise": ("Otherwise", ""),
    "end_if": ("End condition", ""),
    "guard": ("Skip steps when a row count check fails", "minimum skip"),
    "handoff": ("Prepare a local Copilot return packet", "destination message"),
    "deliver": ("Send a reviewed report to a pinned web conversation",
                "url account accountSelector fileSelector attachmentSelector messageSelector sendSelector receiptSelector message browser profile allowedColumns"),
}
RISK = {"lookup", "sql", "python", "desktop", "web", "download", "deliver"}
DATA = (".csv", ".tsv", ".xlsx", ".json", ".jsonl", ".sqlite", ".sqlite3")


def home():
    return Path(os.environ.get("AUTOWEB_HOME") or
                Path(os.environ.get("LOCALAPPDATA") or Path.home()) / ".autoweb" / "runner").absolute()


def encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def integer(value, low=0, high=86400):
    return type(value) is int and low <= value <= high


def filename(name):
    require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_. -]{0,119}", name)
            and not name.endswith((".", " ")) and not re.fullmatch(
                r"CON|AUX|NUL|PRN|COM[1-9]|LPT[1-9]", name.partition(".")[0].strip().upper()),
            "Choose a simple file name without folders or reserved names.")
    return name


def web_url(value):
    require(isinstance(value,str) and not re.search(r"[\x00-\x20\x7f]",value),
            "Enter a clean HTTPS address.")
    url = urlsplit(value)
    try:
        port = url.port
    except ValueError:
        raise ValueError("Check the website port.") from None
    require(url.hostname and not url.username and not url.password and
            (url.scheme == "https" or url.scheme == "http" and url.hostname == "127.0.0.1")
            and not re.search(r"[\s\\@]", value), "Use a clean HTTPS address without credentials.")
    host = url.hostname.encode("idna").decode("ascii")
    if ":" in host:
        host = "[" + host + "]"
    default = 443 if url.scheme == "https" else 80
    return url.scheme + "://" + host + (f":{port}" if port is not None and port != default else "")


def slug(name):
    return re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")[:60]


def validate(job):
    try:
        return _validate(job)
    except (TypeError, AttributeError, KeyError) as exc:
        raise ValueError("Check the types of the task, trigger and action fields.") from exc


def _validate(job):
    require(isinstance(job, dict) and type(job.get("version")) is int and job["version"] in (1,2), "Expected a version 1 or 2 job.")
    require(not {"enabled","error","grants","approval"} & set(job), "Keep runtime state outside job definitions.")
    require(isinstance(job.get("name"), str) and 1 <= len(job["name"].strip()) <= 100
            and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", job.get("id", "")), "Choose a job name and short ID.")
    require(set(job) - ({"policy"} if job["version"]==2 else set()) <= {"name","id","version","trigger","steps","source","priority","expires","timeout"},
            "Unknown job option. Check the task fields.")
    t = job.get("trigger", {})
    require(isinstance(t, dict) and t.get("kind") in TRIGGERS, "Choose a trigger.")
    require("source" not in job or isinstance(job["source"],str), "Choose a local input file.")
    require(not (t["kind"]=="watch" and job.get("source")), "Use the watched input or a single source, not both.")
    kind = t["kind"]
    options = {"watch":{"folder","pattern"}, "interval":{"minutes","catchup"},
               "daily":{"time","catchup","days"}, "weekdays":{"time","catchup","days"},
               "monthly":{"time","catchup","day"},"after":{"job"},"after_all":{"jobs","pairBy"}, "application":{"app"}}
    if kind in ("daily","weekdays","monthly"):
        options[kind].add("holidays")
    if kind=="after_all":
        require(t.get("pairBy","arrival") in ("arrival","date"),"Pair by arrival or report date.")
        parents = t.get("jobs")
        require(isinstance(parents,list) and 2<=len(parents)<=20 and all(isinstance(x,str) and x for x in parents)
                and len(set(parents))==len(parents) and job["id"] not in parents,
                "Choose 2 to 20 distinct prerequisite tasks.")
    require(set(t) <= {"kind","window"} | options.get(kind,set()), "Unexpected trigger setting.")
    require(type(t.get("catchup",True)) is bool, "Catch-up requires a checkbox or JSON boolean.")
    if kind=="monthly":
        require(integer(t.get("day"),1,31) or t.get("day") in ("first-weekday","last-weekday","last"),
                "Use a day of month or choose first-weekday, last-weekday or last.")
    if kind in ("daily", "weekdays", "monthly"):
        require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", t.get("time", "")), "Use a local time in HH:MM.")
    if "holidays" in t:
        closed = t["holidays"]
        require(isinstance(closed,list) and len(closed)<=366 and all(
            isinstance(v,str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",v) for v in closed),
            "Use up to 366 excluded dates in YYYY-MM-DD format.")
        try:
            for value in closed:
                date.fromisoformat(value)
        except ValueError:
            raise ValueError("Check the excluded calendar dates.") from None
    if "days" in t:
        require(isinstance(t["days"],list) and t["days"] and all(integer(d,0,6) for d in t["days"]), "Choose weekdays 0 to 6.")
    if kind == "watch":
        require(isinstance(t.get("folder"),str) and t["folder"].strip() and "**" not in t.get("pattern","") and re.fullmatch(r"[\w.*? -]+", t.get("pattern", "")), "Choose an inbox and file pattern.")
    if kind == "application":
        require(t.get("app") and PureWindowsPath(t["app"]).is_absolute(), "Choose the full application path.")
    if kind == "interval":
        require(integer(t.get("minutes"), 1, 525600), "Enter a positive interval in minutes.")
    if kind == "after":
        require(isinstance(t.get("job"),str) and t["job"] and t["job"] != job["id"], "Choose a different job as the prerequisite.")
    if t.get("window"):
        require(re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d", t["window"]),
                "Use HH:MM-HH:MM for the run window.")
    require(integer(job.get("timeout", 3600), 1, 86400) and integer(job.get("priority", 5), 0, 10)
            and integer(job.get("expires", 0), 0, 525600), "Check priority, timeout or expiry.")
    steps = job.get("steps")
    require(isinstance(steps, list) and 1 <= len(steps) <= 200, "Choose between 1 and 200 actions.")
    source = kind in ("watch", "after") or job.get("source")
    outputs = set()
    names = set()
    local = {"read","sample","filter","calculate","map","clean","group","sort","validate","quality",
             "combine","merge","join","compare","checkpoint"}
    readable = bool(source)
    branches = []
    for i, s in enumerate(steps):
        require(isinstance(s, dict) and s.get("op") in ACTIONS, "Choose a supported action.")
        op = s["op"]
        allowed = {"op", *ACTIONS[op][1].split()}
        if "outputKey" in s:
            key = s["outputKey"]
            require(job["version"]==2 and op in ("export","workbook","copy","stream","match","download","lookup")
                    and isinstance(key,str) and re.fullmatch("[a-z][a-z0-9_]{0,39}",key) and key not in names,
                    "Give each file step a unique output key.")
            names.add(key)
            allowed.add("outputKey")
        require(set(s) <= allowed, "Unexpected field for " + op)
        if op=="collect":
            require(job["version"]==2 and kind=="after_all" and i==0 and not source and
                    all(x.get("op") in (local - {"checkpoint","combine","merge","join","compare"}) | {"collect","export","workbook","split"} for x in steps),
                    "Start a local After all report with Collect. Leave the source blank.")
        if op=="delta":
            require(job["version"]==2 and i>0 and isinstance(s.get("key"),str) and s["key"].strip()
                    and ("column" not in s or isinstance(s["column"],str) and s["column"].strip())
                    and all(x.get("op") in local | {"delta","export","workbook","split"} for x in steps)
                    and sum(x.get("op")=="delta" for x in steps)==1
                    and any(x.get("op") in {"export","workbook","split"} for x in steps[i+1:]),
                    "Use one change filter with an ID column between local steps and a report.")
        if op=="checkpoint":
            require(job["version"]==2 and i>0 and i<len(steps)-1 and kind!="after_all"
                    and all(x.get("op") in local for x in steps[:i])
                    and all(x.get("op") in local | {"export","workbook","split"} for x in steps),
                    "Checkpoint a local transformation before its first output. Use only local steps.")
        for flag in ("create","each","descending"):
            require(flag not in s or type(s[flag]) is bool, "Use a checkbox or JSON boolean for "+flag+".")
        for k in ("minimum","expected"):
            require(k not in s or integer(s[k],0,2**53-1), "Use a nonnegative whole number for "+k+".")
        if "required" in s:
            fields = s["required"]
            require(isinstance(fields,str) or isinstance(fields,(list,tuple)) and
                    all(isinstance(key,str) and key.strip() for key in fields), "List the required column names.")
        if "profile" in s:
            require(isinstance(s["profile"], str) and re.fullmatch(r"jobs(?:-[a-z0-9_-]{1,40})?",s["profile"]),
                    "Use jobs or a dedicated jobs- profile name.")
        if op=="quality":
            require(all(isinstance(s[k],str) and s[k].strip() for k in ("numbers","date","total") if k in s),
                    "Enter column names for report checks.")
            require(s.get("numbers") or s.get("date") or s.get("total"),"Choose a numeric, date or total column.")
            require(not s.get("total") or "equals" in s,"Supply the expected total.")
        if op=="workbook":
            if "pivot" in s:
                require(type(s["pivot"]) is bool,"Use a checkbox for grouped totals.")
            if "highlightBelow" in s:
                from .reports import threshold
                threshold(s["highlightBelow"])
            name=filename(s.get("name")).casefold()
            require(name.endswith(".xlsx") and name not in outputs and s.get("key") and s.get("column")
                    and s["key"]!=s["column"],"Choose distinct label and amount columns and an Excel filename.")
            outputs.add(name)
            readable=True
        if op=="mail":
            require(isinstance(s.get("subject"),str) and s["subject"].strip() and
                    "\n" not in s["subject"] and "\r" not in s["subject"],"Use a single subject line.")
        if op=="read":
            require(readable, "Choose an input file or a preceding table download or export.")
        if op in ("stream", "match", "sql", "python", "copy", "archive"):
            require(source, "Choose a source file or an inbox.")
        if op in ("copy","download","export","stream","match"):
            name = filename(s.get("name")).casefold()
            require(name not in outputs,"Use distinct output names for every step.")
            outputs.add(name)
            readable = name.endswith(DATA)
        if op in ("copy", "download", "export"):
            name = filename(s.get("name"))
            if op == "export":
                require(name.lower().endswith(DATA), "Choose CSV, TSV, XLSX, JSON, JSONL or SQLite.")
            else:
                require(name.lower().endswith(DATA + (".pdf", ".txt")), "Choose an approved document type.")
        if op in ("stream","match"):
            require(filename(s.get("name")).lower().endswith((".csv",".tsv",".jsonl",".xlsx")), "Stream to CSV, TSV, JSONL or XLSX.")
            if op=="match":
                require(s.get("file") and isinstance(s.get("key"),str) and s["key"].strip()
                        and s.get("mode","left") in ("left","inner","missing","changes"),
                        "Choose a reference table, ID column and match mode.")
        if op=="if_rows":
            require(integer(s.get("minimum"),0,2**53-1) and len(branches)<8,
                    "Enter a minimum row count and use at most eight nested conditions.")
            branches.append([i,readable,None])
        if op=="otherwise":
            require(branches and branches[-1][2] is None and branches[-1][0]+1<i,
                    "Place Otherwise after the actions inside one open condition.")
            branches[-1][2] = readable
            branches[-1][0] = i
            readable = branches[-1][1]
        if op=="end_if":
            require(branches and branches[-1][0]+1<i,"End a condition after at least one action.")
            _,initial,then = branches.pop()
            readable = readable and (initial if then is None else then)
        if op == "guard":
            require(integer(s.get("minimum")) and integer(s.get("skip"),1,len(steps)-i-1),
                    "Set a minimum row count and select how many following steps to skip.")
            require(all(x.get("op") not in ("if_rows","otherwise","end_if") for x in steps[i+1:i+1+s["skip"]]),
                    "A skip cannot cross a condition boundary.")
        if "parallel" in s:
            require(integer(s["parallel"],1,6) and (op=="lookup" or s["parallel"]==1 or
                    s.get("each")),
                    "Use 1–6 editors. Select per-statement export and keep CREATE outside parallel groups.")
        if op == "lookup":
            from .lookup import validate_lookup
            require(source and len(steps)==1, "Use a single lookup step with a CSV input.")
            validate_lookup(s)
        if op == "sql":
            if "bindings" in s:
                from .reports import bindings
                bindings(s["bindings"])
            require(type(s.get("limit",10)) is int and s.get("limit", 10) in LIMITS and type(s.get("create", False)) is bool,
                    "Choose an exact SQL Lab limit and explicitly enable CREATE when required.")
            for field in ("database","catalog","schema"):
                if field in s:
                    require(isinstance(s[field],str) and s[field].strip(),"Choose a valid "+field+".")
            if s.get("url"):
                from tools.sql_script import site
                site(s["url"])
        if op == "python":
            require(isinstance(s.get("args", []), list) and all(isinstance(x, str) for x in s.get("args", [])),
                    "Use a JSON list of literal arguments.")
        if op == "web":
            flow = s.get("flow")
            require(isinstance(flow, dict) and flow.get("steps") and not flow.get("skipped"),
                    "Supply a recorded workflow and resolve any omitted interactions.")
            web_url(flow.get("url"))
            require(isinstance(flow["steps"],list) and len(flow["steps"])<=1000 and
                    all(isinstance(step,dict) and isinstance(step.get("action"),str) for step in flow["steps"]),
                    "Choose a supported browser workflow.")
            require(isinstance(s.get("approvals",[]),list) and isinstance(s.get("inputs",{}),dict),
                    "Use a list of approval names and a map of input values.")
            for step in flow["steps"]:
                if step["action"] in ("fill","click","select","check","uncheck","press","download"):
                    require(step.get("approval") and step["approval"] in s.get("approvals",[]),
                            "Name and approve every browser write in the workflow.")
        if op in ("monitor", "download", "deliver"):
            web_url(s.get("url", ""))
        if op == "deliver":
            require(i>0 and steps[i-1]["op"]=="export" and steps[i-1]["name"].lower().endswith((".csv",".tsv",".jsonl"))
                    and isinstance(s.get("allowedColumns"),str), "Export a CSV, TSV or JSONL immediately before delivery. List approved columns.")
            require(i == len(steps)-1 and all(s.get(k) for k in ACTIONS[op][1].split() if k not in ("browser","profile"))
                    and urlsplit(s["url"]).path.strip("/") and s["url"].startswith("https://"),
                    "Pin the exact work conversation, account, attachment and receipt controls.")
        if op == "desktop":
            require(s.get("action") in DESKTOP and PureWindowsPath(s.get("app", "")).is_absolute() and
                    (s["action"] == "launch" or s.get("title")), "Choose the application and exact window title.")
            if "seconds" in s or "alternatives" in s:
                choices=s.get("alternatives",[])
                require(s["action"]=="wait" and integer(s.get("seconds",15),1,300)
                        and isinstance(choices,list) and len(choices)<=5 and
                        all(isinstance(k,str) and k.strip() for k in choices)
                        and (not choices or isinstance(s.get("control"),str) and s["control"].strip()),
                        "Only a wait can use a timeout of 1–300 seconds or alternative controls.")
            if s["action"]=="excelRefresh":
                require(PureWindowsPath(s["app"]).name.lower()=="excel.exe","Choose the Excel window to refresh.")
            if s["action"]=="move":
                require(all(integer(s.get(k),-100000,100000) for k in ("x","y"))
                        and all(integer(s.get(k),1) for k in ("width","height")), "Specify the window position and size.")
            if s["action"]=="scroll":
                delta = str(s.get("value",120))
                require(re.fullmatch(r"-?[0-9]{1,5}",delta) and 0<abs(int(delta))<=12000,
                        "Choose a nonzero scroll amount between -12000 and 12000.")
            if s["action"]=="shortcut":
                require(s.get("value") in ("Ctrl+C","Ctrl+V","Ctrl+A","Ctrl+S","Ctrl+O","Enter","Tab","Escape","Down","Up"),
                        "Choose a supported Windows shortcut.")
            if s["action"] in ("click", "double", "drag", "scroll"):
                require(all(integer(s.get(k), 1) for k in ("width", "height", "dpi")),
                        "Record the window size and display scaling before replay.")
                points = [("x","y")]
                if s["action"]=="drag":
                    points.append(("endX","endY"))
                require(all(integer(s.get(x),0,s["width"]-1) and integer(s.get(y),0,s["height"]-1)
                            for x,y in points),"Choose points inside the recorded window.")
        if op=="calculate":
            require(s.get("operator") in ("+","-","*","/"),"Choose an arithmetic operator.")
        if op=="map":
            mapping = s.get("columns")
            require(isinstance(mapping,dict) and mapping and all(isinstance(k,str) and k.strip()
                    for k in [*mapping,*mapping.values()]) and len(set(mapping.values()))==len(mapping),
                    "Supply a mapping of field names to distinct column names.")
        for field in {
            "compare":("key",),"join":("key",),"group":("key",),"calculate":("column","operator","left","right"),
            "filter":("column","equals"),"sort":("column",),"download":("css",),"map":("columns",)
        }.get(op,()):
            require(s.get(field) is not None and s.get(field)!="", "Supply "+field+" for "+op+".")
        if op=="desktop" and s["action"] in ("invoke","fill"):
            require(s.get("control") and (s["action"]!="fill" or "value" in s), "Choose a control and fill value.")
        if op=="split":
            require(integer(s.get("size"),1,1000000),"Set a positive file size in rows.")
        if op=="delay":
            require(integer(s.get("seconds"), 1, 3600), "Wait between 1 and 3600 seconds.")
        if op in ("compare", "join", "merge"):
            require(s.get("file"), "Choose the second table.")
        if op == "combine":
            require(isinstance(s.get("folder"),str) and s["folder"].strip() and "**" not in s.get("pattern","") and re.fullmatch(r"[\w.*? -]+", s.get("pattern", "")), "Choose a folder and pattern.")
        if "browser" in s:
            require(s["browser"] in BROWSERS, "Choose an installed browser.")
    if job["version"]==2:
        from .everyday import validate as validate_policies
        validate_policies(job)
    require(not branches,"Add End condition to close every open branch.")
    return job


def describe():
    return dict(version=VERSION, jobVersion=2, recipeVersion=3, triggers=TRIGGERS, limits=LIMITS, desktop=DESKTOP,
                actions={k: dict(label=v[0], fields=v[1].split(), review=k in RISK) for k,v in ACTIONS.items()})


def plan(job):
    from .recipe import materialize
    job = materialize(job)
    return [{"step": i, "action": ACTIONS[s["op"]][0], "review": s["op"] in RISK}
            for i, s in enumerate(job["steps"], 1)]


class Job:
    """Construct a local job. Saving registers it. Execution grants stay in the local runner."""
    input = "$input"

    def __init__(self, name, *, id=None, source=None, **options):
        self.spec = dict(version=1, name=name, id=id or slug(name), trigger={"kind":"manual"}, steps=options.pop("steps",[]), **options)
        if source:
            self.spec["source"] = str(source)

    def trigger(self, kind, **options):
        self.spec["trigger"] = dict(kind=kind, **options)
        return self

    def policies(self, **options):
        self.spec["version"] = 2
        self.spec.setdefault("policy",{}).update(options)
        return self

    def test_run(self, source=None):
        from .store import Store
        store = Store()
        return store.queue(self.spec["id"],source,expected=store.prepare(self.spec),trial=True)

    def activate(self):
        from .store import Store
        return Store().enable(self.spec["id"],True)

    @classmethod
    def from_recipe(cls, recipe, **values):
        from .recipe import compile_job
        job=cls("Recipe")
        job.spec=compile_job(recipe,values)
        return job

    def after_all(self, *jobs, pair_by=None):
        return self.trigger("after_all",jobs=list(jobs),**({"pairBy":pair_by} if pair_by else {}))

    def watch_folder(self, folder, pattern="*.csv"):
        return self.trigger("watch", folder=str(folder), pattern=pattern)

    def step(self, op, **options):
        self.spec["steps"].append(dict(op=op, **options))
        return self

    def if_rows(self, minimum=1):
        return self.step("if_rows",minimum=minimum)

    def otherwise(self):
        return self.step("otherwise")

    def end_if(self):
        return self.step("end_if")

    def sql_lab(self, file="$input", **options):
        if file != self.input:
            self.spec["source"] = str(file)
        return self.step("sql", **options)

    def validate(self, required=(), **options):
        return self.step("validate", required=required if isinstance(required,str) else list(required), **options)

    def export_excel(self, name):
        return self.step("export", name=str(name).removeprefix("Output/"))

    def match(self, file, key, name, mode="left"):
        return self.step("match",file=str(file),key=key,name=name,mode=mode)

    def archive_input(self):
        return self.step("archive")

    def preview(self):
        return plan(self.spec)

    def save(self):
        from .store import Store
        return Store().save(self.spec)

    def run(self):
        from .store import Store
        store = Store()
        return store.queue(self.spec["id"], expected=store.prepare(self.spec))
