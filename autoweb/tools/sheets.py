"""Multi-sheet Office Open XML and SQLite tables using the Python standard library."""
from pathlib import Path
import json
from itertools import chain, islice
from xml.sax.saxutils import escape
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


def _table(data):
    data = list(data)
    headers = list(dict.fromkeys(k for row in data for k in row))
    if not headers or not all(isinstance(h, str) and h for h in headers):
        raise ValueError("Supply at least one named column")
    return headers, [[row.get(k) for k in headers] for row in data]


def _worksheet(headers, rows):
    if len(headers) > 16384 or len(rows) >= 1048576:
        raise ValueError("Workbook exceeds Excel's sheet dimensions")
    sheet = ET.Element("worksheet", xmlns=MAIN)
    data = ET.SubElement(sheet, "sheetData")
    for i, record in enumerate([headers, *rows], 1):
        row = ET.SubElement(data, "row", r=str(i))
        for j, value in enumerate(record, 1):
            if isinstance(value, (dict, list, tuple, set, frozenset)):
                raise ValueError(f"Expected a scalar Excel field at row {i}")
            text = "" if value is None else str(value)
            if len(text) > 32767 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
                raise ValueError("Invalid Excel text cell")
            cell = ET.SubElement(row, "c", r=_column(j) + str(i), t="inlineStr")
            # Preserve IDs, whitespace and formula-looking text as literal strings.
            ET.SubElement(ET.SubElement(cell, "is"), "t", {"xml:space": "preserve"}).text = text
    xml = ET.tostring(sheet, encoding="utf-8", xml_declaration=True)
    if len(xml) > LIMIT:
        raise ValueError("Sheet exceeds supported size")
    return xml


