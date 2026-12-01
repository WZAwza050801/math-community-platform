"""Append-only, source-versioned reviews of individual research cards."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.research_review_l188 import payload_digest


def draft_content_hash(title: str, markdown: str) -> str:
    content = json.dumps([title, markdown], ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def _payload(card_id, actor, intent, kind, body, source_hash, revision, draft_hash):
    if type(revision) is not int or revision < 0 or (revision == 0 and draft_hash != '') or (
            revision > 0 and (not isinstance(draft_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', draft_hash))):
        raise ValueError('题卡审校版本无效，请重新打开页面。')
    body, original = payload_digest(card_id, actor, intent, kind, body, source_hash, revision)
    if revision:
        original = hashlib.sha256(('card-draft-review-v1\0' + original + '\0' + draft_hash).encode('ascii')).hexdigest()
    return body, original


def initialize_cards(path: Path) -> bool:
    path = path.resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_reviews'").fetchone():
            raise ValueError('Expected an existing research review database')
        exists = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_card_reviews'").fetchone())
        if not exists:
            db.execute('''CREATE TABLE research_card_reviews (
                id INTEGER PRIMARY KEY, card_id TEXT NOT NULL, actor_id TEXT NOT NULL,
                intent_id TEXT NOT NULL, payload_hash TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
                source_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                UNIQUE(actor_id,intent_id))''')
            db.execute('CREATE INDEX research_card_reviews_card ON research_card_reviews(card_id,id)')
        columns = {row[1] for row in db.execute('PRAGMA table_info(research_card_reviews)')}
        legacy = {'id','card_id','actor_id','intent_id','payload_hash','kind','body','source_hash','created_at'}
        if columns != legacy:
            raise ValueError('Unexpected card review schema')
        draft_exists = bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_card_draft_reviews'").fetchone())
        if not draft_exists:
            db.execute('''CREATE TABLE research_card_draft_reviews (
                id INTEGER PRIMARY KEY, card_id TEXT NOT NULL, actor_id TEXT NOT NULL,
                intent_id TEXT NOT NULL, payload_hash TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
                source_hash TEXT NOT NULL, draft_revision INTEGER NOT NULL, draft_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                UNIQUE(actor_id,intent_id))''')
            db.execute('CREATE INDEX research_card_draft_reviews_card ON research_card_draft_reviews(card_id,id)')
        draft_columns = {row[1] for row in db.execute('PRAGMA table_info(research_card_draft_reviews)')}
        if draft_columns != legacy | {'draft_revision','draft_hash'}:
            raise ValueError('Unexpected draft review schema')
        for table in ('research_card_reviews', 'research_card_draft_reviews'):
            indexes = [row[1] for row in db.execute(f'PRAGMA index_list({table})') if row[2]]
            if not any([r[0] for r in db.execute('SELECT name FROM pragma_index_info(?) ORDER BY seqno', (name,))] == ['actor_id','intent_id'] for name in indexes):
                raise ValueError('Card review idempotency constraint is missing')
        db.commit()
        return not exists or not draft_exists


def _existing(db, actor, intent, revision, payload_hash):
    original = db.execute('SELECT id,payload_hash FROM research_card_reviews WHERE actor_id=? AND intent_id=?', (actor,intent)).fetchone()
    draft = db.execute('SELECT id,payload_hash FROM research_card_draft_reviews WHERE actor_id=? AND intent_id=?', (actor,intent)).fetchone()
    row = draft if revision else original
    if (original and draft) or (original and revision) or (draft and not revision) or (row and row[1] != payload_hash):
        raise ValueError('此提交标识已用于不同意见，请重新打开页面。')
    return row[0] if row else None


def card_receipt(path: Path, card_id: str, actor: str, intent: str, kind: str, body: str, source_hash: str,
                 revision: int = 0, draft_hash: str = '') -> int | None:
    _, payload_hash = _payload(card_id, actor, intent, kind, body, source_hash, revision, draft_hash)
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        return _existing(db, actor, intent, revision, payload_hash)


def add_card(path: Path, card_id: str, actor: str, intent: str, kind: str, body: str, source_hash: str,
             revision: int = 0, draft_hash: str = '') -> tuple[int,bool]:
    body, payload_hash = _payload(card_id, actor, intent, kind, body, source_hash, revision, draft_hash)
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('BEGIN IMMEDIATE')
        old = _existing(db, actor, intent, revision, payload_hash)
        if old is not None:
            db.commit()
            return old, True
        if revision:
            cursor = db.execute('''INSERT INTO research_card_draft_reviews(card_id,actor_id,intent_id,payload_hash,kind,body,source_hash,draft_revision,draft_hash)
                                   VALUES(?,?,?,?,?,?,?,?,?)''', (card_id,actor,intent,payload_hash,kind,body,source_hash,revision,draft_hash))
        else:
            cursor = db.execute('''INSERT INTO research_card_reviews(card_id,actor_id,intent_id,payload_hash,kind,body,source_hash)
                                   VALUES(?,?,?,?,?,?,?)''', (card_id,actor,intent,payload_hash,kind,body,source_hash))
        db.commit()
        return cursor.lastrowid, False


def list_for_card(path: Path, card_id: str) -> list[dict]:
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute('''SELECT id,actor_id,kind,body,source_hash,created_at,0 AS draft_revision,'' AS draft_hash
            FROM research_card_reviews WHERE card_id=? UNION ALL
            SELECT id,actor_id,kind,body,source_hash,created_at,draft_revision,draft_hash
            FROM research_card_draft_reviews WHERE card_id=? ORDER BY created_at DESC,id DESC LIMIT 100''', (card_id,card_id))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path,help='Existing private review SQLite (backup first)')
    args=parser.parse_args()
    print('Card reviews initialized or updated.' if initialize_cards(args.path) else 'Card reviews already initialized.')


if __name__=='__main__':main()
