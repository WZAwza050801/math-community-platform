"""Read-only audit of the raw canonical statement shown in the internal index."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import readonly
from site_app.research_aux_math_l188 import renderer_sha256


def analyze(site: Path, batch_size: int = 200) -> dict:
    if not 1 <= batch_size <= 500:
        raise ValueError('Invalid batch size')
    identity = renderer_sha256()
    results, scanned = [], []
    examined = rendered = fallbacks = warnings = 0
    with closing(readonly(site)) as db:
        db.execute('BEGIN')  # One consistent read, even if the index is refreshed elsewhere.
        cursor = db.execute("SELECT uid, variant FROM research_meta WHERE variant IS NOT NULL AND trim(variant) != '' ORDER BY uid")
        while rows := cursor.fetchmany(batch_size):
            audits = render_many([(uid, 0, variant) for uid, variant in rows])
            for uid, variant in rows:
                audit = audits[uid]
                examined += 1
                rendered += audit['rendered']
                fallbacks += audit['fallbacks']
                warnings += int(audit['warning'])
                value_hash = hashlib.sha256(variant.encode('utf-8')).hexdigest()
                scanned.append({'uid': uid, 'value_sha256': value_hash})
                if audit['fallbacks'] or audit['warning']:
                    results.append({'uid': uid, 'field': 'research_meta.variant',
                                    'value_sha256': value_hash,
                                    'rendered': audit['rendered'], 'fallbacks': audit['fallbacks'],
                                    'warning': audit['warning']})
    if identity != renderer_sha256():
        raise ValueError('Renderer changed during audit')
    return {'format': 'research-aux-math-scan-l188-v2', 'created_at': datetime.now(timezone.utc).isoformat(),
            'renderer_sha256': identity,
            'field': 'research_meta.variant', 'examined': examined, 'rendered': rendered,
            'fallbacks': fallbacks, 'warnings': warnings, 'affected_records': len(results), 'issues': results,
            'scanned': scanned}


def write_audit_db(report: dict, target: Path) -> None:
    if (report['renderer_sha256'] != renderer_sha256() or len(report['issues']) != report['affected_records']
            or len(report['scanned']) != report['examined']):
        raise ValueError('Audit report or renderer changed')
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(target)) as db, db:
        db.execute('CREATE TABLE variant_math_issue(uid TEXT PRIMARY KEY, value_sha256 TEXT NOT NULL, fallbacks INTEGER NOT NULL, warning INTEGER NOT NULL)')
        db.executemany('INSERT INTO variant_math_issue VALUES(?,?,?,?)',
                       [(row['uid'], row['value_sha256'], row['fallbacks'], row['warning']) for row in report['issues']])
        db.execute('CREATE TABLE variant_math_scan(uid TEXT PRIMARY KEY, value_sha256 TEXT NOT NULL)')
        db.executemany('INSERT INTO variant_math_scan VALUES(?,?)',
                       [(row['uid'], row['value_sha256']) for row in report['scanned']])
        db.execute('CREATE TABLE scan_manifest(format TEXT NOT NULL, renderer_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, examined INTEGER NOT NULL, affected INTEGER NOT NULL)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?,?,?,?)', (report['format'], report['renderer_sha256'],
                   report['created_at'], report['examined'], report['affected_records']))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True, help='New private JSON file')
    parser.add_argument('--audit-db', type=Path, help='New private, regenerable index of flagged variants')
    parser.add_argument('--batch-size', type=int, default=200)
    args = parser.parse_args()
    report = analyze(args.site, args.batch_size)
    if args.audit_db:
        write_audit_db(report, args.audit_db)
    fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key not in ('issues', 'scanned')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
