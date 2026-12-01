"""Versioned reading drafts for unlinked cards; source archive remains read-only."""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import MARKER, digest, readonly


_COLUMNS = {'card_id', 'revision', 'source_hash', 'source_text', 'title', 'markdown', 'origin', 'provenance', 'saved_at'}


def draft_kind(provenance: str) -> str:
    try:
        value = json.loads(provenance)
        return value.get('kind', '') if isinstance(value, dict) else ''
    except (TypeError, ValueError):
        return ''


def is_title_only(provenance: str) -> bool:
    return draft_kind(provenance) == 'l188_external_exact_title_v1'


def reference_url(provenance: str) -> str | None:
    try:
        item = json.loads(provenance)
    except (ValueError, TypeError):
        return None
    if not isinstance(item, dict):
        return None
    repository, commit, path = (item.get('reference_repository'), item.get('reference_commit'), item.get('reference_path'))
    if item.get('kind') in ('l188_card_mirror_escape_v1', 'l188_card_mirror_escape_v2'):
        if (repository == '0bserver07/erdos-navigator'
                and commit == '6895cfc0d2e46dd990d1b234eeaf8f0f9c7e9a00'
                and path == 'data/erdos_problems.db'):
            return f'https://github.com/{repository}/blob/{commit}/{path}'
        return None
    if item.get('kind') != 'l188_card_reference_escape_v1':
        return None
    if (repository != 'google-deepmind/formal-conjectures' or not isinstance(commit, str)
            or not re.fullmatch(r'[0-9a-f]{40}', commit) or not isinstance(path, str)
            or not re.fullmatch(r'FormalConjectures/ErdosProblems/[1-9][0-9]{0,3}\.lean', path)):
        return None
    return f'https://github.com/{repository}/blob/{commit}/{path}'


def mirror_problem_url(provenance: str) -> str | None:
    if not reference_url(provenance):
        return None
    item = json.loads(provenance)
    number = item.get('reference_number')
    if item.get('kind') not in ('l188_card_mirror_escape_v1', 'l188_card_mirror_escape_v2') or type(number) is not int or not 1 <= number <= 9999:
        return None
    return f'https://www.erdosproblems.com/{number}'


def paper_macro_url(provenance: str) -> str | None:
    try:
        item = json.loads(provenance)
    except (ValueError, TypeError):
        return None
    if not isinstance(item, dict) or item.get('kind') != 'l188_card_source_macro_v1':
        return None
    arxiv = item.get('arxiv')
    if not isinstance(arxiv, str) or not re.fullmatch(r'(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})',arxiv,re.I):
        return None
    return f'https://arxiv.org/abs/{arxiv}'


def is_existing_topic_math(provenance: str) -> bool:
    try:
        value = json.loads(provenance)
        return (isinstance(value, dict) and
                ((value.get('kind') == 'l188_existing_card_simple_math_v1'
                  and value.get('previous_kind') == 'l188_existing_machine_topic_label_v1')
                 or (value.get('kind') == 'l188_existing_card_ascii_math_v1'
                     and value.get('machine_topic') is True)))
    except (TypeError, ValueError):
        return False


def initialize(path: Path) -> bool:
    path = Path(path).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('BEGIN IMMEDIATE')
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'editorial', 'editorial_history'} <= tables:
            raise ValueError('Expected an existing editorial database')
        exists = 'card_editorial_history' in tables
        if not exists:
            db.execute('''CREATE TABLE card_editorial_history(
                card_id TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL,
                source_text TEXT NOT NULL, title TEXT NOT NULL, markdown TEXT NOT NULL,
                origin TEXT NOT NULL CHECK(origin IN ('manual','machine')), provenance TEXT NOT NULL,
                saved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                PRIMARY KEY(card_id,revision))''')
        else:
            columns = {row[1] for row in db.execute('PRAGMA table_info(card_editorial_history)')}
            keys = [row[1] for row in sorted(db.execute('PRAGMA table_info(card_editorial_history)'), key=lambda row: row[5]) if row[5]]
            if columns != _COLUMNS or keys != ['card_id', 'revision']:
                raise ValueError('Unexpected card editorial schema')
        db.commit()
        return not exists


