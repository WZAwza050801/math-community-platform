"""Import private machine review receipts without replacing drafts or human reviews."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import digest, readonly
from site_app.research_backup_l188 import backup

SHA = re.compile(r'[0-9a-f]{64}\Z')
WHEN = re.compile(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\Z')
TARGETED = 'l188-targeted:deepseek-flash:overline-v1'


def _prepare(bundle: dict, source: sqlite3.Connection, db: sqlite3.Connection) -> list[tuple[dict, bool]]:
    if not isinstance(bundle, dict) or bundle.get('format') != 'research-machine-review-l188-v1':
        raise ValueError('Invalid review bundle')
    items = bundle.get('items')
    if not isinstance(items, list) or len(items) > 1000:
        raise ValueError('Invalid review list')
    prepared, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Invalid review')
        uid, revision, usage = item.get('uid'), item.get('revision'), item.get('usage')
        if (not isinstance(uid, str) or not uid or len(uid) > 128 or uid in seen
                or not isinstance(revision, int) or isinstance(revision, bool) or revision < 0
                or any(not isinstance(item.get(k), str) or not SHA.fullmatch(item[k]) for k in ('source_hash', 'draft_sha256'))
                or item.get('model') not in ('deepseek-flash', TARGETED) or item.get('verdict') not in ('pass', 'needs_revision')
                or (item.get('model') == TARGETED and item.get('verdict') != 'needs_revision')
                or not isinstance(item.get('notes'), str) or len(item['notes']) > 2000
                or not isinstance(usage, dict) or len(json.dumps(usage)) > 10000
                or any(not isinstance(usage.get(k), int) or isinstance(usage[k], bool) or usage[k] < 0 for k in ('prompt_tokens', 'completion_tokens'))
                or not isinstance(item.get('reviewed_at'), str) or not WHEN.fullmatch(item['reviewed_at'])):
            raise ValueError('Invalid review fields')
        seen.add(uid)
        original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        current = db.execute('''SELECT revision,source_hash,draft_source_hash,markdown,status,in_source
                                FROM editorial WHERE uid=?''', (uid,)).fetchone()
        if (not original or digest(original[0] or '') != item['source_hash'] or not current
                or current[0] != revision or current[1] != item['source_hash'] or current[2] != item['source_hash']
                or digest(current[3] or '') != item['draft_sha256'] or current[4] not in ('pending_review', 'draft') or not current[5]):
            raise ValueError('Source or draft changed: ' + uid)
        existing = db.execute('''SELECT source_hash,verdict,notes,usage,reviewed_at FROM editorial_machine_review
                                 WHERE uid=? AND revision=? AND model=?''', (uid, revision, item['model'])).fetchone()
        already = False
        if existing:
            try:
                same_usage = json.loads(existing[3]) == usage
            except (TypeError, ValueError):
                same_usage = False
            if (existing[0] != item['source_hash'] or existing[1] != item['verdict'] or existing[2] != item['notes']
                    or not same_usage or existing[4] != item['reviewed_at']):
                raise ValueError('Conflicting existing review: ' + uid)
            already = True
        prepared.append((item, already))
    return prepared


def preview(bundle: dict, site: Path, editorial: Path) -> dict:
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db:
        source.execute('BEGIN')
        db.execute('BEGIN')
        rows = _prepare(bundle, source, db)
    return {'ready': sum(not already for _, already in rows), 'already_applied': sum(already for _, already in rows)}


def apply(bundle: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    preview(bundle, site, editorial)
    backup(site, editorial, metadata, reviews, backup_dir)
    if site.is_symlink() or editorial.is_symlink() or site.resolve(strict=True) == editorial.resolve(strict=True):
        raise ValueError('Invalid inputs')
    lock = site.resolve().with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True))) as db:
            source.execute('BEGIN')
            db.execute('BEGIN IMMEDIATE')
            rows = _prepare(bundle, source, db)
            for item, already in rows:
                if not already:
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage,reviewed_at)
                        VALUES(?,?,?,?,?,?,?,?)''', (item['uid'], item['revision'], item['source_hash'], item['model'],
                        item['verdict'], item['notes'], json.dumps(item['usage'], sort_keys=True), item['reviewed_at']))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not already for _, already in rows), 'already_applied': sum(already for _, already in rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bundle', 'site', 'editorial'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    with args.bundle.open(encoding='utf-8') as stream:
        bundle = json.load(stream)
    if args.apply:
        if not (args.metadata and args.reviews and args.backup_dir):
            parser.error('--apply requires --metadata, --reviews and --backup-dir')
        result = apply(bundle, args.site, args.editorial, args.metadata, args.reviews, args.backup_dir)
    else:
        result = preview(bundle, args.site, args.editorial)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
