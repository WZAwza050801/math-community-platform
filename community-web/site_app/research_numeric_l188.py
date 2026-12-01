"""Read numeric-literal hints only for the scanned source and draft version."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_numeric_scan_l188 import FORMAT


def numeric_available(path: Path | None) -> bool:
    if path is None:return False
    scanner=Path(__file__).resolve().parent.parent/'scripts'/'research_numeric_scan_l188.py'
    identity=hashlib.sha256(scanner.read_bytes()).hexdigest()
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute('SELECT format,scanner_sha256 FROM manifest').fetchall()==[(FORMAT,identity)]


def numeric_for(path: Path | None,uid: str,revision: int,source_hash: str,markdown: str) -> dict | None:
    if not numeric_available(path):return None
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('''SELECT missing_json,added_json FROM numeric_hints
            WHERE uid=? AND revision=? AND source_hash=? AND draft_hash=?''',
            (uid,revision,source_hash,hashlib.sha256((markdown or '').encode('utf-8')).hexdigest())).fetchone()
    if not row:return None
    result={}
    for name,raw in zip(('missing','added'),row):
        value=json.loads(raw)
        if not isinstance(value,list) or len(value)>1000 or any(not isinstance(n,str) or len(n)>128 or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',n) for n in value):
            raise ValueError('Invalid numeric hints')
        result[name]=value
    return result
