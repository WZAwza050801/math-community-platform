"""Create a regenerable, renderer-versioned audit of source-bound reading drafts."""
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
from site_app.research_math_hints_l188 import FORMAT as HINT_FORMAT, flags as hint_flags, rules_sha256


def scan(site: Path, editorial: Path, output: Path, batch_size: int = 200) -> dict:
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    if site == editorial or output.resolve() in (site, editorial) or not 1 <= batch_size <= 500:
        raise ValueError('Invalid scan paths or batch size')
    identity = renderer_sha256()
    scanned, hints, excluded = [], [], 0
    hint_identity = rules_sha256()
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        cursor = db.execute('''SELECT e.uid,e.revision,e.markdown,e.source_hash,e.draft_source_hash,p.statement
            FROM editorial e LEFT JOIN source.problems p ON p.problem_uid=e.uid
            WHERE e.in_source=1 AND e.status IN ('draft','reviewed','pending_review') ORDER BY e.uid''')
        while rows := cursor.fetchmany(batch_size):
            valid = []
            for uid, revision, markdown, source_hash, draft_hash, original in rows:
                if original is None or source_hash != digest(original) or draft_hash != source_hash:
                    excluded += 1
                else:
                    valid.append((uid, revision, markdown or '', source_hash))
            audits = render_many([(uid, rev, text) for uid, rev, text, _ in valid]) if valid else {}
            for uid, rev, text, source_hash in valid:
                audit = audits[uid]
                scanned.append((uid, rev, source_hash, digest(text), audit['rendered'], audit['fallbacks'], int(audit['warning'])))
                hints.append((uid, rev, source_hash, digest(text), *hint_flags(text)))
    if identity != renderer_sha256() or hint_identity != rules_sha256():
        raise ValueError('Renderer changed during audit')
    created = datetime.now(timezone.utc).isoformat()
    result = {'format': 'research-body-math-scan-l188-v1', 'created_at': created, 'renderer_sha256': identity,
              'examined': len(scanned), 'excluded_source_mismatch': excluded,
              'affected_records': sum(bool(row[5] or row[6]) for row in scanned),
              'fallbacks': sum(row[5] for row in scanned)}
    result.update(bare_ascii=sum(row[4] for row in hints), doubled_escape=sum(row[5] for row in hints),
                  hint_unparsed=sum(row[6] for row in hints))
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(output)) as db, db:
        db.execute('''CREATE TABLE body_math_scan(uid TEXT PRIMARY KEY, revision INTEGER NOT NULL,
                   source_hash TEXT NOT NULL, draft_sha256 TEXT NOT NULL, rendered INTEGER NOT NULL,
                   fallbacks INTEGER NOT NULL, warning INTEGER NOT NULL)''')
        db.executemany('INSERT INTO body_math_scan VALUES(?,?,?,?,?,?,?)', scanned)
        db.execute('''CREATE TABLE scan_manifest(format TEXT NOT NULL, renderer_sha256 TEXT NOT NULL,
                   created_at TEXT NOT NULL, examined INTEGER NOT NULL, affected INTEGER NOT NULL)''')
        db.execute('INSERT INTO scan_manifest VALUES(?,?,?,?,?)', (result['format'], identity, created,
                   result['examined'], result['affected_records']))
        db.execute('''CREATE TABLE body_math_hints(uid TEXT PRIMARY KEY,revision INTEGER NOT NULL,source_hash TEXT NOT NULL,
                   draft_sha256 TEXT NOT NULL,bare_ascii INTEGER NOT NULL,doubled_escape INTEGER NOT NULL,unparsed INTEGER NOT NULL)''')
        db.executemany('INSERT INTO body_math_hints VALUES(?,?,?,?,?,?,?)', hints)
        db.execute('CREATE TABLE hint_scan_manifest(format TEXT NOT NULL,rules_sha256 TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('INSERT INTO hint_scan_manifest VALUES(?,?,?)', (HINT_FORMAT, hint_identity, created))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('site', 'editorial', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--batch-size', type=int, default=200)
    args = parser.parse_args()
    print(json.dumps(scan(args.site, args.editorial, args.output, args.batch_size), ensure_ascii=False))


if __name__ == '__main__':
    main()
