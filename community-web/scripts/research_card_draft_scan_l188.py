"""Regenerable source-bound rendering scan of unlinked card reading versions."""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from scripts.research_format_pilot_l188 import _math_spans

FORMAT = 'research-card-draft-scan-l188-v2'


def syntax_flags(text: str) -> tuple[bool, bool]:
    try:
        spans = _math_spans(text)
    except ValueError:
        return True, False
    bare = any(not any(start <= match.start() < end for start, end in spans)
               for match in re.finditer(r'(?<!\\)\\[A-Za-z]{2,}', text))
    return False, bare


def scan(site: Path, editorial: Path, output: Path, batch_size: int = 200) -> dict:
    site, editorial, output = site.resolve(strict=True), editorial.resolve(strict=True), output.resolve()
    if len({site, editorial, output}) != 3 or not 1 <= batch_size <= 500:
        raise ValueError('Invalid scan paths or batch size')
    identity = renderer_sha256()
    scanned, counts = [], Counter()
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        cursor = db.execute('''SELECT c.id,c.statement,h.revision,h.source_hash,h.markdown,h.origin
            FROM source.research_cards c LEFT JOIN card_editorial_history h ON h.card_id=c.id
            AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
            WHERE c.canonical_uid IS NULL ORDER BY c.id''')
        while rows := cursor.fetchmany(batch_size):
            batch = []
            for uid, original, revision, source_hash, markdown, origin in rows:
                original = original or ''
                sha = digest(original)
                if revision is not None and source_hash == sha and isinstance(markdown, str):
                    text, kind = markdown, 'draft'
                    counts['draft'] += 1
                else:
                    text, kind = original, 'raw'
                    counts['raw'] += 1
                    if revision is not None:
                        counts['stale_draft'] += 1
                batch.append((uid, sha, revision if kind == 'draft' else 0, text, kind, (origin or '') if kind == 'draft' else ''))
            audits = render_many([(uid, revision, text) for uid, _, revision, text, _, _ in batch]) if batch else {}
            for uid, sha, revision, text, kind, origin in batch:
                audit = audits[uid]
                format_issue = kind == 'draft' and not text.startswith(MARKER + '\n## ')
                controls = bool(re.search(r'[\x00-\x08\x0b-\x1f\x7f]', text))
                syntax, bare = syntax_flags(text)
                counts['formula_flagged'] += bool(audit['fallbacks'] or audit['warning'])
                counts['format_flagged'] += bool(format_issue or controls)
                counts['syntax_flagged'] += syntax
                counts['bare_macro_flagged'] += bare
                counts['fallbacks'] += audit['fallbacks']
                scanned.append((uid, sha, revision, digest(text), kind, origin, audit['rendered'],
                                audit['fallbacks'], int(audit['warning']), int(format_issue), int(controls), int(syntax), int(bare)))
    if identity != renderer_sha256():
        raise ValueError('Renderer changed during audit')
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(output)) as db, db:
        db.execute('''CREATE TABLE card_draft_scan(card_id TEXT PRIMARY KEY,source_hash TEXT NOT NULL,
            revision INTEGER NOT NULL,content_hash TEXT NOT NULL,kind TEXT NOT NULL,origin TEXT NOT NULL,
            rendered INTEGER NOT NULL,fallbacks INTEGER NOT NULL,warning INTEGER NOT NULL,
            format_issue INTEGER NOT NULL,controls INTEGER NOT NULL,syntax_flag INTEGER NOT NULL,bare_macro_flag INTEGER NOT NULL)''')
        db.executemany('INSERT INTO card_draft_scan VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)', scanned)
        db.execute('CREATE TABLE scan_manifest(format TEXT NOT NULL,renderer_sha256 TEXT NOT NULL,created_at TEXT NOT NULL,examined INTEGER NOT NULL)')
        db.execute('INSERT INTO scan_manifest VALUES(?,?,?,?)', (FORMAT,identity,datetime.now(timezone.utc).isoformat(),len(scanned)))
    return {'examined':len(scanned), **dict(counts)}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('site','editorial','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--batch-size',type=int,default=200)
    args=parser.parse_args()
    print(json.dumps(scan(args.site,args.editorial,args.output,args.batch_size)))


if __name__=='__main__':
    main()
