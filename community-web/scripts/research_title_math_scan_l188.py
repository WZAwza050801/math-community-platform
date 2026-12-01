"""Audit source and current reading titles with the website's math renderer."""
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
from site_app.research_aux_math_l188 import has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline, renderer_sha256

FORMAT = 'research-title-math-scan-l188-v1'
MACHINE_KINDS = {'machine_rewrite', 'json_escape_recovery', 'inline_double_escape_l187', 'json_math_opener_l187'}


def _damaged(title: str, status: str, provenance: str) -> bool:
    try:
        provenance = json.loads(provenance or '')
    except (TypeError, ValueError):
        provenance = None
    return has_damaging_control(title) or bool(
        status == 'pending_review' and isinstance(provenance, dict)
        and provenance.get('kind') in MACHINE_KINDS and (has_suspected_tex_tab(title) or has_suspected_tex_newline(title)))


def scan(site: Path, editorial: Path, output: Path, batch_size: int = 200) -> dict:
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    if site == editorial or output.resolve() in (site, editorial) or not 1 <= batch_size <= 500:
        raise ValueError('Invalid scan paths or batch size')
    if output.exists():
        raise FileExistsError(output)
    identity = renderer_sha256()
    scanned, problems, mismatch = [], 0, 0
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        cursor = db.execute('''SELECT p.problem_uid,p.title,p.statement,e.revision,e.title,e.source_hash,
                   e.draft_source_hash,e.status,e.in_source,e.provenance
            FROM source.problems p JOIN source.research_meta m ON m.uid=p.problem_uid
            LEFT JOIN editorial e ON e.uid=p.problem_uid ORDER BY p.problem_uid''')
        while rows := cursor.fetchmany(batch_size):
            jobs = []
            for uid, source_title, original, revision, title, source_hash, draft_hash, status, in_source, provenance in rows:
                problems += 1
                original_hash = digest(original or '')
                candidate = bool(revision is not None and in_source and status in ('draft', 'reviewed', 'pending_review'))
                current = bool(candidate and original is not None and source_hash == original_hash and draft_hash == source_hash)
                if candidate and not current:
                    mismatch += 1
                chosen = current and not _damaged(title or '', status, provenance)
                jobs.append((uid, 'source', 0, source_title or '', original_hash, int(not chosen)))
                if current:
                    jobs.append((uid, 'reading', revision, title or '', source_hash, int(chosen)))
            audits = render_many([(kind + ':' + uid, rev, title) for uid, kind, rev, title, _, _ in jobs])
            for uid, kind, rev, title, source_hash, selected in jobs:
                audit = audits[kind + ':' + uid]
                scanned.append((uid, kind, rev, source_hash, digest(title), selected, audit['rendered'],
                                audit['fallbacks'], int(audit['warning']),
                                json.dumps(audit['errors'], ensure_ascii=True),
                                json.dumps(audit['reasons'], ensure_ascii=True)))
    if identity != renderer_sha256():
        raise ValueError('Renderer changed during audit')
    result = {'format': FORMAT, 'created_at': datetime.now(timezone.utc).isoformat(),
              'renderer_sha256': identity, 'problems': problems, 'source_mismatch': mismatch,
              'reading_titles': sum(row[1] == 'reading' for row in scanned),
              'visible_affected': sum(bool(row[5] and (row[7] or row[8])) for row in scanned),
              'visible_fallbacks': sum(row[7] for row in scanned if row[5]),
              'source_affected': sum(bool(row[1] == 'source' and (row[7] or row[8])) for row in scanned),
              'reading_affected': sum(bool(row[1] == 'reading' and (row[7] or row[8])) for row in scanned)}
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(output)) as db, db:
        db.execute('''CREATE TABLE title_math_scan(uid TEXT NOT NULL,kind TEXT NOT NULL,revision INTEGER NOT NULL,
            source_hash TEXT NOT NULL,title_sha256 TEXT NOT NULL,selected INTEGER NOT NULL,rendered INTEGER NOT NULL,
            fallbacks INTEGER NOT NULL,warning INTEGER NOT NULL,errors_json TEXT NOT NULL,reasons_json TEXT NOT NULL,
            PRIMARY KEY(uid,kind))''')
        db.executemany('INSERT INTO title_math_scan VALUES(?,?,?,?,?,?,?,?,?,?,?)', scanned)
        db.execute('CREATE TABLE scan_manifest(format TEXT NOT NULL,renderer_sha256 TEXT NOT NULL,created_at TEXT NOT NULL,summary_json TEXT NOT NULL)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?,?,?)', (FORMAT, identity, result['created_at'], json.dumps(result)))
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