def read_card_draft(editorial: Path, card_id: str, source: str) -> dict | None:
    with closing(readonly(Path(editorial))) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('''SELECT * FROM card_editorial_history WHERE card_id=?
                            ORDER BY revision DESC LIMIT 1''', (card_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result['stale'] = result['source_hash'] != digest(source or '')
    result['title_only'] = is_title_only(result['provenance'])
    result['spaced_math'] = draft_kind(result['provenance']) in ('l188_external_spaced_math_v1','l188_external_spaced_notation_v1')
    result['topic_only'] = draft_kind(result['provenance']) == 'l188_machine_topic_label_v1'
    result['topic_simple_math'] = draft_kind(result['provenance']) == 'l188_topic_simple_math_v1'
    result['topic_paragraphs'] = draft_kind(result['provenance']) == 'l188_topic_paragraphs_v1'
    result['existing_machine_topic'] = draft_kind(result['provenance']) == 'l188_existing_machine_topic_label_v1'
    result['existing_topic_math'] = is_existing_topic_math(result['provenance'])
    result['reference_url'] = reference_url(result['provenance'])
    result['mirror_problem_url'] = mirror_problem_url(result['provenance'])
    result['paper_macro_url'] = paper_macro_url(result['provenance'])
    return result


def save_card_draft(site: Path, editorial: Path, card_id: str, source_hash: str, title: str,
                    markdown: str, origin: str, provenance: str, expected_revision: int) -> int:
    site, editorial = Path(site).resolve(strict=True), Path(editorial).resolve(strict=True)
    if site == editorial or not card_id or not title.strip() or not provenance.strip():
        raise ValueError('Invalid source, title or provenance')
    if origin not in ('manual', 'machine') or expected_revision < 0 or not markdown.startswith(MARKER + '\n## '):
        raise ValueError('Invalid draft format, origin or revision')
    with closing(sqlite3.connect(editorial.as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.as_uri() + '?mode=ro',))
        db.execute('BEGIN IMMEDIATE')
        source = db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?', (card_id,)).fetchone()
        if not source or source[1] is not None or digest(source[0] or '') != source_hash:
            raise ValueError('Card is missing, linked or its source has changed')
        previous = db.execute('''SELECT revision,source_hash,title,markdown,origin,provenance
            FROM card_editorial_history WHERE card_id=? ORDER BY revision DESC LIMIT 1''', (card_id,)).fetchone()
        revision = previous[0] if previous else 0
        if revision != expected_revision:
            if previous == (expected_revision + 1, source_hash, title, markdown, origin, provenance):
                db.commit()
                return revision
            raise ValueError('Card draft changed concurrently')
        revision += 1
        db.execute('''INSERT INTO card_editorial_history
            (card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
            VALUES(?,?,?,?,?,?,?,?)''',
            (card_id, revision, source_hash, source[0] or '', title, markdown, origin, provenance))
        db.commit()
        return revision


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('initialize')
    init.add_argument('editorial', type=Path)
    put = commands.add_parser('save')
    for name in ('site', 'editorial', 'markdown_file'):
        put.add_argument('--' + name.replace('_', '-'), type=Path, required=True)
    for name in ('card-id', 'source-hash', 'title', 'origin', 'provenance'):
        put.add_argument('--' + name, required=True)
    put.add_argument('--revision', type=int, required=True)
    args = parser.parse_args()
    if args.command == 'initialize':
        print('Card draft store initialized.' if initialize(args.editorial) else 'Card draft store already initialized.')
    else:
        print('Saved revision', save_card_draft(args.site, args.editorial, args.card_id, args.source_hash,
              args.title, args.markdown_file.read_text(encoding='utf-8'), args.origin, args.provenance, args.revision))


if __name__ == '__main__':
    main()
