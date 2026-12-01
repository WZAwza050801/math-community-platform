"""Portable editorial drafts, kept separately from the source research archive."""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path


MARKER = '<!-- problem-markdown-v1 -->'


def digest(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def readonly(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    return db


def initialize(source: Path, editorial: Path) -> dict:
    source, editorial = Path(source).resolve(strict=True), Path(editorial).resolve()
    if source == editorial:
        raise ValueError('The editorial store must be separate from the source')
    if editorial.exists():
        with closing(readonly(editorial)) as existing:
            tables = {row[0] for row in existing.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'editorial', 'editorial_history'} <= tables:
                raise ValueError('Existing target is not an editorial store')
    editorial.parent.mkdir(parents=True, exist_ok=True)
    with closing(readonly(source)) as src, closing(sqlite3.connect(editorial)) as out:
        records = src.execute('SELECT problem_uid, statement FROM problems').fetchall()
        out.executescript('''
            CREATE TABLE IF NOT EXISTS editorial (
                uid TEXT PRIMARY KEY, source_hash TEXT NOT NULL, draft_source_hash TEXT,
                title TEXT NOT NULL DEFAULT '', markdown TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending', provenance TEXT NOT NULL DEFAULT '',
                revision INTEGER NOT NULL DEFAULT 0, in_source INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS editorial_history (
                uid TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL,
                title TEXT NOT NULL, markdown TEXT NOT NULL, status TEXT NOT NULL,
                provenance TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(uid, revision)
            );
            CREATE TABLE IF NOT EXISTS editorial_machine_review (
                uid TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL,
                model TEXT NOT NULL, verdict TEXT NOT NULL, notes TEXT NOT NULL, usage TEXT NOT NULL,
                reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(uid, revision, model)
            );
            CREATE TABLE IF NOT EXISTS editorial_math_audit (
                uid TEXT NOT NULL, revision INTEGER NOT NULL, rendered INTEGER NOT NULL,
                fallbacks INTEGER NOT NULL, warning INTEGER NOT NULL,
                audited_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY(uid, revision)
            );
        ''')
        new = changed = 0
        with out:
            out.execute('UPDATE editorial SET in_source=0')
            for uid, statement in records:
                source_hash = digest(statement or '')
                old = out.execute('SELECT source_hash, status FROM editorial WHERE uid=?', (uid,)).fetchone()
                if old is None:
                    out.execute('INSERT INTO editorial(uid,source_hash) VALUES (?,?)', (uid, source_hash))
                    new += 1
                else:
                    if old[0] != source_hash:
                        changed += 1
                    status = 'stale' if old[0] != source_hash and old[1] != 'pending' else old[1]
                    out.execute('UPDATE editorial SET source_hash=?,status=?,in_source=1 WHERE uid=?', (source_hash, status, uid))
            missing = out.execute('SELECT count(*) FROM editorial WHERE in_source=0').fetchone()[0]
        return {'new': new, 'changed': changed, 'missing': missing}


def save_draft(editorial: Path, uid: str, source_hash: str, title: str, markdown: str,
               provenance: str, expected_revision: int = 0, status: str = 'draft') -> None:
    if not title.strip() or not provenance.strip() or not markdown.startswith(MARKER + '\n## '):
        raise ValueError('A title, provenance and marked structured Markdown are required')
    if status not in ('draft', 'pending_review'):
        raise ValueError('Unsupported draft status')
    with closing(sqlite3.connect(Path(editorial).resolve(strict=True))) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT source_hash,revision,in_source FROM editorial WHERE uid=?', (uid,)).fetchone()
        if not row or row[0] != source_hash or row[1] != expected_revision or not row[2]:
            raise ValueError('Unknown, changed or concurrently edited source; reload before saving')
        revision = expected_revision + 1
        db.execute('''UPDATE editorial SET draft_source_hash=?,title=?,markdown=?,status=?,
                      provenance=?,revision=? WHERE uid=?''',
                   (source_hash, title, markdown, status, provenance, revision, uid))
        db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                      VALUES (?,?,?,?,?,?,?)''', (uid, revision, source_hash, title, markdown, status, provenance))


def get_article(editorial: Path, uid: str, statement: str) -> dict | None:
    with closing(readonly(Path(editorial))) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM editorial WHERE uid=?', (uid,)).fetchone()
        if not row or row['status'] not in ('draft', 'reviewed') or not row['in_source']:
            return None
        return dict(row) if row['draft_source_hash'] == digest(statement) else None


def snapshot(editorial: Path, target: Path) -> None:
    source, target = Path(editorial).resolve(strict=True), Path(target).resolve()
    if source == target or target.exists():
        raise ValueError('Backup target must be a new file')
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(readonly(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Backup integrity check failed')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('source', type=Path); init.add_argument('editorial', type=Path)
    backup = commands.add_parser('backup')
    backup.add_argument('editorial', type=Path); backup.add_argument('target', type=Path)
    put = commands.add_parser('save-draft')
    put.add_argument('editorial', type=Path); put.add_argument('uid'); put.add_argument('source_hash')
    put.add_argument('title'); put.add_argument('markdown_file', type=Path); put.add_argument('provenance')
    put.add_argument('--revision', type=int, default=0)
    args = parser.parse_args()
    if args.command == 'init':
        print(initialize(args.source, args.editorial))
    elif args.command == 'backup':
        snapshot(args.editorial, args.target)
        print('Backup complete')
    else:
        save_draft(args.editorial, args.uid, args.source_hash, args.title,
                   args.markdown_file.read_text(encoding='utf-8'), args.provenance, args.revision)
        print('Draft saved')


if __name__ == '__main__':
    main()
