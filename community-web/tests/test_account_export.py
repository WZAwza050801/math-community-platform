import re
import sqlite3
import base64
import io
import json
import threading
import zipfile

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'account-export.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'account-export-isolated-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200


def form(client):
    page = client.get('/account/export')
    assert page.status_code == 200
    fields = {key: re.search(fr'name="{key}" value="([^"]+)"', page.text).group(1)
              for key in ('csrf', 'handle')}
    return {**fields, 'password': 'fixture-password'}


def test_export_requires_fresh_password_and_limits_attempts(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    missing = client.post('/account/export', data={**fields, 'password': ''})
    assert missing.status_code == 401 and missing.headers['cache-control'] == 'private, no-store'
    for _ in range(9):
        bad = client.post('/account/export', data={**fields, 'password': 'incorrect-password'})
        assert bad.status_code == 401 and 'incorrect-password' not in bad.text
    assert client.post('/account/export', data=fields).status_code == 429
    login(client, 'qiao.bei@outside.example')
    assert client.post('/account/export', data=form(client)).status_code == 200


def test_password_change_during_export_does_not_return_snapshot(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    original = account_export.build_export

    def change_password(conn, user, research_path=None):
        data = original(conn, user, research_path)
        with sqlite3.connect(path) as other:
            other.execute("UPDATE users SET password_hash='changed' WHERE forum_user_id=?", (user['forum_user_id'],))
        return data

    monkeypatch.setattr(account_export, 'build_export', change_password)
    response = client.post('/account/export', data=fields)
    assert response.status_code == 409 and response.headers['cache-control'] == 'private, no-store'
    assert 'lin.an@campus.example' not in response.text


def test_export_is_owned_bounded_and_uncached(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        own_id = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other_id = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        db.execute("UPDATE users SET bio='OWN-EXPORT-MARKER' WHERE forum_user_id=?", (own_id,))
        db.execute("UPDATE users SET bio='OTHER-PRIVATE-MARKER' WHERE forum_user_id=?", (other_id,))
        db.execute("INSERT INTO reports(id,reporter_id,topic_id,post_number,rule_code,note,state,version,intent_id,created_at) "
                   "VALUES('export-other',?,102,1,'rule','OTHER-REPORT-MARKER','pending',1,'other-report','2026-01-01')", (other_id,))
    response = client.post('/account/export', data=fields)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'private, no-store'
    assert response.headers['content-disposition'] == 'attachment; filename="community-data.json"'
    data = response.json()
    assert data['format'] == 'community-personal-data-v1'
    assert data['scope']['profile']['email'] == 'lin.an@campus.example'
    assert data['scope']['profile']['bio'] == 'OWN-EXPORT-MARKER'
    assert 'OTHER-PRIVATE-MARKER' not in response.text and 'OTHER-REPORT-MARKER' not in response.text
    assert 'password_hash' not in response.text and 'csrf' not in response.text and 'fixture-password' not in response.text
    assert 'attachment_bytes' in data['omitted'] and 'research_review_database' in data['omitted']
    with sqlite3.connect(path) as db:
        for post in data['scope']['posts']:
            assert db.execute('SELECT author_id FROM posts WHERE topic_id=? AND post_number=?',
                              (post['topic_id'], post['post_number'])).fetchone()[0] == own_id


def test_export_only_provably_original_own_news_drafts(client):
    login(client, 'lin.an@campus.example')
    payload = {'title': '本人新闻原稿', 'summary': '自己的摘要', 'body': 'OWN-NEWS-ORIGINAL',
               'sourceName': '本人来源', 'sourceUrl': 'https://example.test/export-own-news',
               'intentId': 'export-own-news-01'}
    own = client.post('/api/v1/news/submissions', json=payload)
    assert own.status_code == 200 and own.json()['duplicate'] is False
    assert client.post('/api/v1/news/submissions', json={**payload, 'intentId': 'export-own-news-02'}).json()['duplicate']
    login(client, 'qiao.bei@outside.example')
    duplicate = client.post('/api/v1/news/submissions', json={**payload, 'intentId': 'export-other-duplicate'})
    assert duplicate.status_code == 200 and duplicate.json()['duplicate'] is True
    other = client.post('/api/v1/news/submissions', json={**payload, 'title': '他人投稿', 'body': 'OTHER-NEWS-PRIVATE',
                        'sourceUrl': 'https://example.test/export-other-news', 'intentId': 'export-other-news-01'})
    assert other.status_code == 200
    other_export = client.post('/account/export', data=form(client))
    assert other_export.status_code == 200
    assert 'OWN-NEWS-ORIGINAL' not in other_export.text
    assert [draft['body'] for draft in other_export.json()['scope']['original_news_drafts']] == ['OTHER-NEWS-PRIVATE']
    login(client, 'lin.an@campus.example')
    own_export = client.post('/account/export', data=form(client))
    assert own_export.status_code == 200
    drafts = own_export.json()['scope']['original_news_drafts']
    assert len(drafts) == 1 and drafts[0]['body'] == 'OWN-NEWS-ORIGINAL'
    assert drafts[0]['news_id'] == own.json()['newsId']
    assert 'OTHER-NEWS-PRIVATE' not in own_export.text
    assert 'news_submissions' in own_export.json()['omitted']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        actor = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        db.execute("INSERT INTO intents(actor_id,action,intent_id,body_hash,response_json) "
                   "VALUES(?,'submit-news','bad-news-receipt','hash','{bad json')", (actor,))
    corrupt = client.post('/account/export', data=form(client))
    assert corrupt.status_code == 200 and len(corrupt.json()['scope']['original_news_drafts']) == 1
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE news SET body='EDITOR-PRIVATE-REVISION', version=2 WHERE id=?", (own.json()['newsId'],))
    revised = client.post('/account/export', data=form(client))
    assert revised.status_code == 200 and revised.json()['scope']['original_news_drafts'] == []
    assert 'EDITOR-PRIVATE-REVISION' not in revised.text


def test_news_draft_change_during_export_rejects_the_snapshot(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    payload = {'title': '投稿', 'summary': '摘要', 'body': 'ORIGINAL-NEWS-SECRET',
               'sourceName': '来源', 'sourceUrl': 'https://example.test/export-news-race',
               'intentId': 'export-news-race-01'}
    response = client.post('/api/v1/news/submissions', json=payload)
    assert response.status_code == 200
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    original = account_export.build_export
    changed = False

    def revise_after_read(conn, user, research_path=None):
        nonlocal changed
        data = original(conn, user, research_path)
        if not changed:
            with sqlite3.connect(path) as other:
                other.execute("UPDATE news SET body='EDITED-NEWS-SECRET', version=2 WHERE id=?",
                              (response.json()['newsId'],))
            changed = True
        return data

    monkeypatch.setattr(account_export, 'build_export', revise_after_read)
    result = client.post('/account/export', data=form(client))
    assert result.status_code == 409 and result.headers['cache-control'] == 'private, no-store'
    assert 'ORIGINAL-NEWS-SECRET' not in result.text and 'EDITED-NEWS-SECRET' not in result.text


def test_news_draft_proof_detects_unversioned_change_and_preserves_legacy_receipts(client):
    login(client, 'lin.an@campus.example')
    payload = {'title': '本人待审稿', 'summary': '摘要', 'body': 'ORIGINAL-NEWS-PROOF',
               'sourceName': '来源', 'sourceUrl': 'https://example.test/export-proof',
               'intentId': 'export-news-proof-01'}
    submitted = client.post('/api/v1/news/submissions', json=payload)
    assert submitted.status_code == 200
    assert '_original_news_sha256' not in submitted.text
    assert client.post('/api/v1/news/submissions', json=payload).json() == submitted.json()
    initial = client.post('/account/export', data=form(client)).json()
    assert initial['scope']['original_news_drafts'][0]['content_integrity'] == 'verified'
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        db.execute("UPDATE news SET body='UNVERSIONED-PRIVATE-CHANGE' WHERE id=?", (submitted.json()['newsId'],))
    modified = client.post('/account/export', data=form(client))
    assert modified.status_code == 200 and modified.json()['scope']['original_news_drafts'] == []
    assert 'UNVERSIONED-PRIVATE-CHANGE' not in modified.text
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO intents(actor_id,action,intent_id,body_hash,response_json) "
                   "SELECT actor_id,action,'legacy-conflict','hash',json_remove(response_json,'$._original_news_sha256') "
                   "FROM intents WHERE action='submit-news' AND intent_id=?", (payload['intentId'],))
    ambiguous = client.post('/account/export', data=form(client)).json()
    assert ambiguous['scope']['original_news_drafts'] == []
    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM intents WHERE action='submit-news' AND intent_id='legacy-conflict'")
        db.execute("UPDATE news SET body='ORIGINAL-NEWS-PROOF' WHERE id=?", (submitted.json()['newsId'],))
        db.execute("UPDATE intents SET response_json=json_set(response_json,'$._original_news_sha256',NULL) "
                   "WHERE action='submit-news' AND intent_id=?", (payload['intentId'],))
    invalid = client.post('/account/export', data=form(client)).json()
    assert invalid['scope']['original_news_drafts'] == []
    with sqlite3.connect(path) as db:
        db.execute("UPDATE intents SET response_json=json_remove(response_json,'$._original_news_sha256') "
                   "WHERE action='submit-news' AND intent_id=?", (payload['intentId'],))
    legacy = client.post('/account/export', data=form(client)).json()
    assert legacy['scope']['original_news_drafts'][0]['content_integrity'] == 'legacy_unverified'


def seed_export_attachments(client):
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        post = db.execute('SELECT topic_id,post_number FROM posts WHERE author_id=? LIMIT 1', (own,)).fetchone()
        assert post
        db.execute("UPDATE posts SET state='published',source_markdown='[replyview]own[/replyview]' "
                   "WHERE topic_id=? AND post_number=?", post)
        db.execute("UPDATE topics SET state='published',visibility='public' WHERE id=?", (post[0],))
        db.execute("UPDATE communities SET visibility='public' WHERE id=(SELECT community_id FROM topics WHERE id=?)", (post[0],))
        for key, owner, state, binding in [('a', own, 'published', True), ('b', other, 'published', True),
                                           ('c', own, 'withdrawn', True), ('d', own, 'published', False)]:
            aid = 'file-' + key * 32
            db.execute("INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) "
                       "VALUES(?,?,?,'../unsafe.txt','text/plain',?,?)", (aid, *post, key.encode(), state))
            if binding:
                db.execute("INSERT INTO attachment_uploads(id,actor_id,intent_id,body_hash,content,name,media_type,"
                           "created_at,expires_at,consumed_topic,consumed_post) VALUES(?,?,?,?,NULL,?,?,?, ?,?,?)",
                           (aid, owner, 'export-' + key, 'hash', '../unsafe.txt', 'text/plain',
                            '2026-01-01', '2027-01-01', *post))
    return post


def test_optional_attachment_archive_contains_only_proven_accessible_own_files(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    seed_export_attachments(client)
    response = client.post('/account/export', data={**fields, 'includeAttachments': '1'})
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'private, no-store'
    assert response.headers['content-disposition'] == 'attachment; filename="community-data.zip"'
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        aid = 'file-' + 'a' * 32
        assert set(archive.namelist()) == {'community-data.json', 'attachments/' + aid}
        assert archive.read('attachments/' + aid) == b'a'
        data = json.loads(archive.read('community-data.json'))
        assert data['scope']['attachment_files'][0]['name'] == '../unsafe.txt'
        assert data['scope']['attachment_files'][0]['path'] == 'attachments/' + aid
        assert 'other_attachment_bytes' in data['omitted']
    normal = client.post('/account/export', data=fields)
    assert normal.status_code == 200 and 'attachment_bytes' in normal.json()['omitted']


def test_attachment_archive_limit_and_forum_unavailable_fail_closed(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    seed_export_attachments(client)
    monkeypatch.setattr(account_export, 'MAX_ATTACHMENT_BYTES', 0)
    too_large = client.post('/account/export', data={**fields, 'includeAttachments': '1'})
    assert too_large.status_code == 413 and 'community-data.zip' not in too_large.headers.get('content-disposition', '')
    monkeypatch.setattr(account_export, 'MAX_ATTACHMENT_BYTES', 1)
    assert client.post('/account/export', data={**fields, 'includeAttachments': '1'}).status_code == 200
    monkeypatch.setattr(account_export, 'MAX_ATTACHMENT_BYTES', 100)
    unavailable = client.post('/account/export', data={**fields, 'includeAttachments': '1'}, headers={'x-demo-forum': 'down'})
    assert unavailable.status_code == 503 and unavailable.headers['cache-control'] == 'private, no-store'
    invalid = client.post('/account/export', data={**fields, 'includeAttachments': 'invalid'})
    assert invalid.status_code == 422
    monkeypatch.setattr(account_export, 'MAX_ATTACHMENT_FILES', 0)
    assert client.post('/account/export', data={**fields, 'includeAttachments': '1'}).status_code == 413
    login(client, 'qiao.bei@outside.example')
    changed_account = client.post('/account/export', data={**fields, 'includeAttachments': '1'})
    assert changed_account.status_code == 403 and not changed_account.content.startswith(b'PK')


def test_attachment_archive_accepts_one_full_20mib_file(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    seed_export_attachments(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE attachments SET content=zeroblob(?) WHERE id=?", (20 * 1024 * 1024, 'file-' + 'a' * 32))
    response = client.post('/account/export', data={**fields, 'includeAttachments': '1'})
    assert response.status_code == 200
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        item = archive.getinfo('attachments/file-' + 'a' * 32)
        assert item.file_size == 20 * 1024 * 1024 and item.compress_type == zipfile.ZIP_STORED


def test_slow_attachment_export_does_not_block_other_requests(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    seed_export_attachments(client)
    entered, release = threading.Event(), threading.Event()
    original = account_export.build_attachment_export
    first = True

    def slow_build(conn, user, forum_ok):
        nonlocal first
        if first:
            first = False
            entered.set()
            assert release.wait(10)
        return original(conn, user, forum_ok)

    monkeypatch.setattr(account_export, 'build_attachment_export', slow_build)
    outputs = {}
    exporter = threading.Thread(target=lambda: outputs.setdefault('export', client.post(
        '/account/export', data={**fields, 'includeAttachments': '1'})))
    exporter.start()
    probe = None
    try:
        assert entered.wait(5)
        probe = threading.Thread(target=lambda: outputs.setdefault('health', client.get('/health/live')))
        probe.start()
        probe.join(3)
        responsive = not probe.is_alive()
    finally:
        release.set()
        exporter.join(10)
        if probe:
            probe.join(10)
    assert responsive and outputs['health'].status_code == 200
    assert outputs['export'].status_code == 200


@pytest.mark.parametrize('change', ['withdraw', 'replace', 'owner'])
def test_attachment_changed_during_export_never_returned(client, monkeypatch, change):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    seed_export_attachments(client)
    path = client.app.state.settings.db_path
    original = account_export.build_attachment_export
    changed = False

    def revoke_after_read(conn, user, forum_ok):
        nonlocal changed
        data = original(conn, user, forum_ok)
        if not changed:
            assert data[0]
            with sqlite3.connect(path) as other:
                if change == 'withdraw':
                    other.execute("UPDATE attachments SET state='withdrawn' WHERE id=?", ('file-' + 'a' * 32,))
                elif change == 'replace':
                    other.execute("UPDATE attachments SET content=? WHERE id=?", (b'changed', 'file-' + 'a' * 32))
                else:
                    other.execute("UPDATE attachment_uploads SET actor_id=(SELECT forum_user_id FROM users "
                                  "WHERE email='qiao.bei@outside.example') WHERE id=?", ('file-' + 'a' * 32,))
            changed = True
        return data

    monkeypatch.setattr(account_export, 'build_attachment_export', revoke_after_read)
    response = client.post('/account/export', data={**fields, 'includeAttachments': '1'})
    assert response.status_code == 409 and response.headers['cache-control'] == 'private, no-store'
    assert not response.content.startswith(b'PK')


def test_auth_csrf_account_switch_and_logout(client):
    assert client.post('/account/export', data={}).status_code == 401
    login(client, 'lin.an@campus.example')
    old = form(client)
    assert client.post('/account/export', data={**old, 'csrf': 'wrong'}).status_code == 403
    login(client, 'qiao.bei@outside.example')
    current = form(client)
    assert client.post('/account/export', data=old).status_code == 403
    assert client.post('/account/export', data={'csrf': current['csrf'], 'handle': old['handle']}).status_code == 409
    exported = client.post('/account/export', data=current)
    assert exported.status_code == 200 and exported.json()['scope']['profile']['email'] == 'qiao.bei@outside.example'
    assert 'lin.an@campus.example' not in exported.text
    client.post('/api/v1/auth/logout')
    assert client.post('/account/export', data=current).status_code == 401


def test_removed_content_not_exported_and_large_exports_fail_closed(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        db.execute("UPDATE posts SET source_markdown='WITHDRAWN-EXPORT-MARKER',state='withdrawn' "
                   "WHERE author_id=(SELECT forum_user_id FROM users WHERE email='lin.an@campus.example')")
        db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) "
                   "SELECT forum_user_id,'export-test','导出测试','export-test','2026-01-01' FROM users "
                   "WHERE email='lin.an@campus.example'")
    response = client.post('/account/export', data=fields)
    assert response.status_code == 200 and 'WITHDRAWN-EXPORT-MARKER' not in response.text
    monkeypatch.setattr(account_export, 'MAX_RECORDS', 0)
    too_large = client.post('/account/export', data=fields)
    assert too_large.status_code == 413
    assert too_large.headers['cache-control'] == 'private, no-store'
    assert 'community-data.json' not in too_large.headers.get('content-disposition', '')


def test_session_revoked_during_export_does_not_return_snapshot(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    token = client.cookies.get('session')
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    original = account_export.build_export

    def revoke_after_read(conn, user, research_path=None):
        data = original(conn, user, research_path)
        with sqlite3.connect(path) as other:
            other.execute('DELETE FROM sessions WHERE token=?', (token,))
        return data

    monkeypatch.setattr(account_export, 'build_export', revoke_after_read)
    response = client.post('/account/export', data=fields)
    assert response.status_code == 409
    assert response.headers['cache-control'] == 'private, no-store'
    assert 'lin.an@campus.example' not in response.text


@pytest.mark.parametrize('change', ['withdraw_post', 'hide_topic', 'hide_community'])
def test_content_access_change_during_export_fails_closed(client, monkeypatch, change):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        row = db.execute("SELECT p.id,p.topic_id,t.community_id FROM posts p JOIN topics t ON t.id=p.topic_id "
                         "WHERE p.author_id=(SELECT forum_user_id FROM users WHERE email='lin.an@campus.example') "
                         "LIMIT 1").fetchone()
        assert row
        post_id, topic_id, community_id = row
        db.execute("UPDATE posts SET source_markdown='EXPORT-RACE-PRIVATE',state='published' WHERE id=?", (post_id,))
        db.execute("UPDATE topics SET visibility='public',state='published' WHERE id=?", (topic_id,))
        db.execute("UPDATE communities SET visibility='public' WHERE id=?", (community_id,))
    original = account_export.build_export
    changed = False

    def revoke_after_read(conn, user, research_path=None):
        nonlocal changed
        data = original(conn, user, research_path)
        if not changed:
            assert any(post['source_markdown'] == 'EXPORT-RACE-PRIVATE' for post in data['scope']['posts'])
            with sqlite3.connect(path) as other:
                if change == 'withdraw_post':
                    other.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (post_id,))
                elif change == 'hide_topic':
                    other.execute("UPDATE topics SET visibility='private' WHERE id=?", (topic_id,))
                else:
                    other.execute("UPDATE communities SET visibility='private' WHERE id=?", (community_id,))
            changed = True
        return data

    monkeypatch.setattr(account_export, 'build_export', revoke_after_read)
    response = client.post('/account/export', data=fields)
    assert response.status_code == 409
    assert response.headers['cache-control'] == 'private, no-store'
    assert 'EXPORT-RACE-PRIVATE' not in response.text


def test_notification_target_withdrawn_during_export_fails_closed(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        user = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        post = db.execute("SELECT p.id,p.topic_id,p.post_number FROM posts p JOIN topics t ON t.id=p.topic_id "
                          "JOIN communities c ON c.id=t.community_id WHERE p.author_id<>? AND p.state='published' "
                          "AND t.state='published' AND t.visibility='public' AND c.visibility='public' LIMIT 1", (user,)).fetchone()
        assert post
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) "
                   "VALUES('export-race-notice',?,'EXPORT-RACE-NOTICE',?,?,'2026-01-01','reply')",
                   (user, post[1], post[2]))
    original = account_export.build_export
    changed = False

    def revoke_after_read(conn, user, research_path=None):
        nonlocal changed
        data = original(conn, user, research_path)
        if not changed:
            assert any(item['id'] == 'export-race-notice' for item in data['scope']['notifications'])
            with sqlite3.connect(path) as other:
                other.execute("UPDATE posts SET state='withdrawn' WHERE id=?", (post[0],))
            changed = True
        return data

    monkeypatch.setattr(account_export, 'build_export', revoke_after_read)
    response = client.post('/account/export', data=fields)
    assert response.status_code == 409 and response.headers['cache-control'] == 'private, no-store'
    assert 'EXPORT-RACE-NOTICE' not in response.text


def test_private_topics_or_communities_are_not_exported(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        row = db.execute('SELECT topic_id,post_number FROM posts WHERE author_id=? LIMIT 1', (own,)).fetchone()
        assert row
        db.execute("UPDATE posts SET source_markdown='PRIVATE-TOPIC-EXPORT-MARKER',state='published' "
                   "WHERE topic_id=? AND post_number=?", row)
        db.execute("INSERT OR IGNORE INTO bookmark_groups(user_id,id,name,name_key,created_at) VALUES(?, 'export-test', '导出测试', 'export-test', '2026-01-01')", (own,))
        db.execute("INSERT OR REPLACE INTO topic_bookmarks(user_id,topic_id,group_id,created_at) VALUES(?,?, 'export-test', '2026-01-01')", (own,row[0]))
        db.execute("INSERT OR IGNORE INTO likes(user_id,topic_id,post_number) VALUES(?,?,?)", (own,*row))
        db.execute("UPDATE topics SET visibility='private',state='published' WHERE id=?", (row[0],))
    private = client.post('/account/export', data=fields)
    assert 'PRIVATE-TOPIC-EXPORT-MARKER' not in private.text
    assert all(item['topic_id'] != row[0] for item in private.json()['scope']['bookmarks'])
    assert all(item['topic_id'] != row[0] for item in private.json()['scope']['likes'])
    with sqlite3.connect(path) as db:
        db.execute("UPDATE topics SET visibility='public' WHERE id=?", (row[0],))
        db.execute("UPDATE communities SET visibility='private' WHERE id=(SELECT community_id FROM topics WHERE id=?)", (row[0],))
    private_community = client.post('/account/export', data=fields)
    assert 'PRIVATE-TOPIC-EXPORT-MARKER' not in private_community.text
    assert all(item['topic_id'] != row[0] for item in private_community.json()['scope']['bookmarks'])
    assert all(item['topic_id'] != row[0] for item in private_community.json()['scope']['likes'])


def test_closed_account_cannot_export_even_if_old_session_remains(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET closed=1 WHERE email='lin.an@campus.example'")
    assert client.get('/account/export', follow_redirects=False).status_code == 303
    response = client.post('/account/export', data=fields)
    assert response.status_code == 403 and response.headers['cache-control'] == 'private, no-store'


def test_export_notifications_follow_existing_visibility_and_ownership(client):
    login(client, 'lin.an@campus.example')
    fields = form(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) "
                   "VALUES('export-visible',?,'VISIBLE-NOTICE',102,1,'2026-01-01','reply')", (own,))
        db.execute("INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind) "
                   "VALUES('export-hidden',?,'HIDDEN-NOTICE',102,11,'2026-01-01','reply')", (own,))
        db.execute("INSERT INTO notifications(id,user_id,body,created_at,kind) "
                   "VALUES('export-other',?,'OTHER-NOTICE','2026-01-01','system')", (other,))
    visible = client.get('/api/v1/me/notifications').json()['items']
    response = client.post('/account/export', data=fields)
    assert response.status_code == 200
    exported = response.json()['scope']['notifications']
    assert {item['id'] for item in exported} == {item['id'] for item in visible}
    assert 'export-visible' in {item['id'] for item in exported}
    assert 'HIDDEN-NOTICE' not in response.text and 'OTHER-NOTICE' not in response.text
    assert 'notifications' not in response.json()['omitted']


def test_internal_research_export_is_owned_and_fails_closed(client, tmp_path, monkeypatch):
    from site_app.research_review_l188 import add, initialize
    from site_app.research_card_review_l188 import add_card
    login(client, 'lin.an@campus.example')
    fields = form(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        db.execute('UPDATE users SET campus_eligible=1,email_verified=1 WHERE forum_user_id=?', (own,))
    research = tmp_path / 'reviews.sqlite'
    initialize(research)
    add(research, 'p1', own, 'own-problem-review-01', 'comment', 'OWN-PROBLEM-REVIEW', 'a' * 64, 1)
    add(research, 'p1', other, 'other-problem-review-01', 'comment', 'OTHER-PROBLEM-REVIEW', 'a' * 64, 1)
    add_card(research, 'c1', own, 'own-card-review-0001', 'comment', 'OWN-CARD-REVIEW', 'b' * 64)
    add_card(research, 'c1', own, 'own-card-draft-0001', 'comment', 'OWN-DRAFT-REVIEW', 'b' * 64, 2, 'c' * 64)
    monkeypatch.setenv('PROBLEM_REVIEW_DB', str(research))
    client.app.state.internal_archive = True
    response = client.post('/account/export', data=fields)
    assert response.status_code == 200
    data = response.json()
    assert [row['body'] for row in data['scope']['problem_reviews']] == ['OWN-PROBLEM-REVIEW']
    assert [row['body'] for row in data['scope']['card_reviews']] == ['OWN-CARD-REVIEW']
    assert [row['body'] for row in data['scope']['card_draft_reviews']] == ['OWN-DRAFT-REVIEW']
    assert 'OTHER-PROBLEM-REVIEW' not in response.text
    assert 'research_review_database' not in data['omitted']
    monkeypatch.setenv('PROBLEM_REVIEW_DB', str(tmp_path / 'missing.sqlite'))
    unavailable = client.post('/account/export', data=fields)
    assert unavailable.status_code == 503 and 'OWN-PROBLEM-REVIEW' not in unavailable.text
    assert unavailable.headers['cache-control'] == 'private, no-store'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE users SET campus_eligible=0 WHERE forum_user_id=?', (own,))
    limited = client.post('/account/export', data=fields)
    assert limited.status_code == 200
    assert 'research_review_database' in limited.json()['omitted']
    assert 'problem_reviews' not in limited.json()['scope']


def test_research_eligibility_revoked_during_export_fails_closed(client, tmp_path, monkeypatch):
    from site_app import account_export
    from site_app.research_review_l188 import initialize
    login(client, 'lin.an@campus.example')
    fields = form(client)
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
        db.execute("UPDATE users SET campus_eligible=1,email_verified=1 WHERE email='lin.an@campus.example'")
    research = tmp_path / 'reviews.sqlite'
    initialize(research)
    monkeypatch.setenv('PROBLEM_REVIEW_DB', str(research))
    client.app.state.internal_archive = True
    original = account_export.build_export

    def revoke_eligibility(conn, user, research_path=None):
        data = original(conn, user, research_path)
        with sqlite3.connect(path) as other:
            other.execute("UPDATE users SET campus_eligible=0 WHERE email='lin.an@campus.example'")
        return data

    monkeypatch.setattr(account_export, 'build_export', revoke_eligibility)
    response = client.post('/account/export', data=fields)
    assert response.status_code == 409 and response.headers['cache-control'] == 'private, no-store'
    assert 'lin.an@campus.example' not in response.text


def test_export_contains_only_own_current_avatar_and_enforces_limit(client, monkeypatch):
    from site_app import account_export
    login(client, 'lin.an@campus.example')
    fields = form(client)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        own = db.execute("SELECT forum_user_id FROM users WHERE email='lin.an@campus.example'").fetchone()[0]
        other = db.execute("SELECT forum_user_id FROM users WHERE email='qiao.bei@outside.example'").fetchone()[0]
        db.execute("INSERT OR REPLACE INTO user_avatars(user_id,content,version) VALUES(?, ?, 2)", (own, b'OWN-AVATAR'))
        db.execute("INSERT OR REPLACE INTO user_avatars(user_id,content,version) VALUES(?, ?, 3)", (other, b'OTHER-AVATAR'))
    response = client.post('/account/export', data=fields)
    assert response.status_code == 200
    avatar = response.json()['scope']['avatar']
    assert avatar['media_type'] == 'image/png' and avatar['version'] == 2
    assert base64.b64decode(avatar['content_base64']) == b'OWN-AVATAR'
    assert base64.b64encode(b'OTHER-AVATAR').decode() not in response.text
    assert 'original_avatar_upload' in response.json()['omitted']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE user_avatars SET content=? WHERE user_id=?', (b'a' * 100000, own))
    monkeypatch.setattr(account_export, 'MAX_TEXT_CHARS', 100000)
    assert client.post('/account/export', data=fields).status_code == 413
