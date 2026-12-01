"""Create a private, checked backup of the isolated research site and review data."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from site_app.problem_editorial_store import snapshot
from site_app.research_refresh_l188 import _check_metadata

REQUIRED_TABLES = {
    'site.sqlite': {'problems', 'research_meta', 'research_cards', 'users'},
    'editorial.sqlite': {'editorial', 'editorial_history'},
    'metadata.sqlite': {'projection_manifest', 'source_statement_hash', 'card_statement_hash'},
    'reviews.sqlite': {'research_reviews'},
}


def _check_schema(path: Path, name: str) -> None:
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not REQUIRED_TABLES[name].issubset(tables):
            raise ValueError(f'Backup is missing required tables: {name}')


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _check_bindings(site: Path, metadata: Path) -> dict:
    _check_metadata(metadata)
    with closing(sqlite3.connect(site.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.create_function('source_sha256', 1, lambda text: hashlib.sha256((text or '').encode('utf-8')).hexdigest(),
                           deterministic=True)
        db.execute('ATTACH DATABASE ? AS metadata', (metadata.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('PRAGMA query_only=ON')
        problem_count = db.execute('SELECT count(*) FROM research_meta').fetchone()[0]
        matched_problems = db.execute('''SELECT count(*) FROM research_meta rm JOIN problems p ON p.problem_uid=rm.uid
            JOIN metadata.source_statement_hash h ON h.canonical_uid=rm.uid AND h.card_id=rm.rep_card
            AND h.sha256=source_sha256(p.statement)''').fetchone()[0]
        card_count = db.execute('SELECT count(*) FROM research_cards').fetchone()[0]
        matched_cards = db.execute('''SELECT count(*) FROM research_cards c JOIN metadata.card_statement_hash h
            ON h.card_id=c.id AND h.canonical_uid IS c.canonical_uid AND h.sha256=source_sha256(c.statement)''').fetchone()[0]
        if (problem_count != matched_problems or problem_count != db.execute('SELECT count(*) FROM metadata.source_statement_hash').fetchone()[0]
                or card_count != matched_cards or card_count != db.execute('SELECT count(*) FROM metadata.card_statement_hash').fetchone()[0]):
            raise ValueError('Backup site and metadata identities do not match')
    return {'problems': problem_count, 'cards': card_count}


def backup(site: Path, editorial: Path, metadata: Path, reviews: Path, output: Path) -> dict:
    paths = {'site.sqlite': site, 'editorial.sqlite': editorial, 'metadata.sqlite': metadata, 'reviews.sqlite': reviews}
    if any(path.is_symlink() for path in paths.values()):
        raise ValueError('Backup inputs must not be symbolic links')
    resolved = [path.resolve(strict=True) for path in paths.values()]
    if len(set(resolved)) != len(resolved):
        raise ValueError('Backup inputs must be distinct files')
    lock = resolved[0].with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        output.mkdir(mode=0o700, parents=False, exist_ok=False)
        start = datetime.now(timezone.utc).isoformat()
        files = {}
        for name, path in paths.items():
            dest = output / name
            snapshot(path, dest)
            os.chmod(dest, 0o600)
            _check_schema(dest, name)
            files[name] = {'sha256': _sha256(dest), 'bytes': dest.stat().st_size}
        counts = _check_bindings(output / 'site.sqlite', output / 'metadata.sqlite')
        result = {'format': 'research-backup-l188-v1', 'started_at': start,
                  'finished_at': datetime.now(timezone.utc).isoformat(), 'counts': counts,
                  'files': files, 'cross_database_atomic': False}
        temp = output / 'manifest.pending'
        with temp.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        os.chmod(temp, 0o600)
        os.replace(temp, output / 'manifest.json')
        return result
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()


def verify(bundle: Path) -> dict:
    with (bundle / 'manifest.json').open(encoding='utf-8') as stream:
        manifest = json.load(stream)
    names = ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite')
    if manifest.get('format') != 'research-backup-l188-v1' or set(manifest.get('files', {})) != set(names):
        raise ValueError('Invalid backup manifest')
    for name in names:
        path = bundle / name
        if path.is_symlink() or path.stat().st_size != manifest['files'][name]['bytes'] or _sha256(path) != manifest['files'][name]['sha256']:
            raise ValueError(f'Backup checksum mismatch: {name}')
        with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
            if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError(f'Backup integrity check failed: {name}')
        _check_schema(path, name)
    if _check_bindings(bundle / 'site.sqlite', bundle / 'metadata.sqlite') != manifest.get('counts'):
        raise ValueError('Backup count mismatch')
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('create')
    for name in ('site', 'editorial', 'metadata', 'reviews', 'output'):
        create.add_argument('--' + name, type=Path, required=True)
    check = commands.add_parser('verify')
    check.add_argument('bundle', type=Path)
    args = parser.parse_args()
    result = (backup(args.site, args.editorial, args.metadata, args.reviews, args.output)
              if args.command == 'create' else verify(args.bundle))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
