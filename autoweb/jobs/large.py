"""Bounded-memory table validation, matching and comparison."""
import csv
from itertools import chain
import json
import sqlite3
import tempfile
from pathlib import Path

from ..tools.rows import csv_cell, iter_data, write_rows
from ..tools.sheets import stream_workbook, write_workbook
from .model import encode, require


def identifier(row, key):
    value = row.get(key)
    require(type(value) in (int,str) and str(value).strip(), "Missing or invalid ID in a table.")
    return encode(value)


def keep(db, key):
    require(db.execute("INSERT OR IGNORE INTO seen VALUES (?)",(key,)).rowcount==1,
            "Duplicate key in the input table.")


def rows(db, source, step, counts):
    required = step.get("required",[])
    if isinstance(required,str):
        required = [k.strip() for k in required.split(",") if k.strip()]
    key = step.get("key")
    mode = step.get("mode","left")
    right_columns = None
    if step["op"]=="match":
        for row in iter_data(step["file"]):
            token = identifier(row,key)
            require(db.execute("INSERT OR IGNORE INTO reference VALUES (?,?)",(token,encode(row))).rowcount,
                    "Duplicate key in the reference table.")
            if right_columns is None:
                right_columns = list(row)
            require(row.keys()==set(right_columns), "Reference columns changed.")
        require(right_columns,"The reference table is empty.")
    for row in iter_data(source):
        counts["input"] += 1
        require(all(row.get(k) is not None and str(row[k]).strip() for k in required),
                "A required value is missing.")
        if key:
            token = identifier(row,key)
            if not right_columns or mode=="changes":
                keep(db,token)
        if right_columns:
            found = db.execute("SELECT fields FROM reference WHERE id=?",(token,)).fetchone()
            other = json.loads(found[0]) if found else None
            counts["matched" if found else "missing"] += 1
            if mode=="changes":
                if found and found[0]==encode(row):
                    continue
                row = {"id":row[key],"change":"changed" if found else "added"}
            elif mode=="missing":
                if found:
                    continue
            else:
                if mode=="inner" and not found:
                    continue
                fields = {"match."+k:(other[k] if found else None) for k in right_columns if k!=key}
                require(row.keys().isdisjoint(fields), "A match column would be overwritten.")
                row.update(fields)
        counts["rows"] += 1
        yield row
    if right_columns and mode=="changes":
        for (token,) in db.execute("""SELECT r.id FROM reference r LEFT JOIN seen s ON r.id=s.id
                                     WHERE s.id IS NULL ORDER BY r.rowid"""):
            counts["rows"] += 1
            yield {"id":json.loads(token),"change":"removed"}
    require(counts["rows"]==step.get("expected",counts["rows"]), "Unexpected number of report rows.")


def empty_columns(source,step):
    """Retain the join schema when a delimited output contains no records."""
    if step.get("mode")=="changes":
        return ["id","change"]
    path = Path(source)
    if path.suffix.lower()==".jsonl":
        names = list(next(iter_data(path),{}))
    else:
        with path.open(encoding="utf-8-sig",newline="") as file:
            reader = csv.reader(file,strict=True,delimiter="\t" if path.suffix.lower()==".tsv" else ",")
            names = next((r for r in reader if r),[])
    if names and step.get("mode","left") in ("inner","left"):
        names.extend("match."+k for k in next(iter_data(step["file"])) if k!=step["key"])
    headers = [csv_cell(n) for n in names]
    require(len(set(headers))==len(headers), "A match column would be overwritten.")
    return headers


def process(source, step, output):
    counts = dict(input=0,rows=0,matched=0,missing=0)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        db = sqlite3.connect(Path(temp)/"work.db")
        try:
            db.executescript("""
                PRAGMA temp_store=FILE;
                CREATE TABLE reference(id TEXT PRIMARY KEY,fields TEXT);
                CREATE TABLE seen(id TEXT PRIMARY KEY);
            """)
            records = rows(db,source,step,counts)
            first = next(records,None)
            if first is None and step["op"]=="match":
                if output.suffix.lower()==".xlsx":
                    write_workbook(output,{"Summary":[counts]})
                elif output.suffix.lower() in (".csv",".tsv"):
                    names = empty_columns(source,step)
                    with output.open("x",encoding="utf-8",newline="") as file:
                        if names:
                            csv.writer(file,delimiter="\t" if output.suffix.lower()==".tsv" else ",").writerow(names)
                else:
                    output.touch(exist_ok=False)
                return counts
            if first is not None:
                records = chain((first,),records)
            if output.suffix.lower()==".xlsx":
                stream_workbook(output,records)
            else:
                write_rows(output,records,safe_csv=True)
        finally:
            db.close()
    return counts
