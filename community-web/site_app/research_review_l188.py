"""Private, append-only reviews attached to exact source and editorial revisions."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


KINDS = {'comment', 'needs_revision', 'consistent'}


def initialize(path: Path) -> None:
    path = path.resolve()
    if not path.parent.is_dir():
        raise ValueError('Review database directory must already exist')
    with path.open('xb'):
        pass
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''CREATE TABLE research_reviews (
            id INTEGER PRIMARY KEY, uid TEXT NOT NULL, actor_id TEXT NOT NULL,
            intent_id TEXT NOT NULL, payload_hash TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
            source_hash TEXT NOT NULL, draft_revision INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
            UNIQUE(actor_id,intent_id));
            CREATE INDEX research_reviews_uid ON research_reviews(uid,id);''')
        db.commit()
    # A newly initialized review store includes separate card reviews as well.
    from site_app.research_card_review_l188 import initialize_cards
    initialize_cards(path)


def payload_digest(uid: str, actor: str, intent: str, kind: str, body: str,
                   source_hash: str, revision: int) -> tuple[str, str]:
    body = body.strip()
    if (not uid or len(uid) > 128 or not actor or len(actor) > 128 or
            not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', intent) or kind not in KINDS or
            not body or len(body) > 5000 or not re.fullmatch(r'[0-9a-f]{64}', source_hash) or revision < 0):
        raise ValueError('请填写有效的审校意见，内容不得超过 5000 字。')
    payload = json.dumps([uid, kind, body, source_hash, revision], ensure_ascii=False, separators=(',', ':'))
    payload_hash = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    return body, payload_hash


def receipt(path: Path, uid: str, actor: str, intent: str, kind: str, body: str,
            source_hash: str, revision: int) -> int | None:
    _, payload_hash = payload_digest(uid, actor, intent, kind, body, source_hash, revision)
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        existing = db.execute('SELECT id,payload_hash FROM research_reviews WHERE actor_id=? AND intent_id=?',
                              (actor, intent)).fetchone()
        if existing and existing[1] != payload_hash:
            raise ValueError('此提交标识已用于不同意见，请重新打开页面。')
        return existing[0] if existing else None


def add(path: Path, uid: str, actor: str, intent: str, kind: str, body: str,
        source_hash: str, revision: int) -> tuple[int, bool]:
    body, payload_hash = payload_digest(uid, actor, intent, kind, body, source_hash, revision)
    with closing(sqlite3.connect(path.resolve(strict=True))) as db:
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT id,payload_hash FROM research_reviews WHERE actor_id=? AND intent_id=?',
                              (actor, intent)).fetchone()
        if existing:
            if existing[1] != payload_hash:
                raise ValueError('此提交标识已用于不同意见，请重新打开页面。')
            db.commit()
            return existing[0], True
        cursor = db.execute('''INSERT INTO research_reviews
            (uid,actor_id,intent_id,payload_hash,kind,body,source_hash,draft_revision)
            VALUES (?,?,?,?,?,?,?,?)''', (uid, actor, intent, payload_hash, kind, body, source_hash, revision))
        db.commit()
        return cursor.lastrowid, False


def list_for_problem(path: Path, uid: str) -> list[dict]:
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute('''SELECT id,actor_id,kind,body,source_hash,draft_revision,created_at
            FROM research_reviews WHERE uid=? ORDER BY id DESC LIMIT 100''', (uid,))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='New, private SQLite file')
    args = parser.parse_args()
    initialize(args.path)
    print('Review database initialized.')


if __name__ == '__main__':
    main()
