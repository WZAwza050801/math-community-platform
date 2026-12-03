"""A completed bound submission must remain recoverable without recreating its link."""
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from test_public_catalog_l184 import guarded_site, public_upstream  # noqa: F401


@pytest.mark.parametrize('upstream_state', ['withdrawn', 'changed', 'unavailable'])
def test_bound_submission_receipt_survives_upstream_change(
    guarded_site, public_upstream, monkeypatch, upstream_state
):
    wrapped, index = guarded_site
    upstream, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        payload = {'writeCsrf': 'member-csrf', 'intentId': 'hl-receipt-0001', 'title': '合成子问题',
                   'sourceMarkdown': '合成内容', 'problemUid': '', 'attachmentIdsJson': '[]',
                   'publishedProblem': 'OP-1', 'publishedHash': digest}
        assert client.post('/communities/number-theory/compose', data=payload, follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            topic_id = db.execute('SELECT id FROM topics WHERE intent_id=?', (payload['intentId'],)).fetchone()[0]
            db.execute('UPDATE public_catalog_discussions_l184 SET active=0 WHERE topic_id=?', (topic_id,))
        if upstream_state == 'withdrawn':
            handler.active = False
        elif upstream_state == 'changed':
            handler.changed = True
        else:
            handler.malformed = True
        count = len(handler.requests)
        replay = client.post('/communities/number-theory/compose', data=payload, follow_redirects=False)
        assert replay.status_code == 303
        assert replay.headers['location'].startswith('/account/posts')
        assert len(handler.requests) == count
        assert client.post('/communities/number-theory/compose',
                           data={**payload, 'sourceMarkdown': '改动内容'}, follow_redirects=False).status_code == 409
        assert client.post('/communities/number-theory/compose',
                           data={**payload, 'writeCsrf': 'bad'}, follow_redirects=False).status_code == 403
        new_submission = client.post('/communities/number-theory/compose',
                                     data={**payload, 'intentId': 'hl-receipt-0002'}, follow_redirects=False)
        assert new_submission.status_code == (503 if upstream_state == 'unavailable' else 409)
        client.cookies.set('session', 'staff-session')
        other = client.post('/communities/number-theory/compose',
                            data={**payload, 'writeCsrf': 'staff-csrf'}, follow_redirects=False)
        assert other.status_code == (503 if upstream_state == 'unavailable' else 409)
        with sqlite3.connect(index) as db:
            assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id=?", (payload['intentId'],)).fetchone()[0] == 1
            assert db.execute("SELECT active FROM public_catalog_discussions_l184 WHERE topic_id=?", (topic_id,)).fetchone()[0] == 0


def test_receipt_requires_current_session_role_and_namespace(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, handler, cert, wrong_cert = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        payload = {'writeCsrf': 'reviewer-csrf', 'intentId': 'hl-role-receipt-01',
                   'title': '合成审校主题', 'sourceMarkdown': '合成正文', 'problemUid': 'p-private',
                   'attachmentIdsJson': '[]', 'publishedProblem': 'OP-1', 'publishedHash': digest}
        path = '/communities/number-theory/compose'
        assert client.post(path, data=payload, follow_redirects=False).status_code == 303
        handler.active = False
        with sqlite3.connect(index) as db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='reviewer'")
        assert client.post(path, data=payload, follow_redirects=False).status_code == 422
        with sqlite3.connect(index) as db:
            db.execute("UPDATE users SET roles='[\"archive_editor\"]' WHERE forum_user_id='reviewer'")
            db.execute("UPDATE sessions SET expires_at='2000-01-01T00:00:00Z' WHERE token='reviewer-session'")
        assert client.post(path, data=payload, follow_redirects=False).status_code == 401
        with sqlite3.connect(index) as db:
            db.execute("UPDATE sessions SET expires_at='2999-01-01T00:00:00Z' WHERE token='reviewer-session'")
        app.state.research_role_guard = False
        assert client.post(path, data=payload, follow_redirects=False).status_code == 409
        app.state.research_role_guard = True
        assert client.post(path, data={**payload, 'publishedHash': 'bad'}, follow_redirects=False).status_code == 422
        assert client.post(path, data={**payload, 'publishedHash': '0' * 64}, follow_redirects=False).status_code == 409
        with sqlite3.connect(index) as db:
            db.execute("DELETE FROM sessions WHERE forum_user_id='reviewer'")
            db.execute("UPDATE users SET closed=1,roles='[]' WHERE forum_user_id='reviewer'")
        assert client.post(path, data=payload, follow_redirects=False).status_code == 401

    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(wrong_cert))
    rotated = create_app(wrapped.app.state.settings)
    rotated.state.internal_archive = True
    rotated.state.research_access_mode = 'campus'
    with sqlite3.connect(index) as db:
        db.execute("UPDATE users SET closed=0,roles='[\"archive_editor\"]' WHERE forum_user_id='reviewer'")
        db.execute("INSERT INTO sessions VALUES('reviewer-session','reviewer',1,'reviewer-csrf','2999-01-01T00:00:00Z')")
    with TestClient(rotated, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        assert client.post(path, data=payload, follow_redirects=False).status_code == 409
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '0')
    disabled = create_app(wrapped.app.state.settings)
    disabled.state.internal_archive = True
    disabled.state.research_access_mode = 'campus'
    with TestClient(disabled, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'reviewer-session')
        assert client.post(path, data=payload, follow_redirects=False).status_code == 409
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id=?", (payload['intentId'],)).fetchone()[0] == 1


def test_receipt_survives_disconnected_upstream(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        payload = {'writeCsrf': 'member-csrf', 'intentId': 'hl-disconnect-01',
                   'title': '合成主题', 'sourceMarkdown': '合成正文', 'problemUid': '',
                   'attachmentIdsJson': '[]', 'publishedProblem': 'OP-1', 'publishedHash': digest}
        path = '/communities/number-theory/compose'
        assert client.post(path, data=payload, follow_redirects=False).status_code == 303
        upstream.shutdown()
        upstream.server_close()
        assert client.post(path, data=payload, follow_redirects=False).status_code == 303
        assert client.post(path, data={**payload, 'intentId': 'hl-disconnect-02'},
                           follow_redirects=False).status_code == 503
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id LIKE 'hl-disconnect-%'").fetchone()[0] == 1


def test_concurrent_identical_submissions_create_one_topic(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, _, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        payload = {'writeCsrf': 'member-csrf', 'intentId': 'hl-concurrent-01',
                   'title': '并发合成主题', 'sourceMarkdown': '合成正文', 'problemUid': '',
                   'attachmentIdsJson': '[]', 'publishedProblem': 'OP-1', 'publishedHash': digest}
        gate = threading.Barrier(2, timeout=10)
        validate = app.state.validate_catalog_contribution

        def synchronized_validate(request, uid, given):
            result = validate(request, uid, given)
            gate.wait()
            return result

        app.state.validate_catalog_contribution = synchronized_validate

        def submit():
            with TestClient(app, base_url='https://campus.example.edu') as worker:
                worker.cookies.set('session', 'member-session')
                return worker.post('/communities/number-theory/compose', data=payload, follow_redirects=False).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(lambda _: submit(), range(2))) == [303, 303]
    with sqlite3.connect(index) as db:
        assert db.execute("SELECT COUNT(*) FROM topics WHERE intent_id=?", (payload['intentId'],)).fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM public_catalog_discussions_l184 WHERE actor_id='member'").fetchone()[0] == 1


def test_receipt_replays_after_attachment_consumed(guarded_site, public_upstream, monkeypatch):
    wrapped, index = guarded_site
    upstream, handler, cert, _ = public_upstream
    monkeypatch.setenv('PUBLIC_RESEARCH_EXPERIMENT', '1')
    monkeypatch.setenv('PUBLIC_RESEARCH_PORT', str(upstream.server_port))
    monkeypatch.setenv('PUBLIC_RESEARCH_CA_FILE', str(cert))
    app = create_app(wrapped.app.state.settings)
    app.state.internal_archive = True
    app.state.research_access_mode = 'campus'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        digest = client.get('/api/v1/published-problems/OP-1').json()['projectionHash']
        uploaded = client.post('/api/v1/me/file-drafts/hl-file-upload-01', params={'name': 'proof.tex'},
                               headers={'X-CSRF-Token': 'member-csrf', 'Content-Type': 'application/octet-stream'},
                               content=b'proof text')
        assert uploaded.status_code == 200
        attachment_id = uploaded.json()['attachmentId']
        payload = {'writeCsrf': 'member-csrf', 'intentId': 'hl-file-topic-01',
                   'title': '附件合成主题', 'sourceMarkdown': '合成正文', 'problemUid': '',
                   'attachmentIdsJson': json.dumps([{'id': attachment_id}]),
                   'publishedProblem': 'OP-1', 'publishedHash': digest}
        path = '/communities/number-theory/compose'
        assert client.post(path, data=payload, follow_redirects=False).status_code == 303
        handler.active = False
        assert client.post(path, data=payload, follow_redirects=False).status_code == 303
        with sqlite3.connect(index) as db:
            topic_id = db.execute("SELECT id FROM topics WHERE intent_id=?", (payload['intentId'],)).fetchone()[0]
            assert db.execute('SELECT consumed_topic,content FROM attachment_uploads WHERE id=?',
                              (attachment_id,)).fetchone() == (topic_id, None)
            assert db.execute('SELECT COUNT(*) FROM attachments WHERE id=? AND topic_id=?',
                              (attachment_id, topic_id)).fetchone()[0] == 1