def _stream_sheet(stream, records):
    stream.write(f'<worksheet xmlns="{MAIN}"><sheetData>'.encode())
    for i, record in enumerate(records, 1):
        cells = [f'<row r="{i}">']
        for j, v in enumerate(record, 1):
            text = "" if v is None else str(v)
            if (not isinstance(v, (str, int, float, type(None))) or len(text) > 32767
                    or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", text)):
                raise ValueError("Invalid Excel text cell")
            safe = escape(text).replace("\r", "&#13;")
            cells.append(f'<c r="{_column(j)}{i}" t="inlineStr"><is><t xml:space="preserve">{safe}</t></is></c>')
        stream.write(("".join(cells) + "</row>").encode())
    stream.write(b"</sheetData></worksheet>")


SHEET_ROWS = 1048575


def stream_workbook(path, records, *, summary=None):
    """Write literal text cells from a single-pass iterator, splitting at Excel's limit."""
    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        raise ValueError("Choose an XLSX file")
    rows = iter(records)
    first = next(rows, None)
    if not isinstance(first, dict) or not first or len(first)>16384 or not all(isinstance(k,str) and k.strip() for k in first):
        raise ValueError("Expected a row with named columns")
    headers = list(first)

    def values():
        for row in chain((first,), rows):
            if not isinstance(row,dict) or row.keys()!=first.keys():
                raise ValueError("Inconsistent columns")
            yield [row[key] for key in headers]

    def parts():
        if summary:
            yield "Summary", (list(summary), list(summary.values()))
        data = values()
        for i, head in enumerate(data, 1):
            yield "Data" if i==1 else f"Data {i}", chain((headers, head), islice(data, SHEET_ROWS-1))

    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        _write_book(temp, parts(), streaming=True)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _write_book(path, sheets, streaming=False):
    content = ET.Element("Types", xmlns="http://schemas.openxmlformats.org/package/2006/content-types")
    ET.SubElement(content, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(content, "Default", Extension="xml", ContentType="application/xml")
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    ET.SubElement(content, "Override", PartName="/xl/workbook.xml", ContentType=mime + "sheet.main+xml")
    root = ET.Element("workbook", {"xmlns": MAIN, "xmlns:r": REL})
    listing = ET.SubElement(root, "sheets")
    rels = ET.Element("Relationships", xmlns=PKG)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        for i, (name, rows) in enumerate(sheets if streaming else sheets.items(), 1):
            target = f"worksheets/sheet{i}.xml"
            ET.SubElement(listing, "sheet", {"name": name, "sheetId": str(i), "r:id": f"rId{i}"})
            ET.SubElement(rels, "Relationship", Id=f"rId{i}", Type=REL + "/worksheet", Target=target)
            ET.SubElement(content, "Override", PartName="/xl/" + target, ContentType=mime + "worksheet+xml")
            if streaming:
                with book.open("xl/" + target, "w", force_zip64=True) as stream:
                    _stream_sheet(stream, rows)
            else:
                book.writestr("xl/" + target, _worksheet(*_table(rows)))
        book.writestr("_rels/.rels", f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        book.writestr("[Content_Types].xml", ET.tostring(content))
        book.writestr("xl/workbook.xml", ET.tostring(root, encoding="utf-8"))
        book.writestr("xl/_rels/workbook.xml.rels", ET.tostring(rels))


def write_workbook(path, sheets):
    """Atomically replace an XLSX file with named worksheets of literal text cells."""
    path = Path(path)
    if path.suffix.lower() != ".xlsx" or not isinstance(sheets, dict) or not sheets:
        raise ValueError("Supply an XLSX path and a mapping of worksheet names to rows")
    seen = set()
    for name in sheets:
        if (not isinstance(name, str) or not name.strip() or len(name) > 31 or name.casefold() in seen
                or name.startswith("'") or name.endswith("'") or any(ord(c) < 32 or c in "[]:*?/\\" for c in name)):
            raise ValueError("Invalid or duplicate worksheet name")
        seen.add(name.casefold())
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        _write_book(temp, sheets)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _xml(book, name):
    if book.getinfo(name).file_size > LIMIT:
        raise ValueError("Oversized worksheet")
    raw = book.read(name)
    if b"<!DOCTYPE" in raw or b"\x00" in raw:
        raise ValueError("Unsupported XML encoding or DTD")
    return ET.fromstring(raw)


def _strings(cell):
    return "".join(el.text or "" for el in cell.iter(f"{{{MAIN}}}t"))


def _read_book(path, name=None):
    with zipfile.ZipFile(path) as book:
        sheets = _xml(book, "xl/workbook.xml").findall(".//{*}sheet")
        matches = sheets[:1] if name is None else [s for s in sheets if s.get("name", "").casefold() == name.casefold()]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous worksheet")
        rid = matches[0].get(f"{{{REL}}}id")
        rels = _xml(book, "xl/_rels/workbook.xml.rels")
        target = next(rel.get("Target") for rel in rels if rel.get("Id") == rid and rel.get("Type").endswith("/worksheet"))
        sheet = _xml(book, posixpath.normpath(posixpath.join("xl", target)).lstrip("/"))
        shared = [_strings(s) for s in _xml(book, "xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in book.namelist() else []
        headers, result = [], []
        for row in sheet.findall(".//{*}sheetData/{*}row"):
            fields = {}
            for cell in row.findall("{*}c"):
                # Excel often saves empty formatted cells beyond the data range.
                if not len(cell) and cell.get("s") is not None:
                    continue
                ref = re.fullmatch("([A-Z]+)[0-9]+", cell.get("r", ""))
                if not ref or ref[1] in fields:
                    raise ValueError("Invalid or duplicate cell reference")
                label = ref[1]
                text = cell.findtext("{*}v", "")
                if cell.get("t") == "s":
                    if not text.isdecimal() or int(text) >= len(shared):
                        raise ValueError("Invalid shared string index")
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


def read_sheet(path, sheet=None):
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return _read_book(path, sheet)
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM records")]
    finally:
        db.close()


def write_sheet(path, data):
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        return write_workbook(path, {"Records": data})
    headers, rows = _table(data)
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


if __name__ == "__main__":
    job = json.loads(sys.stdin.buffer.read())
    if "sheets" in job:
        write_workbook(job["path"], job["sheets"])
    elif "data" in job:
        write_sheet(job["path"], job["data"])
    else:
        print(json.dumps(read_sheet(job["path"], job.get("sheet"))))
