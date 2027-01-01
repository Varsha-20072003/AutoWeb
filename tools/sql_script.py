"""Run reviewed SQL Lab statements in order using one active editor."""
import argparse
import csv
import secrets
import time
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

if __package__:
    from .sql_lab import LIMITS, _run_export
else:
    from sql_lab import LIMITS, _run_export


CONFIG = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / ".autoweb" / "sql-lab.json"
TOKEN = re.compile(r"""--[^\n]*|/\*.*?\*/|/\*|'(?:''|[^'])*'|"(?:""|[^"])*"|[A-Za-z_]\w*|\s+|.""", re.S)
IDENT = re.compile(r'(?:[a-z_]\w*|"(?:[^"]|"")+")', re.I)
FORBIDDEN = set("INSERT UPDATE DELETE CREATE DROP ALTER TRUNCATE MERGE UPSERT CALL EXEC EXECUTE INTO COPY GRANT REVOKE".split())


def _kind(tokens, number):
    def reject():
        raise ValueError(f"Unsupported SQL at stage {number}. Use SELECT, WITH ... SELECT or CREATE TABLE ... AS SELECT.")
    words = [t.upper() for t in tokens]
    create = words[:2] == ["CREATE", "TABLE"]
    pos = 0
    if create:
        pos = 2
        if words[pos:pos+3] == ["IF", "NOT", "EXISTS"]:
            pos += 3
        for part in range(3):
            if pos >= len(tokens) or not IDENT.fullmatch(tokens[pos]):
                reject()
            pos += 1
            if words[pos:pos+1] != ["."]:
                break
            if part == 2:
                reject()
            pos += 1
        if words[pos:pos+1] != ["AS"]:
            reject()
        pos += 1
    body = words[pos:]
    if not body or body[0] not in ("SELECT", "WITH") or FORBIDDEN.intersection(body):
        reject()
    depth = 0
    select = False
    for word in body:
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
            if depth < 0:
                reject()
        elif word == "SELECT" and not depth:
            select = True
    if depth or not select:
        reject()
    return "create" if create else "select"


def parse_script(text):
    """Split Trino-style SQL outside literals, quoted names and comments."""
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if len(text.encode()) > 512 * 1024 or "\0" in text or any(tag in text for tag in ("{{", "{#", "{%")):
        raise ValueError("Supply plain UTF-8 SQL up to 512 KiB without templates.")
    steps, tokens = [], []
    start = 0
    for match in TOKEN.finditer(text + "\n;"):
        token = match.group()
        if token.isspace() or token.startswith("--"):
            continue
        if token.startswith("/*") and token.endswith("*/") and "/*" not in token[2:]:
            continue
        if token in ("'", '"', "\x60", "$") or token.startswith("/*") or "\\" in token:
            raise ValueError(f"Check comments, quotes and escapes at stage {len(steps)+1}.")
        if token != ";":
            if not tokens:
                start = match.start()
            tokens.append(token)
            continue
        if tokens:
            number = len(steps)+1
            steps.append(dict(number=number, kind=_kind(tokens, number), sql=text[start:match.start()].strip()))
            tokens = []
    if not steps:
        raise ValueError("No SQL statements found.")
    return steps


def site(value):
    parsed = urlsplit(value)
    if not ((parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname == "127.0.0.1"))
            and parsed.hostname and parsed.username is None and parsed.password is None
            and not any(c in value for c in "\\?#") and not any(c.isspace() for c in value)
            and re.search(r"/(?:sqllab|sql-lab)/?$", parsed.path, re.I)):
        raise ValueError("Use a clean approved HTTPS SQL Lab page without credentials, parameters or fragments.")
    if parsed.port == 0:
        raise ValueError("Choose a valid SQL Lab port.")
    return value.rstrip("/") + "/"


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8")
    try:
        with stream:
            json.dump(data, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stream.name, path)
    finally:
        Path(stream.name).unlink(missing_ok=True)


@contextmanager
def _lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    # OS locks disappear on exit. A pending database stage stays on disk.
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("This SQL script is already running or cannot be locked.") from exc
        yield


