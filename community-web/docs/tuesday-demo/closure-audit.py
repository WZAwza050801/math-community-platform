"""Audit account closure on copies of the previously restored demo databases."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo'
source = root / 'demo-restore-v1'
private = json.loads((root / 'active/local-credentials.json').read_text(encoding='utf-8'))
temporary = tempfile.TemporaryDirectory(prefix='community-closure-audit-')
temp = Path(temporary.name).resolve(strict=True)
temp_root = Path(tempfile.gettempdir()).resolve(strict=True)
if temp.parent != temp_root or not temp.name.startswith('community-closure-audit-') or temp.is_symlink():
    raise RuntimeError('Unexpected temporary audit directory')
for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
    with closing(sqlite3.connect((source / name).resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as src:
        with closing(sqlite3.connect(temp / name)) as dst:
            src.backup(dst)

os.environ.update(SITE_ENV='staging', DEMO_FIXTURES='0', PROBLEM_RESEARCH_ACCESS='campus',
                  COMMUNITY_DB=str(temp / 'site.sqlite'), PROBLEM_EDITORIAL_DB=str(temp / 'editorial.sqlite'),
                  PROBLEM_METADATA_DB=str(temp / 'metadata.sqlite'), PROBLEM_REVIEW_DB=str(temp / 'reviews.sqlite'),
                  PUBLIC_ORIGIN='https://testserver', SESSION_SECRET=private['session_secret'])
for key in ('PROBLEM_BODY_AUDIT_DB', 'PROBLEM_VARIANT_AUDIT_DB'):
    os.environ.pop(key, None)

from fastapi.testclient import TestClient
from site_app.internal_archive import app

actor = 'demo-reviewer'
with closing(sqlite3.connect(temp / 'site.sqlite')) as db, db:
    before_posts = db.execute('SELECT count(*) FROM posts WHERE author_id=?', (actor,)).fetchone()[0]
    db.execute("INSERT INTO attachment_uploads(id,actor_id,intent_id,body_hash,content,name,media_type,created_at,expires_at) "
               "VALUES('closure-fixture',?,'closure-upload-01','fixture',X'4142','fixture.txt','text/plain',"
               "'2026-11-30T00:00:00Z','2999-01-01T00:00:00Z')", (actor,))
    db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) VALUES(?, 'closure-test', '合成组', 'closure-test', '2026-11-30')", (actor,))
    db.execute("INSERT OR REPLACE INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES(?,2,'closure-test','2026-11-30')", (actor,))
    db.execute("INSERT OR REPLACE INTO user_avatars(user_id,content,version) VALUES(?,X'4142',1)", (actor,))
    db.execute("INSERT INTO email_tokens(token,forum_user_id,purpose,expires_at) VALUES('closure-fixture-token',?,'verify','2999-01-01T00:00:00Z')", (actor,))
with closing(sqlite3.connect(temp / 'reviews.sqlite')) as db, db:
    before_reviews = db.execute('SELECT count(*) FROM research_reviews WHERE actor_id=?', (actor,)).fetchone()[0]
assert before_posts > 0 and before_reviews > 0

with TestClient(app, base_url='https://testserver') as client:
    login = client.post('/api/v1/auth/login', json={'email': actor + '@example.invalid', 'password': private['password']})
    assert login.status_code == 200
    result = client.post('/api/v1/account/closure', json={'email': actor + '@example.invalid',
        'password': private['password'], 'confirmation': '注销社区账号', 'intentId': 'closure-audit-0001'})
    assert result.status_code == 200 and result.json()['sessionsRevoked']
    assert client.get('/api/v1/me', follow_redirects=False).status_code == 401
    assert client.post('/api/v1/auth/login', json={'email': actor + '@example.invalid',
                                                    'password': private['password']}).status_code == 403
    other = client.post('/api/v1/auth/login', json={'email': 'demo-reader@example.invalid',
                                                    'password': private['password']})
    assert other.status_code == 200
    assert client.get('/users/demo-reviewer/avatar.png').status_code == 404
    assert all(item['id'] != 2 for item in client.get('/api/v1/me/bookmarks').json()['items'])
with closing(sqlite3.connect(temp / 'site.sqlite')) as db, db:
    closed, email, password_hash = db.execute('SELECT closed,email,password_hash FROM users WHERE forum_user_id=?', (actor,)).fetchone()
    post_count = db.execute('SELECT count(*) FROM posts WHERE author_id=?', (actor,)).fetchone()[0]
    session_count = db.execute('SELECT count(*) FROM sessions WHERE forum_user_id=?', (actor,)).fetchone()[0]
    staged_count = db.execute('SELECT count(*) FROM attachment_uploads WHERE actor_id=?', (actor,)).fetchone()[0]
    retained_bookmarks = db.execute('SELECT count(*) FROM topic_bookmarks WHERE user_id=?', (actor,)).fetchone()[0]
    retained_avatar = db.execute('SELECT count(*) FROM user_avatars WHERE user_id=? AND content IS NOT NULL', (actor,)).fetchone()[0]
    retained_tokens = db.execute('SELECT count(*) FROM email_tokens WHERE forum_user_id=?', (actor,)).fetchone()[0]
with closing(sqlite3.connect(temp / 'reviews.sqlite')) as db, db:
    review_count = db.execute('SELECT count(*) FROM research_reviews WHERE actor_id=?', (actor,)).fetchone()[0]
assert closed == 1 and email and password_hash and post_count == before_posts and review_count == before_reviews
assert session_count == 0 and staged_count == 0
assert retained_bookmarks and retained_avatar == 0 and retained_tokens == 0
if temp.is_symlink() or temp.resolve(strict=True).parent != temp_root:
    raise RuntimeError('Temporary audit directory changed before cleanup')
temporary.cleanup()
assert not temp.exists()
print(json.dumps({'closure': result.status_code, 'sessions_revoked': True, 'staged_uploads_removed': True,
                  'other_account_login': other.status_code, 'published_and_other_posts_retained': post_count,
                  'research_reviews_retained': review_count, 'email_retained': bool(email),
                  'password_hash_retained': bool(password_hash), 'bookmarks_retained': retained_bookmarks,
                  'current_avatar_bytes_removed_and_public_avatar_denied': retained_avatar == 0,
                  'email_tokens_retained': retained_tokens, 'temporary_copy_removed': True}, ensure_ascii=False))
