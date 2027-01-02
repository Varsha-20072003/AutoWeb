"""Export one approved SQL Lab SELECT to a new local CSV using Edge or Chrome."""
import argparse
import csv
from contextvars import ContextVar
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

stage_observer=ContextVar("stage_observer",default=None)

HERE = Path(__file__).resolve().parent
LIMITS = json.loads((HERE / "sql_lab_controls.json").read_text(encoding="utf8"))["limits"]


def single_query(sql):
    """Conservative guard for common Trino queries. Use read-only database permissions."""
    sql = sql.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not sql or len(sql.encode("utf8")) > 512 * 1024 or "\0" in sql:
        raise ValueError("Supply one nonempty UTF-8 query up to 512 KiB.")
    if any(tag in sql for tag in ("{{", "{%", "{#")):
        raise ValueError("SQL templates are unsupported. Supply plain SQL.")
    # Skip quoted identifiers, literals and comments. Reject ambiguous escapes,
    # nested block comments and everything after a statement terminator.
    words = []
    finished = False
    for token in re.findall(r"""--[^\n]*|/\*[\s\S]*?\*/|/\*|'(?:''|[^'])*'|"(?:""|[^"])*"|[a-zA-Z_]\w*|\s+|.""", sql):
        if token.isspace() or token.startswith("--"):
            continue
        if token.startswith("/*") and token.endswith("*/") and "/*" not in token[2:]:
            continue
        if finished or token in ("'", '"', "\x60", "$") or token.startswith("/*") or "\\" in token:
            raise ValueError("Use one plain SELECT. Check quotes, escapes and semicolons.")
        if token == ";":
            finished = True
        if token[0].isalpha():
            words.append(token.upper())
    blocked = "INSERT UPDATE DELETE CREATE DROP ALTER TRUNCATE MERGE UPSERT CALL EXEC EXECUTE INTO COPY GRANT REVOKE".split()
    if not words or words[0] not in ("SELECT", "WITH") or "SELECT" not in words or set(words).intersection(blocked):
        raise ValueError("Only one read query starting with SELECT or WITH is supported.")
    return sql


def _check_csv(path, limit):
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        raise ValueError("No complete CSV was received.")
    with path.open("rb") as data:
        start = data.read(4096).removeprefix(b"\xef\xbb\xbf").lstrip()
        if not start or start.startswith((b"<", b"{", b"[", b"PK\x03\x04", b"%PDF")) or b"\0" in start:
            raise ValueError("The export looks like a login, error or binary response.")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as data:
            rows = csv.reader(data, strict=True)
            header = next(rows, [])
            if not header or any(not name.strip() or "\0" in name for name in header):
                raise ValueError("Missing CSV header.")
            count = 0
            for row in rows:
                if not row:
                    continue
                count += 1
                if count > limit or len(row) != len(header) or any("\0" in cell for cell in row):
                    raise ValueError("The CSV exceeds the requested limit or has inconsistent columns.")
            if not count:
                raise ValueError("No data rows. Check Results in SQL Lab.")
            return count
    except (UnicodeError, csv.Error):
        raise ValueError("The downloaded file is not a valid UTF-8 CSV.") from None


class SqlDiagnostic(RuntimeError):
    """A static, user-facing diagnostic from the SQL Lab adapter."""