class CreateNotApproved(ValueError):
    """Raised before any stage is submitted if CREATE lacks permission."""


class Journal:
    def __init__(self, path, steps, url, browser):
        self.path = path
        self.creates = [s["number"] for s in steps if s["kind"] == "create"]
        signature = hashlib.sha256(json.dumps([url, browser, steps], sort_keys=True).encode()).hexdigest()
        self.data = {"signature": signature, "completed": [], "pending": None}
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("signature") != signature
                or not isinstance(data.get("completed"), list) or "pending" not in data
                or not all(type(i) is int and i in self.creates for i in data["completed"])
                or (data["pending"] is not None and (type(data["pending"]) is not int
                    or data["pending"] not in self.creates or data["pending"] in data["completed"]))):
            raise ValueError("The script, site, browser or checkpoint changed. Review Query history before using another filename.")
        self.data = data

    def confirm(self, numbers, retry):
        pending = self.data["pending"]
        if retry is not None:
            if type(retry) is not int or retry != pending or numbers:
                raise ValueError("Only a pending CREATE can be released for retry.")
        elif (not numbers or any(type(n) is not int or n not in self.creates for n in numbers)
              or (pending and pending not in numbers)):
            raise ValueError("Confirm only verified CREATE stage numbers, including any pending one.")
        self.data["completed"] = sorted(set(self.data["completed"]).union(numbers))
        self.data["pending"] = None
        _save(self.path, self.data)

    def require_ready(self):
        pending = self.data["pending"]
        if pending is not None:
            raise ValueError(f"CREATE stage {pending} may have run. Check Query history and the table. "
                             f"Use --completed {pending} if successful or --retry {pending} only if it did not create the table.")

    def checkpoint(self, number, status):
        if type(number) is not int or number not in self.creates or number in self.data["completed"]:
            raise ValueError("Invalid or repeated CREATE stage.")
        if status == "pending":
            self.require_ready()
            self.data["pending"] = number
        elif status == "done" and self.data["pending"] == number:
            self.data["completed"].append(number)
            self.data["pending"] = None
        else:
            raise ValueError("Unexpected CREATE acknowledgement.")
        _save(self.path, self.data)


def parallel_groups(text):
    """Recognize standalone marker comments only at statement boundaries."""
    groups = {}
    active = None
    number = 0
    pending = False
    for match in TOKEN.finditer(text.replace("\r\n","\n").replace("\r","\n")):
        token = match.group()
        if token.startswith("--"):
            if not token.lower().startswith("-- autoweb:parallel"):
                continue
            prefix = match.string[match.string.rfind("\n",0,match.start())+1:match.start()]
            if pending or prefix.strip():
                raise ValueError("Put parallel markers on separate lines after a statement terminator.")
            if token.strip()=="-- autoweb:parallel start" and active is None:
                active = number+1
            elif token.strip()=="-- autoweb:parallel end" and active and number>=active:
                active = None
            else:
                raise ValueError("Check parallel group markers and end each SELECT with a semicolon.")
        elif token.isspace() or token.startswith("/*"):
            continue
        elif token==";":
            if pending:
                number += 1
                if active:
                    groups[number] = active
            pending = False
        else:
            pending = True
    if active:
        raise ValueError("Missing parallel end marker.")
    return groups


def schedule(text, steps, parallel, each):
    """Never overlap CREATE. Reject repeated destinations in a mixed parallel run."""
    if type(parallel) is not int or not 1<=parallel<=6:
        raise ValueError("Choose 1 to 6 SQL editors.")
    groups = parallel_groups(text) if parallel>1 else {}
    if not groups:
        return {}
    if not each or any(st["kind"]!="select" and st["number"] in groups for st in steps):
        raise ValueError("Parallel groups require --each and SELECT-only groups. Put CREATE between groups.")
    targets = set()
    for step in steps:
        if step["kind"]!="create":
            continue
        tokens = [m.group() for m in TOKEN.finditer(step["sql"])
                  if not m.group().isspace() and not m.group().startswith(("--","/*"))]
        index = 5 if tokens[2].lower()=="if" else 2
        parts = []
        while tokens[index].lower()!="as":
            if tokens[index]!=".":
                parts.append(tokens[index].strip('"').lower())
            index += 1
        if len(parts)!=3 or tuple(parts) in targets:
            raise ValueError("Choose distinct fully qualified CREATE targets for mixed parallel scripts.")
        targets.add(tuple(parts))
    return groups


