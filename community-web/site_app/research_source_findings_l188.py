"""Append source-comparison findings bound to a problem and exact draft revision."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import digest, readonly

ARXIV = re.compile(r'(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?\Z', re.I)
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
MACRO_HISTORY_KINDS = frozenset(('source_macro_l186', 'source_macro_exact_l187',
    'source_macro_exact_l188', 'source_macro_exact_l188_batch_v1'))


def unpinned_macro_revisions(editorial: Path, uid: str, statement: str) -> list[dict]:
    """Return effective historical macro revisions lacking recorded pinned evidence."""
    with closing(readonly(editorial)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'editorial', 'editorial_history'} <= tables:
            return []
        current = db.execute('''SELECT revision,source_hash,draft_source_hash,in_source,markdown,provenance
            FROM editorial WHERE uid=?''', (uid,)).fetchone()
        if (not current or not current[3] or not current[4] or current[1] != digest(statement or '')
                or current[2] != current[1]):
            return []
        rows = db.execute('''SELECT revision,source_hash,markdown,provenance FROM editorial_history
            WHERE uid=? AND revision<=? ORDER BY revision''', (uid, current[0])).fetchall()
        if not rows or rows[-1] != (current[0], current[1], current[4], current[5]):
            return []
        pending = []
        for revision, source_hash, _, raw in rows:
            if source_hash != current[1]:
                continue
            try:
                value = json.loads(raw)
            except (TypeError, ValueError):
                continue
            if not isinstance(value, dict):
                continue
            kind = value.get('kind')
            if not isinstance(kind, str):
                continue
            if kind == 'l188_incomplete_macro_restore_v1':
                pending = []
            elif kind in MACRO_HISTORY_KINDS:
                evidence = value.get('paper_evidence')
                if not (isinstance(evidence, dict) and evidence.get('format') in
                        ('l188-arxiv-source-v1', 'research-pinned-class-evidence-v1')):
                    pending.append({'revision': revision, 'kind': kind, 'arxiv': value.get('arxiv'),
                                    'paper_sha256': value.get('paper_sha256') or value.get('source_sha256')})
        return pending


def has_unpinned_macro_history(editorial: Path, uid: str, statement: str) -> bool:
    return bool(unpinned_macro_revisions(editorial, uid, statement))


def _paper_hash(path: Path) -> str:
    result = hashlib.sha256()
    with path.resolve(strict=True).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def current_findings(editorial: Path, uid: str, statement: str) -> list[dict]:
    with closing(readonly(editorial)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='editorial_source_findings'").fetchone():
            return []
        rows = db.execute('''SELECT f.arxiv,f.paper_sha256,f.location,f.summary,f.created_at,f.revision,
                   (f.revision<>e.revision) AS stale
            FROM editorial_source_findings f JOIN editorial e ON e.uid=f.uid
            WHERE f.uid=? AND f.source_hash=? AND e.source_hash=f.source_hash AND e.in_source=1
              AND (COALESCE(e.markdown,'')='' OR e.draft_source_hash=e.source_hash)
            ORDER BY f.created_at,f.arxiv''', (uid, digest(statement or ''))).fetchall()
        return [dict(row) for row in rows]


def record(site: Path, editorial: Path, uid: str, revision: int, source_hash: str,
           arxiv: str, paper: Path, paper_hash: str, location: str, summary: str) -> bool:
    if (not uid or len(uid) > 128 or revision < 0 or not SHA256.fullmatch(source_hash)
            or not ARXIV.fullmatch(arxiv) or not SHA256.fullmatch(paper_hash)
            or not location.strip() or len(location) > 200 or not summary.strip() or len(summary) > 1000):
        raise ValueError('Invalid finding fields')
    if site.is_symlink() or editorial.is_symlink() or site.resolve(strict=True) == editorial.resolve(strict=True):
        raise ValueError('Site and editorial must be distinct non-symlink files')
    if _paper_hash(paper) != paper_hash:
        raise ValueError('Unexpected paper hash')
    target = site.resolve(strict=True)
    lock = target.with_name('.' + target.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True))) as db:
            db.execute('BEGIN IMMEDIATE')
            original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
            if not original or digest(original[0] or '') != source_hash:
                raise ValueError('Source statement changed')
            if not source.execute('SELECT 1 FROM sources WHERE problem_uid=? AND href=?',
                                  (uid, 'https://arxiv.org/abs/' + arxiv)).fetchone():
                raise ValueError('No matching paper link')
            row = db.execute('SELECT source_hash,draft_source_hash,revision,in_source,markdown FROM editorial WHERE uid=?', (uid,)).fetchone()
            if (not row or row[0] != source_hash or row[2] != revision or not row[3]
                    or (row[4] and row[1] != source_hash)):
                raise ValueError('Source or revision changed')
            if _paper_hash(paper) != paper_hash:
                raise ValueError('Unexpected paper hash')
            db.execute('''CREATE TABLE IF NOT EXISTS editorial_source_findings (
                uid TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL,
                arxiv TEXT NOT NULL, paper_sha256 TEXT NOT NULL, location TEXT NOT NULL, summary TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                PRIMARY KEY(uid,revision,arxiv,paper_sha256))''')
            old = db.execute('''SELECT source_hash,location,summary FROM editorial_source_findings
                WHERE uid=? AND revision=? AND arxiv=? AND paper_sha256=?''', (uid, revision, arxiv, paper_hash)).fetchone()
            values = (source_hash, location.strip(), summary.strip())
            if old and old != values:
                raise ValueError('A different finding already uses this evidence')
            if not old:
                db.execute('''INSERT INTO editorial_source_findings(uid,revision,source_hash,arxiv,paper_sha256,location,summary)
                    VALUES (?,?,?,?,?,?,?)''', (uid, revision, source_hash, arxiv, paper_hash, values[1], values[2]))
            db.commit()
            return not bool(old)
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