def _browser(job, checkpoint=None):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node.js 22.4+ is required on PATH.")
    # Query text goes through a local pipe, never into Node arguments or a temp script.
    with subprocess.Popen([node, str(HERE / "sql_lab.mjs")], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
        try:
            proc.stdin.write(json.dumps(job) + "\n")
            proc.stdin.flush()
            diagnostic = None
            for line in proc.stdout:
                message = json.loads(line)
                if "progress" in message:
                    observe=stage_observer.get()
                    if observe and type(message["progress"]) is int and message.get("phase") in (
                            "SELECT","CREATE","submitted","complete"):
                        observe(message["progress"],message["phase"])
                elif "stage" in message and checkpoint is not None:
                    # A database write cannot start until its local receipt is durable.
                    checkpoint(message["stage"], message["status"])
                    proc.stdin.write('"ok"\n')
                    proc.stdin.flush()
                elif "diagnostic" in message:
                    diagnostic = message["diagnostic"]
                elif "ask" in message:
                    try:
                        answer = input(message["ask"] + " ").strip().lower()
                    except EOFError:
                        answer = "q"
                    proc.stdin.write(json.dumps(answer) + "\n")
                    proc.stdin.flush()
            if proc.wait():
                if diagnostic:
                    raise SqlDiagnostic(diagnostic)
                raise RuntimeError("SQL Lab export stopped. No new CSV was saved.")
        finally:
            proc.stdin.close()


def export_csv(sql, limit=10, output=None, *, url=None, browser="edge", reuse=False,
               yes=False, prepare=False, timeout=300):
    """Run one SELECT in a new SQL Lab tab. Return its Path, or None for prepare-only."""
    sql = single_query(sql)
    if type(limit) is not int or limit not in LIMITS:
        raise ValueError(f"Choose a SQL Lab row limit from {LIMITS}.")
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("Use a timeout of 1 to 3600 seconds.")
    if any(type(flag) is not bool for flag in (yes, reuse, prepare)):
        raise ValueError("Use True or False for yes, reuse and prepare.")
    if browser not in ("edge", "chrome", "chromium") or (yes and not url):
        raise ValueError("Choose an installed browser. Automatic mode requires a trusted SQL Lab URL.")
    return _run_export(dict(sql=sql, limit=limit, url=url, browser=browser, reuse=reuse, yes=yes,
                            prepare=prepare, timeout=timeout * 1000), output)


def _run_export(job, output=None, checkpoint=None):
    limit = job["limit"]
    target = Path(output or datetime.now().strftime("sql_lab_%Y%m%d_%H%M%S_%f.csv")).absolute()
    if target.suffix.lower() != ".csv" or not target.parent.is_dir() or ":" in target.name:
        raise ValueError("Choose a .csv file in an existing approved folder.")
    numbered = bool(job.get("each"))
    targets = ([(f"stage-{step['number']}.csv", target.with_name(f"{target.stem}-{step['number']}.csv"))
                for step in job["steps"] if step["kind"] == "select"]
               if numbered else [("result.csv", target)])
    if not job.get("noExport") and any(os.path.lexists(dest) for _,dest in targets):
        raise FileExistsError("Output already exists. Choose a new CSV name.")
    with tempfile.TemporaryDirectory(prefix=".autoweb-", dir=target.parent) as folder:
        job["folder"] = folder
        if checkpoint is None:
            _browser(job)
        else:
            _browser(job, checkpoint)
        if job["prepare"] or job.get("noExport"):
            return None
        pairs = [(Path(folder) / name, dest) for name, dest in targets]
        for staged, final in pairs:
            count = _check_csv(staged, limit)
            if os.path.lexists(final):
                raise FileExistsError("Output already exists. Choose a new CSV name.")
        # Publish only verified files. A concurrent writer must never be overwritten.
        # Windows rename refuses an existing destination and also works on
        # volumes without hard links. Remember identities for best-effort rollback.
        published = []
        try:
            for staged, final in pairs:
                identity = staged.stat()
                if os.name == "nt":
                    staged.rename(final)
                else:
                    os.link(staged, final)
                published.append((identity, final))
        except OSError:
            for identity, final in published:
                try:
                    if identity.st_ino and os.path.samestat(identity, final.lstat()):
                        final.unlink()
                except OSError:
                    pass
            raise
        if numbered:
            for _, final in pairs:
                print("Saved", final)
            return [final for _,final in pairs]
    print(f"Saved {count} data row{'s' if count != 1 else ''} to {target}")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="UTF-8 file with one SELECT (recommended)")
    source.add_argument("--sql", help="Inline query, visible in shell history")
    parser.add_argument("--limit", type=int, choices=LIMITS, default=10)
    parser.add_argument("--out", help="New .csv path, defaults to a timestamp in this folder")
    parser.add_argument("--url", help="Approved HTTPS SQL Lab page without tokens or parameters")
    parser.add_argument("--browser", choices=("edge", "chrome", "chromium"), default="edge")
    parser.add_argument("--reuse", action="store_true", help="Reuse the dedicated SQL Lab profile if permitted")
    parser.add_argument("--prepare", action="store_true", help="Fill and select in a new tab, then stop before Run")
    parser.add_argument("--yes", action="store_true", help="Run without prompts at --url using the current database")
    parser.add_argument("--timeout", type=int, default=300, help="Result and download timeout in seconds each")
    args = parser.parse_args()
    sql = args.file.read_text(encoding="utf-8-sig") if args.file else args.sql
    export_csv(sql, args.limit, args.out, url=args.url, browser=args.browser,
               reuse=args.reuse, yes=args.yes, prepare=args.prepare, timeout=args.timeout)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as exc:
        sys.exit(f"AutoWeb: {exc}")
    except KeyboardInterrupt:
        sys.exit("Interrupted. Check SQL Lab history before running again.")