def _pilot_path(url,browser):
    version = (Path(__file__).resolve().parents[1]/"VERSION").read_text().strip()
    key = hashlib.sha256(json.dumps([site(url),browser,version]).encode()).hexdigest()
    return CONFIG.parent/"parallel"/(key+".json")


def verified_width(url,browser,width):
    path = _pilot_path(url,browser)
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        if 0<=time.time()-data["verified"]<=7*86400 and width<=data["width"]:
            return
    raise ValueError("Run --test-parallel on this browser and SQL Lab site at the requested width first.")


def test_parallel(url, browser="edge", width=3, timeout=90):
    """Match each known literal SELECT to its original editor."""
    if type(width) is not int or not 2<=width<=6 or browser not in ("edge","chrome","chromium"):
        raise ValueError("Choose a supported browser and 2 to 6 editors.")
    if not url:
        url = json.loads(CONFIG.read_text(encoding="utf-8"))["url"]
    url = site(url)
    receipt = _pilot_path(url,browser)
    receipt.unlink(missing_ok=True)
    tags = [secrets.token_hex(12) for _ in range(width)]
    steps = [dict(number=i,kind="select",sql=f"SELECT '{tag}' AS autoweb_probe",group=1)
             for i,tag in enumerate(tags,1)]
    job = dict(steps=steps,limit=10,url=url,browser=browser,reuse=True,yes=True,prepare=False,
               timeout=timeout*1000,noExport=False,each=True,context={},parallel=width)
    with tempfile.TemporaryDirectory() as folder:
        files = _run_export(job, Path(folder)/"check.csv")
        for tag,path in zip(tags,files,strict=True):
            with path.open(encoding="utf-8-sig",newline="") as stream:
                reader = csv.reader(stream,strict=True)
                if (next(reader,None)!=["autoweb_probe"] or next(reader,None)!=[tag]
                        or next(reader,None) is not None):
                    raise ValueError("SQL Lab returned the wrong editor result. Parallel mode remains disabled.")
    _save(receipt,dict(width=width,verified=time.time()))
    print("Verified",width,"independent SQL Lab editors for seven days.")


