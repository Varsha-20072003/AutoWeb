"""Single-sheet Office Open XML and SQLite tables using the Python standard library."""
from pathlib import Path
import json
import os
import posixpath
import re
import sqlite3
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
LIMIT = 32 * 1024 * 1024


def _column(index):
    label = ""
    while index:
        index, digit = divmod(index - 1, 26)
        label = chr(65 + digit) + label
    return label


def _write_book(path, headers, rows):
    if len(headers) > 16384 or len(rows) >= 1048576:
        raise ValueError("Workbook exceeds Excel's sheet dimensions")
    sheet = ET.Element("worksheet", xmlns=MAIN)
    data = ET.SubElement(sheet, "sheetData")
    for i, record in enumerate([headers, *rows], 1):
        row = ET.SubElement(data, "row", r=str(i))
        for j, value in enumerate(record, 1):
            text = "" if value is None else str(value)
            if len(text) > 32767 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
                raise ValueError("Invalid Excel text cell")
            cell = ET.SubElement(row, "c", r=_column(j) + str(i), t="inlineStr")
            # Preserve IDs, whitespace and formula-looking text as literal strings.
            ET.SubElement(ET.SubElement(cell, "is"), "t", {"xml:space": "preserve"}).text = text
    xml = ET.tostring(sheet, encoding="utf-8", xml_declaration=True)
    if len(xml) > LIMIT:
        raise ValueError("Sheet exceeds supported size")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("[Content_Types].xml", (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'))
        for name, kind, target in [("_rels/.rels", "officeDocument", "xl/workbook.xml"),
                                   ("xl/_rels/workbook.xml.rels", "worksheet", "worksheets/sheet1.xml")]:
            book.writestr(name, f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/{kind}" Target="{target}"/></Relationships>')
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets><sheet name="Records" sheetId="1" r:id="rId1"/></sheets></workbook>')
        book.writestr("xl/worksheets/sheet1.xml", xml)


def _xml(book, name):
    if book.getinfo(name).file_size > LIMIT:
        raise ValueError("Oversized worksheet")
    raw = book.read(name)
    if b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError("Unsupported XML encoding or DTD")
    return ET.fromstring(raw)


def _strings(cell):
    return "".join(el.text or "" for el in cell.iter(f"{{{MAIN}}}t"))


def _read_book(path):
    with zipfile.ZipFile(path) as book:
        rid = _xml(book, "xl/workbook.xml").find(".//{*}sheet").get(f"{{{REL}}}id")
        rels = _xml(book, "xl/_rels/workbook.xml.rels")
        target = next(rel.get("Target") for rel in rels if rel.get("Id") == rid and rel.get("Type").endswith("/worksheet"))
        sheet = _xml(book, posixpath.normpath(posixpath.join("xl", target)).lstrip("/"))
        shared = [_strings(s) for s in _xml(book, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in book.namelist() else []
        headers, result = [], []
        for row in sheet.findall(".//{*}sheetData/{*}row"):
            fields = {}
            for cell in row.findall("{*}c"):
                label = re.match("[A-Z]+", cell.get("r", "")).group()
                text = cell.findtext("{*}v", "")
                if cell.get("t") == "s":
                    text = shared[int(text)]
                elif cell.get("t") == "inlineStr":
                    text = _strings(cell)
                fields[label] = text
            if not fields:
                continue
            if not headers:
                headers = list(fields.items())
                if not all(fields.values()) or len(set(fields.values())) != len(fields):
                    raise ValueError("Expected unique, nonempty column names")
            else:
                if not fields.keys() <= dict(headers).keys():
                    raise ValueError("Cell has no header")
                result.append({name: fields.get(label, "") for label, name in headers})
        return result


def read_sheet(path):
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return _read_book(path)
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM records")]
    finally:
        db.close()


def write_sheet(path, data):
    path = Path(path)
    headers = list(dict.fromkeys(k for row in data for k in row))
    if not headers or not all(isinstance(h, str) and h for h in headers):
        raise ValueError("Supply at least one named column")
    rows = [[row.get(k) for k in headers] for row in data]
    if path.suffix.lower() != ".xlsx":
        db = sqlite3.connect(path)
        try:
            names = ", ".join('"' + h.replace('"', '""') + '"' for h in headers)
            placeholders = ",".join("?" for h in headers)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            db.execute("DROP TABLE IF EXISTS records")
            db.execute(f"CREATE TABLE records ({names})")
            db.executemany(f"INSERT INTO records VALUES ({placeholders})", rows)
            db.commit()
        finally:
            db.close()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        _write_book(temp, headers, rows)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    job = json.loads(sys.stdin.buffer.read())
    if "data" in job:
        write_sheet(job["path"], job["data"])
    else:
        print(json.dumps(read_sheet(job["path"])))
