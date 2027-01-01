"""A local, operator-reviewed SELECT template. Never accept SQL from a conversation."""
import hashlib
import re
import sqlite3
import tempfile
from pathlib import Path

from tools.sql_script import TOKEN, parse_script, run_script, site, verified_width
from ..tools.rows import iter_data
from ..tools.sheets import stream_workbook
from .model import filename, integer, require
from .store import regular

MARK = ":accounts"


def validate_lookup(s):
    site(s.get("url", ""))
    require(all(isinstance(s.get(k),str) and s[k].strip() for k in ("database","catalog","schema")),
            "Pin the database, catalog and schema for this lookup.")
    require(integer(s.get("batch", 100),1,500), "Use batches of 1 to 500 accounts.")
    require(re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]{0,63}",s.get("key","account_number"))
            and s.get("key") != "match_status", "Use a simple key column.")
    require(filename(s.get("name")).lower().endswith(".xlsx"), "Choose an XLSX report.")
    text = s.get("template")
    require(isinstance(text,str) and text.count(MARK)==1 and len(text)<=16384,
            "Use one SELECT with a single IN (:accounts) list.")
    tokens = [m.group().lower() for m in TOKEN.finditer(text) if not m.group().isspace()]
    require(any(tokens[i:i+5]==["in","(",":","accounts",")"] for i in range(len(tokens))),
            "Place :accounts in a real IN list outside comments and strings.")
    statements = parse_script(text.replace(MARK,"'0'"))
    require(len(statements)==1 and statements[0]["kind"]=="select","Only one read-only SELECT is allowed.")


def lookup(step, source, folder, submitted):
    validate_lookup(step)
    key = step.get("key","account_number")
    batch = step.get("batch",100)
    report = folder / step["name"]
    require(not report.exists(),"Choose an unused report name.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        db = sqlite3.connect(Path(tmp)/"reconcile.sqlite")
        try:
            with db:
                db.executescript("""
                CREATE TABLE original (id TEXT);
                CREATE TABLE ids (id TEXT PRIMARY KEY);
                CREATE TABLE hits (id TEXT PRIMARY KEY, fields TEXT);
                """)
                for row in iter_data(source):
                    value = row.get(key)
                    require(isinstance(value,str) and re.fullmatch("[0-9]{1,40}",value),
                            "Every input ID must contain 1–40 ASCII digits. Check the key column.")
                    db.execute("INSERT INTO original VALUES (?)",(value,))
                    db.execute("INSERT OR IGNORE INTO ids VALUES (?)",(value,))
                total = db.execute("SELECT count(*) FROM original").fetchone()[0]
                unique = db.execute("SELECT count(*) FROM ids").fetchone()[0]
                require(0 < unique <= 100 * batch, "Choose a nonempty input of at most 100 batches.")
                groups = []
                statements = []
                cursor = db.execute("SELECT id FROM ids ORDER BY rowid")
                while rows := cursor.fetchmany(batch):
                    values = [r[0] for r in rows]
                    groups.append(set(values))
                    sql = step["template"].replace(MARK, ",".join("'" + x + "'" for x in values))
                    statements.append(parse_script(sql)[0]["sql"])
                text = "\n;\n".join(statements)
                width = step.get("parallel",1) if len(groups)>1 else 1
                if width>1:
                    verified_width(step["url"], step.get("browser","edge"),width)
                    text = "-- autoweb:parallel start\n"+text+"\n;\n-- autoweb:parallel end\n"
                checked = parse_script(text)
                require(len(checked)==len(groups) and all(x["kind"]=="select" for x in checked),
                        "Check the lookup template.")
                path = Path(tmp)/"lookup.sql"
                path.write_bytes(text.encode("utf-8"))
                submitted()
                files = run_script(path,1000,Path(tmp)/"part.csv",each=True,silent=step.get("_silent",False),expected_steps=checked,parallel=width,
                                   expected_hash=hashlib.sha256(text.encode()).hexdigest(),
                                   url=step["url"],browser=step.get("browser","edge"),
                                   context={k:step[k] for k in ("database","catalog","schema")})
                counts = reconcile(db,files,groups,key,report,total,unique)
                return report, counts
        finally:
            db.close()


def reconcile(db, files, groups, key, report, total, unique):
    import json
    columns = None
    for file, expected in zip(files,groups,strict=True):
        seen = set()
        for row in iter_data(regular(file)):
            require(row.get(key) in expected and row[key] not in seen,
                    "Unexpected or duplicate ID. Check the batch and query.")
            seen.add(row[key])
            columns = columns or list(row)
            require(list(row)==columns and "match_status" not in row,
                    "Inconsistent results. Reserve match_status for reconciliation.")
            db.execute("INSERT INTO hits VALUES (?,?)",(row[key],json.dumps(row)))
        require(seen, "Empty batch. Review SQL Lab before treating results as missing.")
    matched = db.execute("SELECT count(*) FROM hits").fetchone()[0]
    counts = dict(rows=total,unique=unique,duplicates=total-unique,matched=matched,missing=unique-matched)

    def records():
        for ident, data in db.execute("""SELECT o.id,h.fields FROM original o
                                        LEFT JOIN hits h ON o.id=h.id ORDER BY o.rowid"""):
            record = json.loads(data) if data else {k:ident if k==key else "" for k in columns}
            yield {**record, "match_status":"matched" if data else "missing"}
    stream_workbook(report, records(), summary=counts)
    return counts