def run_script(path, limit=10, output=None, *, url=None, browser="edge", allow_create=False,
               timeout=900, plan=False, completed=(), retry=None, each=False, context=None, expected_steps=None, parallel=1, expected_hash=None, silent=False):
    """Run ordered stages in the dedicated browser profile. Export the final SELECT or all SELECTs with each=True."""
    path = Path(path).resolve()
    if path.stat().st_size>512*1024+3:
        raise ValueError("Choose a SQL script up to 512 KiB.")
    raw = path.read_bytes()
    if expected_hash and hashlib.sha256(raw).hexdigest()!=expected_hash:
        raise ValueError("Parallel SQL snapshot changed.")
    text = raw.decode("utf-8-sig")
    steps = parse_script(text)
    groups = schedule(text,steps,parallel,each)
    if expected_steps is not None and steps != expected_steps:
        raise ValueError("The reviewed SQL changed. No statements were submitted.")
    if type(each) is not bool:
        raise ValueError("Choose True or False for per-statement export.")
    if context is not None and (not isinstance(context,dict) or not set(context) <= {"database","catalog","schema"}
                                or not all(isinstance(v,str) and v.strip() for v in context.values())):
        raise ValueError("Choose a valid SQL Lab context.")
    creates = any(s["kind"] == "create" for s in steps)
    if plan:
        for step in steps:
            group = groups.get(step["number"])
            print(f"Stage {step['number']}  {step['kind'].upper()}" + (f"  Group {group}" if group else ""))
        if each:
            print("Numbered CSV exports", sum(step["kind"] == "select" for step in steps))
        else:
            print("Final CSV" if steps[-1]["kind"] == "select" else "No final CSV")
        return
    if not url:
        if not CONFIG.is_file():
            raise ValueError("Set the approved SQL Lab page once with --configure or pass --url.")
        url = json.loads(CONFIG.read_text(encoding="utf-8"))["url"]
    url = site(url)
    if browser not in ("edge", "chrome", "chromium") or type(limit) is not int or limit not in LIMITS:
        raise ValueError("Choose an installed browser and an exact SQL Lab LIMIT preset.")
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("Use a per-stage timeout of 1 to 3600 seconds.")
    no_export = not any(s["kind"] == "select" for s in (steps if each else steps[-1:]))
    if output and no_export:
        raise ValueError("End the file with a SELECT to export a CSV.")
    record = path.parent / ".autoweb" / (path.name + ".stages.json")
    with _lock(record.with_suffix(".lock")):
        journal = Journal(record, steps, url, browser)
        if completed or retry is not None:
            journal.confirm(completed, retry)
            print("Updated local checkpoint only. No statements submitted.")
            return
        journal.require_ready()
        todo = [s for s in steps if s["number"] not in journal.data["completed"]]
        if any(s["kind"] == "create" for s in todo) and allow_create is not True:
            raise CreateNotApproved("Review --plan and add --allow-create only for approved CREATE TABLE AS stages.")
        if len(todo) != len(steps):
            print("Skipping verified CREATE stages", *journal.data["completed"], flush=True)
        if not todo:
            print("All stages are complete.")
            return
        job = dict(steps=todo, silent=silent is True, limit=limit, url=url, browser=browser, reuse=True, yes=True,
                   prepare=False, timeout=timeout*1000, noExport=no_export, each=each, context=context or {})
        if groups:
            verified_width(url,browser,parallel)
            job["parallel"] = parallel
            job["steps"] = [dict(st,group=groups.get(st["number"])) for st in todo]
        return _run_export(job, output, journal.checkpoint if creates else None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", nargs="?", type=Path)
    cli.add_argument("--limit", type=int, choices=LIMITS, default=10)
    cli.add_argument("--parallel",type=int,choices=range(1,7),help="Editors for explicitly marked SELECT groups")
    cli.add_argument("--each", action="store_true", help="Export each SELECT to a numbered CSV")
    cli.add_argument("--out", dest="output")
    cli.add_argument("--browser", choices=("edge", "chrome", "chromium"), default="edge")
    cli.add_argument("--timeout", type=int, default=900)
    cli.add_argument("--url", help="Approved SQL Lab address for this invocation")
    cli.add_argument("--allow-create", action="store_true", help="Permit reviewed CREATE TABLE AS stages")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--test-parallel",action="store_true",help="Run synthetic SELECTs and verify separate CSV receipts")
    mode.add_argument("--configure", action="store_true", help="Save --url locally without running SQL")
    mode.add_argument("--plan", action="store_true", help="List steps offline without submitting")
    mode.add_argument("--completed", type=int, nargs="+", default=(), help="Record verified existing CREATE stages only")
    mode.add_argument("--retry", type=int, help="Clear a pending stage after verifying it had no effect")
    args = vars(cli.parse_args())
    path = args.pop("file")
    if args.pop("test_parallel"):
        if path or args["output"] or args["allow_create"]:
            cli.error("Test parallel editors separately from work files.")
        test_parallel(args["url"],args["browser"],3 if args["parallel"] is None else args["parallel"])
        return
    args["parallel"] = args["parallel"] or 1
    if args.pop("configure"):
        if path:
            cli.error("Configure the URL separately from running a file.")
        _save(CONFIG, {"url": site(args["url"] or input("Approved SQL Lab URL: ").strip())})
        print("Saved the SQL Lab address locally. No browser opened.")
        return
    if not path:
        cli.error("Supply a .sql file.")
    run_script(path, **args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, EOFError) as exc:
        sys.exit(f"AutoWeb: {exc}")
    except KeyboardInterrupt:
        sys.exit("Interrupted. Check Query history before resuming.")
