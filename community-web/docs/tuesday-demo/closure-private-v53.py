"""Audit closure against new copies of four verified synthetic-demo databases."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3

from site_app.db import hash_password
from site_app.research_backup_l188 import verify

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/demo-restore-v2').resolve(strict=True)
TARGET = ROOT.parent / '_scratch/l184-closure-private-v53-v1'
FILES = ('site_app/main.py', 'site_app/internal_archive.py', 'site_app/writes.py', 'site_app/db.py')


def actor_posts(db, actor):
    rows = list(db.execute('SELECT id,topic_id,post_number,source_markdown,state,version FROM posts '
                           'WHERE author_id=? ORDER BY id', (actor,)))
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode('utf-8')).hexdigest(), len(rows)


def main():
    target = TARGET.resolve()
    if SOURCE == target or SOURCE in target.parents or target in SOURCE.parents:
        raise RuntimeError('Source and target must be separate')
    before_code = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    verify(SOURCE)
    target.mkdir(parents=True, exist_ok=False)
    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        with closing(sqlite3.connect((SOURCE / name).as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(target / name)) as copy:
                original.backup(copy)
    actor, other = 'demo-reviewer', 'demo-reader'
    password = secrets.token_urlsafe(20)
    aid, pending = 'file-' + 'f' * 32, 'file-' + 'e' * 32
    with sqlite3.connect(target / 'site.sqlite') as db:
        for account in (actor, other):
            assert db.execute('UPDATE users SET password_hash=?,email_verified=1,campus_eligible=1 WHERE forum_user_id=?',
                              (hash_password(password, secrets.token_hex(16)), account)).rowcount == 1
        db.execute('DELETE FROM sessions')
        before_posts, post_count = actor_posts(db, actor)
        post = db.execute("SELECT p.topic_id,p.post_number,t.community_id FROM posts p JOIN topics t ON t.id=p.topic_id "
                          "JOIN communities c ON c.id=t.community_id WHERE p.author_id=? AND p.state='published' "
                          "AND t.state='published' AND t.visibility='public' AND c.visibility='public' LIMIT 1", (actor,)).fetchone()
        assert post and post_count > 0
        db.execute("INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) "
                   "VALUES(?,?,?,'synthetic.txt','text/plain',?,'published')", (aid, post[0], post[1], b'synthetic-keep'))
        db.execute("INSERT INTO attachment_uploads(id,actor_id,intent_id,body_hash,content,name,media_type,created_at,expires_at,consumed_topic,consumed_post) "
                   "VALUES(?,?,?,'hash',NULL,'synthetic.txt','text/plain','2026','2999',?,?)", (aid, actor, 'closed-bound-file', post[0], post[1]))
        db.execute("INSERT INTO attachment_uploads(id,actor_id,intent_id,body_hash,content,name,media_type,created_at,expires_at) "
                   "VALUES(?,?,?,'hash',?,'pending.txt','text/plain','2026','2999')", (pending, actor, 'closed-pending-file', b'pending'))
        for account in (actor, other):
            db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) VALUES(?, 'closure-private', '合成收藏', 'closure-private', '2026')", (account,))
            db.execute("INSERT OR REPLACE INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES(?,?,'closure-private','2026')", (account, post[0]))
            db.execute("INSERT OR IGNORE INTO community_follows(user_id,community_id,created_at) VALUES(?,?,'2026')", (account, post[2]))
            db.execute('INSERT OR IGNORE INTO likes(user_id,topic_id,post_number) VALUES(?,?,?)', (account, post[0], post[1]))
        db.execute("INSERT OR IGNORE INTO user_follows(user_id,target_id,created_at) VALUES(?,?,'2026')", (other, actor))
    with sqlite3.connect(target / 'reviews.sqlite') as db:
        before_reviews = db.execute('SELECT count(*) FROM research_reviews WHERE actor_id=?', (actor,)).fetchone()[0]
        assert before_reviews > 0
    for key in list(os.environ):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_')):
            os.environ.pop(key, None)
    os.environ.update({'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'PROBLEM_RESEARCH_ACCESS': 'campus',
                       'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'COMMUNITY_DB': str(target / 'site.sqlite'),
                       'PROBLEM_EDITORIAL_DB': str(target / 'editorial.sqlite'),
                       'PROBLEM_METADATA_DB': str(target / 'metadata.sqlite'),
                       'PROBLEM_REVIEW_DB': str(target / 'reviews.sqlite'),
                       'SESSION_SECRET': secrets.token_urlsafe(48), 'PUBLIC_ORIGIN': 'https://testserver'})
    from fastapi.testclient import TestClient
    from site_app.internal_archive import app
    with TestClient(app, base_url='https://testserver') as client:
        assert client.post('/api/v1/auth/login', json={'email': actor + '@example.invalid', 'password': password}).status_code == 200
        closed = client.post('/api/v1/account/closure', json={'email': actor + '@example.invalid', 'password': password,
                             'confirmation': '注销社区账号', 'intentId': 'closure-private-v53'})
        assert closed.status_code == 200 and closed.json()['sessionsRevoked']
        assert client.get('/api/v1/me').status_code == 401
        assert client.post('/api/v1/auth/login', json={'email': other + '@example.invalid', 'password': password}).status_code == 200
        attachment = client.get('/api/v1/attachments/' + aid + '/content')
        assert attachment.status_code == 200 and attachment.content == b'synthetic-keep'
    with sqlite3.connect(target / 'site.sqlite') as db:
        after_posts, after_count = actor_posts(db, actor)
        assert (after_posts, after_count) == (before_posts, post_count)
        for table, column in (('topic_bookmarks', 'user_id'), ('bookmark_groups', 'user_id'),
                              ('community_follows', 'user_id'), ('user_follows', 'user_id'),
                              ('likes', 'user_id'), ('notifications', 'user_id'), ('blocks', 'blocker_id'),
                              ('attachment_uploads', 'actor_id'), ('sessions', 'forum_user_id')):
            assert db.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (actor,)).fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM topic_bookmarks WHERE user_id=?', (other,)).fetchone()[0] > 0
        assert db.execute('SELECT count(*) FROM user_follows WHERE user_id=? AND target_id=?', (other, actor)).fetchone()[0] == 1
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert not list(db.execute('PRAGMA foreign_key_check'))
        closed_state = db.execute('SELECT closed,email,password_hash,roles FROM users WHERE forum_user_id=?', (actor,)).fetchone()
        assert closed_state[0] == 1 and closed_state[1] and closed_state[2] and closed_state[3] == '[]'
    with sqlite3.connect(target / 'reviews.sqlite') as db:
        assert db.execute('SELECT count(*) FROM research_reviews WHERE actor_id=?', (actor,)).fetchone()[0] == before_reviews
    verify(SOURCE)
    after_code = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in FILES}
    if before_code != after_code:
        raise RuntimeError('Application code changed during audit')
    result = {'source': 'verified-v53-restore-v2', 'private_activity_removed': True,
              'published_posts_unchanged': post_count, 'published_attachment_preserved': True,
              'other_user_data_preserved': True, 'research_reviews_retained': before_reviews,
              'email_and_password_hash_retained': True, 'integrity_and_foreign_keys_ok': True,
              'source_sha256': before_code}
    with Path(__file__).with_name('closure-private-v53-v1-result.json').open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
