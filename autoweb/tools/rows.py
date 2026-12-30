"""Incremental, validated CSV and JSON Lines files."""
import csv
import json
import math
import os
from pathlib import Path
import tempfile


def _record(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return row


def _number(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Expected a finite JSON number")
    return value


def parse_json(text):
    return json.loads(text, object_pairs_hook=_record, parse_float=_number, parse_constant=_number)


def validate_json_keys(value):
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("JSON object keys must be strings")
        value = value.values()
    elif not isinstance(value, (tuple, list)):
        return
    for child in value:
        validate_json_keys(child)


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _format(path):
    ext = path.suffix.lower()
    if ext not in (".csv", ".tsv", ".jsonl"):
        raise ValueError("Streaming requires CSV or JSONL")
    return ext


def _names(names):
    if not names or not all(isinstance(n, str) and n.strip() for n in names) or len(names) != len(set(names)):
        raise ValueError("Expected distinct, nonempty column names")


def iter_data(path):
    """Yield one record at a time. Reject malformed tables before losing columns."""
    path = Path(path)
    ext = _format(path)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if ext in (".csv", ".tsv"):
            reader = csv.reader(stream, strict=True, delimiter="\t" if ext == ".tsv" else ",")
            names = next((fields for fields in reader if fields), None)
            if not names:
                return
            _names(names)
            for fields in reader:
                if fields:
                    yield dict(zip(names, fields, strict=True))
        else:
            for line in stream:
                if line.strip():
                    row = parse_json(line)
                    if not isinstance(row, dict):
                        raise ValueError("Expected a JSON object per line")
                    yield row


def write_rows(path, rows, *, columns=None, required=(), key=None, expected_rows=None, safe_csv=False):
    """Write progressively to a temporary file, then replace the report on success."""
    path = Path(path)
    ext = _format(path)
    if columns is not None:
        _names(list(columns.keys()))
        _names(list(columns.values()))
    if isinstance(required, str):
        raise ValueError("Supply a sequence of required column names")
    if required:
        _names(required)
    if expected_rows is not None and (type(expected_rows) is not int or expected_rows < 0):
        raise ValueError("Expected a nonnegative row count")
    count, seen, names = 0, set(), None
    cell = csv_cell if safe_csv else lambda value: value
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False,
                                         encoding="utf-8", newline="") as stream:
            temp = Path(stream.name)
            writer = csv.writer(stream, delimiter="\t" if ext == ".tsv" else ",")
            for row in rows:
                count += 1
                if not isinstance(row, dict):
                    raise ValueError(f"Expected a record at row {count}")
                if any(row.get(k) is None or not str(row[k]).strip() for k in required):
                    raise ValueError(f"Missing required value at row {count}")
                if key is not None:
                    value = row.get(key)
                    if type(value) not in (int, str) or not str(value).strip() or value in seen:
                        raise ValueError(f"Missing, invalid or duplicate ID at row {count}")
                    seen.add(value)
                if columns is not None:
                    if not columns.keys() <= row.keys():
                        raise ValueError(f"Missing mapped column at row {count}")
                    row = {dest: row[src] for src, dest in columns.items()}
                if ext in (".csv", ".tsv"):
                    if names is None:
                        names = list(row)
                        _names(names)
                        headers = [cell(n) for n in names]
                        _names(headers)
                        writer.writerow(headers)
                    if row.keys() != set(names):
                        raise ValueError(f"Column mismatch at row {count}")
                    if any(isinstance(v, (dict, list, tuple, set, frozenset)) for v in row.values()):
                        raise ValueError(f"Expected scalar CSV fields at row {count}")
                    writer.writerow([cell(row[k]) for k in names])
                else:
                    validate_json_keys(row)
                    stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            if expected_rows is not None and count != expected_rows:
                raise ValueError(f"Expected {expected_rows} records, received {count}")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        return count
    finally:
        if temp:
            temp.unlink(missing_ok=True)
