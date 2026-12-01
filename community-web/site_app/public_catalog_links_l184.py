"""Experimental associations between public snapshots and public discussions."""
from __future__ import annotations

import hashlib
import json


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS public_catalog_discussions_l184 (
        service_key TEXT NOT NULL, problem_id TEXT NOT NULL, projection_hash TEXT NOT NULL,
        topic_id INTEGER NOT NULL REFERENCES topics(id), actor_id TEXT NOT NULL REFERENCES users(forum_user_id),
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
        PRIMARY KEY(service_key,problem_id,projection_hash,topic_id,actor_id))''')
    columns = list(conn.execute('PRAGMA table_info(public_catalog_discussions_l184)'))
    fields = {row['name'] for row in columns}
    primary = [row['name'] for row in sorted((row for row in columns if row['pk']), key=lambda row: row['pk'])]
    foreign = {(row['from'], row['table'], row['to']) for row in conn.execute('PRAGMA foreign_key_list(public_catalog_discussions_l184)')}
    if (fields != {'service_key', 'problem_id', 'projection_hash', 'topic_id', 'actor_id', 'created_at', 'updated_at', 'active'}
            or primary != ['service_key', 'problem_id', 'projection_hash', 'topic_id', 'actor_id']
            or foreign != {('topic_id', 'topics', 'id'), ('actor_id', 'users', 'forum_user_id')}
            or any(not row['notnull'] for row in columns)):
        raise RuntimeError('Experimental public catalog link table is incompatible')


def projection_digest(item):
    raw = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def visible_links(conn, service_key, uid, digest):
    rows = conn.execute('''SELECT t.id,t.title FROM public_catalog_discussions_l184 l
        JOIN topics t ON t.id=l.topic_id AND t.author_id=l.actor_id
        JOIN communities c ON c.id=t.community_id
        JOIN posts p ON p.topic_id=t.id AND p.post_number=1 AND p.author_id=t.author_id
        WHERE l.service_key=? AND l.problem_id=? AND l.projection_hash=? AND l.active=1
        AND t.state='published' AND t.visibility='public' AND c.visibility='public' AND p.state='published'
        ORDER BY l.created_at,t.id LIMIT 100''', (service_key, uid, digest))
    return [{'topicId': row['id'], 'title': row['title']} for row in rows]
