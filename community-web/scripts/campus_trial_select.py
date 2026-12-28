"""Select a reproducible internal-trial candidate list from L188 read-only snapshots."""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

from site_app.research_aux_math_l188 import renderer_sha256

CJK = re.compile(r'[\u4e00-\u9fff]')
SECTION = re.compile(r'(?m)^###\s+\S')
SCAN_FORMAT = 'research-body-math-scan-l188-v1'


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def require_offline_snapshots(paths):
    for path in paths:
        if not path.is_file() or any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
            raise ValueError('inputs must be offline snapshots without SQLite sidecars')


def source_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {'http', 'https'} and bool(parsed.hostname) and not parsed.username and not parsed.password
    except (TypeError, ValueError):
        return False


def select(index: Path, editorial: Path, scan: Path, count: int = 2000, *, uids: list[str] | None = None) -> dict:
    requested = None
    if uids is not None:
        if (not uids or any(not isinstance(uid, str) or not uid or uid.strip() != uid or len(uid) > 128 for uid in uids)
                or len(set(uids)) != len(uids)):
            raise ValueError('explicit trial problem IDs must be nonempty and unique')
        requested, count = set(uids), len(uids)
    if not 1 <= count <= 2000:
        raise ValueError('count must be between 1 and 2000')
    paths = [Path(item).resolve(strict=True) for item in (index, editorial, scan)]
    if len(set(paths)) != 3 or any(path.is_symlink() for path in (index, editorial, scan)):
        raise ValueError('input databases must be distinct, regular files')
    require_offline_snapshots(paths)
    before = [sha256_file(path) for path in paths]
    with closing(sqlite3.connect(paths[0].as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('ATTACH DATABASE ? AS editorial_store', (paths[1].as_uri() + '?mode=ro',))
        db.execute('ATTACH DATABASE ? AS math_audit', (paths[2].as_uri() + '?mode=ro',))
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        manifests = db.execute('SELECT format,renderer_sha256 FROM math_audit.scan_manifest').fetchall()
        if manifests != [(SCAN_FORMAT, renderer_sha256())]:
            raise ValueError('scan was produced by a different renderer')
        with_sources = {uid for uid, href in db.execute(
            "SELECT problem_uid,href FROM sources WHERE title <> '' AND href <> ''") if source_url(href)}
        review_table = db.execute("SELECT 1 FROM editorial_store.sqlite_master WHERE type='table' AND name='editorial_machine_review'").fetchone()
        if not review_table:
            raise ValueError('machine-review evidence is missing')
        rows = db.execute('''SELECT p.problem_uid,p.statement,m.review_state,e.title,e.markdown,
                                    e.source_hash,e.draft_source_hash,e.revision,
                                    a.source_hash,a.draft_sha256,a.revision,a.fallbacks,a.warning
            FROM problems p JOIN research_meta m ON m.uid=p.problem_uid
            JOIN editorial_store.editorial e ON e.uid=p.problem_uid
            JOIN math_audit.body_math_scan a ON a.uid=p.problem_uid
            WHERE e.in_source=1 AND e.status='pending_review' AND m.review_state='draft'
            AND NOT EXISTS (SELECT 1 FROM editorial_store.editorial_machine_review r
                            WHERE r.uid=e.uid AND r.revision=e.revision AND r.verdict='needs_revision')
            ORDER BY p.problem_uid''')
        chosen = []
        for uid, statement, _, title, markdown, source_hash, draft_hash, revision, audit_source, audit_draft, audit_revision, fallbacks, warning in rows:
            if requested is not None and uid not in requested:
                continue
            if (uid not in with_sources or not statement or not title or not markdown or
                    any(ord(char) < 32 or ord(char) == 127 for char in title) or
                    len(CJK.findall(markdown)) < 40 or len(SECTION.findall(markdown)) < 2 or
                    fallbacks != 0 or warning != 0):
                continue
            actual_source = hashlib.sha256(statement.encode('utf-8')).hexdigest()
            actual_draft = hashlib.sha256(markdown.encode('utf-8')).hexdigest()
            if source_hash != actual_source or draft_hash != actual_source or audit_source != actual_source:
                continue
            if audit_revision != revision or audit_draft != actual_draft:
                continue
            chosen.append({'uid': uid, 'source_sha256': source_hash,
                           'draft_sha256': actual_draft, 'revision': revision})
            if len(chosen) == count:
                break
    if len(chosen) != count:
        if requested is not None:
            raise ValueError('ineligible or missing trial problem IDs: ' + ', '.join(sorted(requested - {item['uid'] for item in chosen})))
        raise ValueError(f'only {len(chosen)} eligible candidates found; {count} required')
    require_offline_snapshots(paths)
    if before != [sha256_file(path) for path in paths]:
        raise ValueError('an input database changed during selection')
    return {'format': 'campus-trial-candidates-v1', 'created_at': datetime.now(timezone.utc).isoformat(),
            'scope': 'internal_trial_candidate', 'mathematics_reviewed': False,
            'screening_is_not_content_or_copyright_approval': True,
            'renderer_sha256': manifests[0][1],
            'inputs': {name: {'name': path.name, 'sha256': digest} for name, path, digest in
                       zip(('index', 'editorial', 'scan'), paths, before)},
            'count': len(chosen), 'items': chosen, **({'selection_mode': 'explicit'} if requested is not None else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--editorial', type=Path, required=True)
    parser.add_argument('--scan', type=Path, required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--count', type=int, default=2000)
    selection.add_argument('--uid', action='append', help='Exact problem ID. Repeat to select multiple IDs.')
    args = parser.parse_args()
    print(json.dumps(select(args.index, args.editorial, args.scan, args.count, uids=args.uid), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
