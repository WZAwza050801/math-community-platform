"""Generate source-bound numeric literal discrepancy hints, not math judgments."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path

from site_app.problem_editorial_store import MARKER,digest,readonly

FORMAT='research-numeric-hints-l188-v2'
NUMBER=re.compile(r'(?<![0-9])(?:[0-9]+(?:\.[0-9]+)?)(?![0-9])')


def number_hints(source: str,draft: str) -> tuple[list[str],list[str]]:
    if len(source)>200000 or len(draft)>200000:raise ValueError('text_too_long')
    content=draft[len(MARKER):] if draft.startswith(MARKER+'\n') else draft
    before=set(NUMBER.findall(source));after=set(NUMBER.findall(content))
    if len(before)>1000 or len(after)>1000 or any(len(n)>128 for n in before|after):raise ValueError('too_many_numbers')
    return sorted(before-after),sorted(after-before)


def scan(site: Path,editorial: Path,output: Path) -> dict:
    site,editorial,output=site.resolve(strict=True),editorial.resolve(strict=True),output.resolve()
    if len({site,editorial,output})!=3:raise ValueError('Invalid paths')
    scanner=hashlib.sha256(Path(__file__).read_bytes()).hexdigest();rows=[];counts=Counter()
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN')
        cursor=db.execute('''SELECT e.uid,e.revision,e.source_hash,e.draft_source_hash,e.markdown,p.statement
            FROM editorial e LEFT JOIN source.problems p ON p.problem_uid=e.uid
            WHERE e.in_source=1 AND e.status IN ('draft','pending_review','reviewed') ORDER BY e.uid''')
        while batch:=cursor.fetchmany(500):
            for uid,revision,source_hash,draft_hash,markdown,source in batch:
                if source is None or source_hash!=digest(source) or draft_hash!=source_hash or not isinstance(markdown,str):
                    counts['source_or_draft_mismatch']+=1;continue
                try:missing,added=number_hints(source,markdown)
                except ValueError:
                    counts['limit']+=1;continue
                counts['scanned']+=1;counts['missing_hints']+=bool(missing);counts['added_hints']+=bool(added)
                counts['both_hints']+=bool(missing and added)
                rows.append((uid,revision,source_hash,digest(markdown),json.dumps(missing),json.dumps(added)))
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=scanner:raise ValueError('Scanner changed')
    fd=os.open(output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(output)) as db,db:
        db.execute('''CREATE TABLE numeric_hints(uid TEXT PRIMARY KEY,revision INTEGER NOT NULL,source_hash TEXT NOT NULL,
            draft_hash TEXT NOT NULL,missing_json TEXT NOT NULL,added_json TEXT NOT NULL)''')
        db.executemany('INSERT INTO numeric_hints VALUES(?,?,?,?,?,?)',rows)
        db.execute('CREATE TABLE manifest(format TEXT NOT NULL,scanner_sha256 TEXT NOT NULL,created_at TEXT NOT NULL,scanned INTEGER NOT NULL)')
        db.execute('INSERT INTO manifest VALUES(?,?,?,?)',(FORMAT,scanner,datetime.now(timezone.utc).isoformat(),len(rows)))
    return dict(counts)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('site','editorial','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();print(json.dumps(scan(args.site,args.editorial,args.output)))


if __name__=='__main__':main()
