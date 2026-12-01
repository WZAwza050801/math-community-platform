"""Audit unlinked card text with the shipped renderer without changing sources."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256


def scan(site: Path, output: Path, batch_size: int = 200) -> dict:
    site = site.resolve(strict=True)
    if output.resolve() == site or not 1 <= batch_size <= 500:
        raise ValueError('Invalid scan paths or batch size')
    identity = renderer_sha256()
    scanned = []
    with closing(readonly(site)) as db:
        db.execute('BEGIN')
        cursor = db.execute('''SELECT id, statement FROM research_cards
                               WHERE canonical_uid IS NULL ORDER BY id''')
        while rows := cursor.fetchmany(batch_size):
            batch = [(uid, text or '') for uid, text in rows]
            audits = render_many([(uid, 0, text) for uid, text in batch])
            for uid, text in batch:
                result = audits[uid]
                scanned.append((uid, digest(text), result['rendered'], result['fallbacks'], int(result['warning'])))
    if identity != renderer_sha256():
        raise ValueError('Renderer changed during audit')
    created = datetime.now(timezone.utc).isoformat()
    result = {'format': 'research-card-math-scan-l188-v1', 'created_at': created,
              'renderer_sha256': identity, 'examined': len(scanned),
              'affected_records': sum(bool(row[3] or row[4]) for row in scanned),
              'fallbacks': sum(row[3] for row in scanned)}
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(output)) as db, db:
        db.execute('''CREATE TABLE card_math_scan(card_id TEXT PRIMARY KEY, source_hash TEXT NOT NULL,
                   rendered INTEGER NOT NULL, fallbacks INTEGER NOT NULL, warning INTEGER NOT NULL)''')
        db.executemany('INSERT INTO card_math_scan VALUES(?,?,?,?,?)', scanned)
        db.execute('''CREATE TABLE scan_manifest(format TEXT NOT NULL, renderer_sha256 TEXT NOT NULL,
                   created_at TEXT NOT NULL, examined INTEGER NOT NULL, affected INTEGER NOT NULL)''')
        db.execute('INSERT INTO scan_manifest VALUES(?,?,?,?,?)',
                   (result['format'], identity, created, result['examined'], result['affected_records']))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--batch-size', type=int, default=200)
    args = parser.parse_args()
    print(json.dumps(scan(args.site, args.output, args.batch_size), ensure_ascii=False))


if __name__ == '__main__':
    main()
