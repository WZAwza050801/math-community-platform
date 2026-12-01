"""Safely refresh an internal index from a verified, separately built candidate.

This is not the public archive importer. No user, discussion, event or review
tables are replaced. Removed source identities require separate reconciliation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.db import reindex
from site_app.problem_editorial_store import initialize, snapshot


TABLE_KEYS = {'problems': 'problem_uid', 'cards': 'card_uid', 'sources': 'id', 'research_meta': 'uid',
              'research_cards': 'id', 'research_events': 'id', 'research_macro_candidates': None}
SOURCE_TABLES = (*TABLE_KEYS, 'research_suggestions')


def _open(target: Path, candidate: Path, metadata: Path, writable: bool) -> sqlite3.Connection:
    paths = [p.resolve(strict=True) for p in (target, candidate, metadata)]
    if len(set(paths)) != 3:
        raise ValueError('Target, candidate and metadata must be separate files')
    db = sqlite3.connect(str(paths[0]) if writable else paths[0].as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.create_function('source_sha256', 1, lambda text: hashlib.sha256((text or '').encode('utf-8')).hexdigest(),
                       deterministic=True)
    db.execute('ATTACH DATABASE ? AS incoming', (paths[1].as_uri() + '?mode=ro',))
    db.execute('ATTACH DATABASE ? AS metadata', (paths[2].as_uri() + '?mode=ro',))
    if not writable:
        db.execute('PRAGMA query_only=ON')
    return db


def _number(db: sqlite3.Connection, sql: str) -> int:
    return db.execute(sql).fetchone()[0]


def _fingerprint(db: sqlite3.Connection) -> str:
    digest = hashlib.sha256()
    for table in SOURCE_TABLES:
        columns = [row[1] for row in db.execute(f'PRAGMA incoming.table_info("{table}")')]
        if not columns:
            raise ValueError(f'Candidate is missing table {table}')
        digest.update((table + '\n').encode())
        order = ','.join(str(i + 1) for i in range(len(columns)))
        for row in db.execute(f'SELECT * FROM incoming."{table}" ORDER BY {order}'):
            digest.update((json.dumps(tuple(row), ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
    return digest.hexdigest()


def _plan(db: sqlite3.Connection) -> dict:
    for schema in ('main', 'incoming', 'metadata'):
        if db.execute(f'PRAGMA {schema}.quick_check').fetchone()[0] != 'ok':
            raise ValueError(f'{schema} database failed integrity check')
    for table in SOURCE_TABLES:
        old = [row[1] for row in db.execute(f'PRAGMA main.table_info("{table}")')]
        new = [row[1] for row in db.execute(f'PRAGMA incoming.table_info("{table}")')]
        if not old or old != new:
            raise ValueError(f'Incompatible index schema: {table}')
    total = _number(db, 'SELECT count(*) FROM incoming.problems')
    matched = _number(db, '''SELECT count(*) FROM incoming.problems p
        JOIN incoming.research_meta rm ON rm.uid=p.problem_uid
        JOIN incoming.research_cards card ON card.id=rm.rep_card AND card.canonical_uid=p.problem_uid
            AND card.statement=p.statement
        JOIN metadata.source_statement_hash h ON h.canonical_uid=p.problem_uid AND h.card_id=rm.rep_card
            AND h.sha256=source_sha256(p.statement)
        JOIN metadata.canonical_problem cp ON cp.canonical_uid=p.problem_uid AND cp.rep_card_id=rm.rep_card''')
    meta_total = _number(db, 'SELECT count(*) FROM metadata.source_statement_hash')
    card_total = _number(db, 'SELECT count(*) FROM incoming.research_cards')
    card_meta_total = _number(db, 'SELECT count(*) FROM metadata.card_statement_hash')
    card_matched = _number(db, '''SELECT count(*) FROM incoming.research_cards c JOIN metadata.card_statement_hash h
        ON h.card_id=c.id AND h.canonical_uid IS c.canonical_uid AND h.sha256=source_sha256(c.statement)''')
    checks = {
        'candidate_total': total, 'candidate_verified': matched, 'metadata_total': meta_total,
        'candidate_cards': card_total, 'candidate_cards_verified': card_matched, 'metadata_cards': card_meta_total,
        'new_problems': _number(db, '''SELECT count(*) FROM incoming.problems n LEFT JOIN main.problems o
                                      ON o.problem_uid=n.problem_uid WHERE o.problem_uid IS NULL'''),
        'changed_statements': _number(db, '''SELECT count(*) FROM incoming.problems n JOIN main.problems o
                                      ON o.problem_uid=n.problem_uid WHERE n.statement IS NOT o.statement'''),
        'removed_problems': _number(db, '''SELECT count(*) FROM main.research_meta o LEFT JOIN incoming.research_meta n
                                      ON n.uid=o.uid WHERE n.uid IS NULL'''),
        'removed_cards': _number(db, '''SELECT count(*) FROM main.research_cards o LEFT JOIN incoming.research_cards n
                                      ON n.id=o.id WHERE n.id IS NULL'''),
        'removed_sources': _number(db, '''SELECT count(*) FROM main.sources o JOIN main.research_meta rm ON rm.uid=o.problem_uid
                                      LEFT JOIN incoming.sources n ON n.id=o.id WHERE o.id LIKE 'index-%' AND n.id IS NULL'''),
        'removed_events': _number(db, '''SELECT count(*) FROM main.research_events o LEFT JOIN incoming.research_events n
                                      ON n.id=o.id WHERE n.id IS NULL'''),
        'problem_collisions': _number(db, '''SELECT count(*) FROM incoming.problems n JOIN main.problems o ON o.problem_uid=n.problem_uid
                                      LEFT JOIN main.research_meta r ON r.uid=o.problem_uid WHERE r.uid IS NULL'''),
        'source_collisions': _number(db, '''SELECT count(*) FROM incoming.sources n JOIN main.sources o ON o.id=n.id
                                      WHERE o.problem_uid IS NOT n.problem_uid OR o.href IS NOT n.href''') +
                             _number(db, '''SELECT count(*) FROM incoming.sources n JOIN main.archive_source_identity o ON o.id=n.id
                                      WHERE o.problem_uid IS NOT n.problem_uid OR o.href IS NOT n.href'''),
    }
    checks['blocked'] = (total != matched or total != meta_total or card_total != card_matched or card_total != card_meta_total or any(checks[k] for k in
        ('removed_problems', 'removed_cards', 'removed_sources', 'removed_events', 'problem_collisions', 'source_collisions')))
    mismatched = 0
    for table in SOURCE_TABLES:
        columns = ([row[1] for row in db.execute(f'PRAGMA incoming.table_info("{table}")')]
                   if table != 'problems' else ['problem_uid', 'title', 'statement', 'assumptions', 'classifications'])
        names = ','.join(f'"{column}"' for column in columns)
        mismatched += _number(db, f'SELECT count(*) FROM (SELECT {names} FROM incoming."{table}" '
                                  f'EXCEPT SELECT {names} FROM main."{table}")')
    checks['candidate_rows_not_current'] = mismatched
    checks['fingerprint'] = _fingerprint(db)
    return checks


def preview(target: Path, candidate: Path, metadata: Path) -> dict:
    with closing(_open(target, candidate, metadata, False)) as db:
        db.execute('BEGIN')
        return _plan(db)


def _upsert(db: sqlite3.Connection, table: str, key: str, update: tuple[str, ...] | None = None) -> None:
    columns = [row[1] for row in db.execute(f'PRAGMA incoming.table_info("{table}")')]
    updates = update or tuple(column for column in columns if column != key)
    names = ','.join(f'"{name}"' for name in columns)
    assignments = ','.join(f'"{name}"=excluded."{name}"' for name in updates)
    db.execute(f'INSERT INTO main."{table}" ({names}) SELECT {names} FROM incoming."{table}" WHERE 1 '
               f'ON CONFLICT("{key}") DO UPDATE SET {assignments}')


def _check_metadata(path: Path) -> None:
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        row = db.execute('SELECT manifest_json FROM projection_manifest').fetchone()
        manifest = json.loads(row[0]) if row else {}
        if manifest.get('format') != 'research-metadata-v1' or manifest.get('scope') != 'internal':
            raise ValueError('Active metadata is not an internal research projection')


def _activate_metadata(target: Path, metadata: Path, active: Path) -> bool:
    if metadata.resolve(strict=True) == active.resolve(strict=True):
        return False
    temporary = active.with_name(f'.{active.name}.{secrets.token_hex(8)}.l188-pending')
    snapshot(metadata, temporary)
    os.chmod(temporary, 0o600)
    # Revalidate the exact file being activated against the committed site.
    _check_metadata(temporary)
    with closing(sqlite3.connect(target.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.create_function('source_sha256', 1, lambda text: hashlib.sha256((text or '').encode('utf-8')).hexdigest(),
                           deterministic=True)
        db.execute('ATTACH DATABASE ? AS metadata', (temporary.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        problems = _number(db, 'SELECT count(*) FROM main.research_meta')
        matched_problems = _number(db, '''SELECT count(*) FROM main.research_meta rm JOIN main.problems p ON p.problem_uid=rm.uid
            JOIN metadata.source_statement_hash h ON h.canonical_uid=rm.uid AND h.card_id=rm.rep_card
            AND h.sha256=source_sha256(p.statement)''')
        cards = _number(db, 'SELECT count(*) FROM main.research_cards')
        matched_cards = _number(db, '''SELECT count(*) FROM main.research_cards c JOIN metadata.card_statement_hash h
            ON h.card_id=c.id AND h.canonical_uid IS c.canonical_uid AND h.sha256=source_sha256(c.statement)''')
        if (problems != matched_problems or problems != _number(db, 'SELECT count(*) FROM metadata.source_statement_hash')
                or cards != matched_cards or cards != _number(db, 'SELECT count(*) FROM metadata.card_statement_hash')):
            raise ValueError('Metadata file does not match committed problem or card identities')
    os.replace(temporary, active)
    return True


def _apply_locked(target: Path, candidate: Path, metadata: Path, editorial: Path, backup_dir: Path,
                  active_metadata: Path | None = None) -> dict:
    paths = [p.resolve(strict=True) for p in (target, candidate, metadata, editorial)]
    if len(set(paths)) != 4:
        raise ValueError('All inputs must be separate files')
    if active_metadata:
        if active_metadata.is_symlink():
            raise ValueError('Active metadata must be a regular file, not a symbolic link')
        active_resolved = active_metadata.resolve(strict=True)
        if active_resolved in {paths[0], paths[1], paths[3]}:
            raise ValueError('Active metadata cannot replace the site, candidate or editorial store')
        _check_metadata(active_metadata)
    initial = preview(target, candidate, metadata)
    if initial['blocked']:
        raise ValueError('Candidate failed reconciliation: ' + json.dumps(initial, ensure_ascii=False))
    backup_dir = backup_dir.resolve()
    backup_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    snapshot(target, backup_dir / 'site.sqlite')
    snapshot(editorial, backup_dir / 'editorial.sqlite')
    if active_metadata:
        snapshot(active_metadata, backup_dir / 'metadata.sqlite')
    with closing(_open(target, candidate, metadata, True)) as db:
        db.execute('BEGIN IMMEDIATE')
        current = _plan(db)
        if current['blocked'] or current['fingerprint'] != initial['fingerprint']:
            raise ValueError('Candidate or target changed during preparation; no changes applied')
        db.execute('''CREATE TABLE IF NOT EXISTS research_import_batch (
            fingerprint TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
            summary_json TEXT NOT NULL)''')
        replayed = bool(db.execute('SELECT 1 FROM research_import_batch WHERE fingerprint=?', (current['fingerprint'],)).fetchone())
        if replayed and current['candidate_rows_not_current']:
            raise ValueError('Previously imported batch no longer matches the target; reconcile before replay')
        if not replayed:
            db.execute('''DELETE FROM research_macro_candidates WHERE uid IN (
                SELECT old.uid FROM research_meta old JOIN incoming.research_meta new ON new.uid=old.uid
                JOIN problems op ON op.problem_uid=old.uid JOIN incoming.problems np ON np.problem_uid=new.uid
                WHERE old.rep_card IS NOT new.rep_card OR op.statement IS NOT np.statement)''')
            _upsert(db, 'problems', 'problem_uid', ('title', 'statement', 'assumptions', 'classifications'))
            for table in ('research_meta', 'research_cards', 'research_events', 'cards', 'sources'):
                _upsert(db, table, TABLE_KEYS[table])
            db.execute('''INSERT OR IGNORE INTO archive_source_identity (id,problem_uid,href)
                          SELECT id,problem_uid,href FROM incoming.sources WHERE problem_uid IS NOT NULL''')
            db.execute('DELETE FROM research_suggestions')
            db.execute('INSERT INTO research_suggestions SELECT * FROM incoming.research_suggestions')
            db.execute('''INSERT OR REPLACE INTO research_macro_candidates SELECT * FROM incoming.research_macro_candidates''')
            reindex(db)
            db.execute('INSERT INTO research_import_batch(fingerprint,summary_json) VALUES (?,?)',
                       (current['fingerprint'], json.dumps(current, ensure_ascii=False)))
        db.commit()
    # Separate databases cannot share a crash-atomic commit. Hash checks prevent
    # stale drafts from being shown if this step is interrupted; replay repairs it.
    try:
        editorial_result = initialize(target, editorial)
    except Exception as exc:
        raise RuntimeError('Website update committed; resume editorial synchronization before enabling it') from exc
    activated = None
    if active_metadata:
        try:
            activated = _activate_metadata(target, metadata, active_metadata)
        except Exception as exc:
            raise RuntimeError('Website and editorial updates committed; resume metadata activation before enabling it') from exc
    return {**current, 'replayed': replayed, 'editorial': editorial_result, 'metadata_activated': activated,
            'backup_dir': str(backup_dir)}


def apply(target: Path, candidate: Path, metadata: Path, editorial: Path, backup_dir: Path,
          active_metadata: Path | None = None) -> dict:
    if target.is_symlink():
        raise ValueError('The target website database must not be a symbolic link')
    lock = target.resolve(strict=True).with_name('.' + target.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        return _apply_locked(target, candidate, metadata, editorial, backup_dir, active_metadata)
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('target', 'candidate', 'metadata', 'editorial'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--backup-dir', type=Path)
    parser.add_argument('--active-metadata', type=Path, help='Existing metadata file to back up and atomically replace')
    args = parser.parse_args()
    if args.apply and not args.backup_dir:
        parser.error('--apply requires a new --backup-dir')
    result = apply(args.target, args.candidate, args.metadata, args.editorial, args.backup_dir, args.active_metadata) if args.apply else preview(args.target, args.candidate, args.metadata)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
