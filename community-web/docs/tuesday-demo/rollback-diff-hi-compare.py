"""Experimental offline SQLite comparison. It never authorizes service or rollback."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct

MAX_ROW_BYTES = 25 * 1024 * 1024
MAX_DISTINCT_ROWS = 200_000


class ComparisonUnavailable(Exception):
    pass


def sidecars_present(path):
    return any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-shm", "-journal"))


def fingerprint(path):
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return stat.st_size, stat.st_mtime_ns, digest.digest()


def encode(value):
    if value is None:
        return b"n", b""
    if isinstance(value, int):
        return b"i", str(value).encode("ascii")
    if isinstance(value, float):
        return b"f", struct.pack(">d", value)
    if isinstance(value, str):
        return b"t", value.encode("utf-8")
    if isinstance(value, bytes):
        return b"b", value
    raise ComparisonUnavailable("unsupported value")


def row_digest(row):
    digest = hashlib.sha256()
    for value in row:
        kind, data = encode(value)
        digest.update(kind)
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.digest()


def rows(db, table):
    quoted = '"' + table.replace('"', '""') + '"'
    result = Counter()
    for row in db.execute(f"SELECT * FROM {quoted}"):
        result[row_digest(row)] += 1
        if len(result) > MAX_DISTINCT_ROWS:
            raise ComparisonUnavailable("row limit exceeded")
    return result


def open_snapshot(path, stack):
    if not path.is_file() or sidecars_present(path):
        raise ComparisonUnavailable("input unavailable or sidecar present")
    connection = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)))
    connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_ROW_BYTES)
    connection.enable_load_extension(False)
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA trusted_schema=OFF")
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ComparisonUnavailable("integrity check failed")
    connection.execute("BEGIN")
    return connection


def metadata(db):
    schema = db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name,tbl_name"
    ).fetchall()
    pragmas = tuple(db.execute(f"PRAGMA {name}").fetchone()[0] for name in (
        "application_id", "user_version", "encoding",
    ))
    tables = {row[1] for row in schema if row[0] == "table"}
    if not tables:
        raise ComparisonUnavailable("no tables")
    return schema, pragmas, tables


def compare(old_path, current_path):
    old, current = Path(old_path).resolve(strict=True), Path(current_path).resolve(strict=True)
    if os.path.samefile(old, current):
        raise ComparisonUnavailable("inputs must be separate files")
    if sidecars_present(old) or sidecars_present(current):
        raise ComparisonUnavailable("sidecar present")
    before = (fingerprint(old), fingerprint(current))
    with ExitStack() as stack:
        previous = open_snapshot(old, stack)
        latest = open_snapshot(current, stack)
        old_schema, old_pragmas, old_tables = metadata(previous)
        new_schema, new_pragmas, new_tables = metadata(latest)
        changes = {}
        for table in sorted(old_tables & new_tables):
            left, right = rows(previous, table), rows(latest, table)
            removed = sum((left - right).values())
            added = sum((right - left).values())
            if added or removed:
                changes[table] = {"snapshot_only_rows": removed, "current_only_rows": added}
    if sidecars_present(old) or sidecars_present(current):
        raise ComparisonUnavailable("sidecar appeared during comparison")
    if before != (fingerprint(old), fingerprint(current)):
        raise ComparisonUnavailable("input changed during comparison")
    schema_changed = old_schema != new_schema or old_pragmas != new_pragmas
    difference = schema_changed or bool(changes) or old_tables != new_tables
    return {
        "comparison": "different" if difference else "no_difference_detected",
        "schema_or_header_changed": schema_changed,
        "snapshot_only_tables": sorted(old_tables - new_tables),
        "current_only_tables": sorted(new_tables - old_tables),
        "table_row_changes": changes,
        "rollback_ready": False,
        "warning": "Experimental offline comparison only; never authorizes rollback.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", help="offline snapshot file")
    parser.add_argument("current", help="separate offline current-state snapshot file")
    args = parser.parse_args()
    try:
        result = compare(args.snapshot, args.current)
    except (OSError, sqlite3.Error, ComparisonUnavailable, ValueError):
        result = {"comparison": "unavailable", "rollback_ready": False,
                  "warning": "Input invalid, changing, too large, unsupported, or has SQLite sidecars."}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"no_difference_detected": 0, "different": 1, "unavailable": 2}[result["comparison"]]


if __name__ == "__main__":
    raise SystemExit(main())
