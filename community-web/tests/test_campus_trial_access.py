"""Member-only trial must not widen the existing editorial role boundary."""
import importlib
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_build import build
from test_campus_trial_build import sample_inputs


@pytest.fixture
def trial(tmp_path, monkeypatch):
    inputs = sample_inputs(tmp_path)
    out = tmp_path / 'trial'
    build(*inputs, out)
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        for name, eligible, verified, closed, roles in [
            ('member', 1, 1, 0, '[]'), ('reviewer', 1, 1, 0, '["archive_editor"]'),
            ('external', 0, 1, 0, '[]'), ('unverified', 1, 0, 0, '[]'), ('closed', 1, 1, 1, '[]')]:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                       campus_eligible,email_verified,closed,roles) VALUES(?,?,?,?,?,?,?,?,?)''',
                       (name, name, name + '@example.invalid', 'x', name, eligible, verified, closed, roles))
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)',
                       (name + '-session', name, name + '-csrf', '2999-01-01T00:00:00Z'))
    for key in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
        monkeypatch.delenv(key, raising=False)
    for key, value in {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(out / 'index.sqlite'),
                       'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://campus.example.invalid',
                       'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1',
                       'PROBLEM_TRIAL_MANIFEST': str(inputs[3]), 'PROBLEM_EDITORIAL_DB': str(out / 'editorial.sqlite'),
                       'PROBLEM_BODY_AUDIT_DB': str(out / 'audit.sqlite')}.items():
        monkeypatch.setenv(key, value)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app, base_url='https://campus.example.invalid') as client:
        yield client, out


def test_verified_member_reads_selected_content_without_editorial_access(trial):
    client, _ = trial
    assert client.get('/api/v1/problems/a').status_code == 401
    for name in ('unverified', 'closed'):
        client.cookies.set('session', name + '-session')
        assert client.get('/api/v1/problems/a').status_code == 403
    client.cookies.set('session', 'external-session')
    assert client.get('/api/v1/problems/a').status_code == 200
    client.cookies.set('session', 'member-session')
    assert client.get('/api/v1/problems/a').status_code == 200
    assert client.get('/api/v1/campus-trial-access').status_code == 204
    assert client.get('/api/v1/problems/b').status_code == 404
    assert client.get('/internal/problems/a/discuss').status_code == 200
    for path in ('/internal/editorial', '/internal/editorial/a', '/internal/cards',
                 '/api/v1/research-page-access?kind=editorial&uid=a'):
        assert client.get(path).status_code == 404
    client.cookies.set('session', 'reviewer-session')
    assert client.get('/api/v1/research-page-access?kind=cards').status_code == 204


def test_discussion_is_not_visible_after_logout_or_revocation(trial):
    client, index = trial
    client.cookies.set('session', 'member-session')
    response = client.post('/api/v1/discussions', headers={'X-CSRF-Token': 'member-csrf'}, json={
        'communityId': 'research-problems-l188', 'title': 'private discussion',
        'sourceMarkdown': r'private formula \(x^2\)', 'intentId': 'trial-test-intent-001', 'problemUid': 'a'})
    assert response.status_code in (200, 201), response.text
    with closing(sqlite3.connect(index / 'index.sqlite')) as db:
        topic = db.execute("SELECT topic_id FROM topic_problems WHERE problem_uid='a'").fetchone()[0]
    assert client.get(f'/api/v1/discussions/{topic}').status_code == 200
    with closing(sqlite3.connect(index / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) VALUES(?,?,1,'test.txt','text/plain',?,'published')",
                   ('trial-attachment', topic, b'synthetic attachment'))
    attachment = '/api/v1/attachments/trial-attachment/content'
    assert client.get(attachment).content == b'synthetic attachment'
    assert client.get('/api/v1/search', params={'q': 'private', 'scope': 'discussion'}).status_code == 200
    client.cookies.clear()
    assert client.get(f'/api/v1/discussions/{topic}').status_code == 401
    assert client.get(attachment).status_code == 401
    assert client.get('/api/v1/search', params={'q': 'private', 'scope': 'discussion'}).status_code == 401
    with closing(sqlite3.connect(index / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
    client.cookies.set('session', 'member-session')
    assert client.get(f'/api/v1/discussions/{topic}').status_code == 403
    assert client.get(attachment).status_code == 403
    assert client.get('/api/v1/campus-trial-access').status_code == 403


def test_dataset_change_closes_candidate_reads_without_restart(trial):
    client, out = trial
    client.cookies.set('session', 'member-session')
    assert client.get('/api/v1/campus-trial-access').status_code == 204
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO problems VALUES('hidden','Hidden','Hidden','','pending_verification','overall',NULL,'[]')")
    assert client.get('/api/v1/campus-trial-access').status_code == 404
    assert client.get('/api/v1/problems/a').status_code == 404


def test_password_recovery_endpoints_available_without_login(trial, monkeypatch):
    client, _ = trial
    monkeypatch.delenv('PILOT_SMTP_HOST', raising=False)
    for path in ('/api/v1/auth/request-password-reset', '/api/v1/auth/reset-password'):
        response = client.post(path, json={'email': 'member@example.invalid'})
        assert response.status_code == 503


def test_registration_through_campus_member_boundary(trial, monkeypatch):
    from site_app.pilot_mail import CampusMail
    client, _ = trial
    for key, value in {'PILOT_SMTP_HOST': 'smtp.example.invalid', 'PILOT_SMTP_FROM': 'sender@campus.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only', 'PILOT_EMAIL_DOMAINS': 'campus.invalid'}.items():
        monkeypatch.setenv(key, value)
    sent = []
    monkeypatch.setattr(CampusMail, 'send', lambda self, email, code: sent.append((email, code)))
    data = {'email': 'student@campus.invalid', 'handle': 'student', 'nickname': 'Student', 'password': 'synthetic-password-123'}
    assert client.post('/register', data={**data, 'email': 'not-an-email'}).status_code == 422
    assert client.post('/register', data=data, follow_redirects=False).status_code == 303
    assert len(sent) == 1
    assert client.post('/login', data={'email': data['email'], 'password': data['password']}).status_code == 403
    assert client.post('/verify', data={'email': data['email'], 'token': sent[0][1]}).status_code == 200
    assert client.post('/verify', data={'email': data['email'], 'token': sent[0][1]}).status_code == 400
    assert client.post('/login', data={'email': data['email'], 'password': data['password']}, follow_redirects=False).status_code == 303
    assert client.get('/api/v1/problems/a').status_code == 200
    assert client.get('/internal/cards').status_code == 404


def test_startup_rejects_unselected_data(trial, monkeypatch):
    _, out = trial
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO problems VALUES('hidden','Hidden','Hidden','','pending_verification','overall',NULL,'[]')")
    import site_app.internal_archive as module
    with pytest.raises(RuntimeError):
        importlib.reload(module)


@pytest.mark.parametrize('key,value', [('PROBLEM_RESEARCH_ROLE_GUARD', '0'),
                                       ('PROBLEM_METADATA_DB', 'unfiltered.sqlite'),
                                       ('PROBLEM_REVIEW_DB', 'unfiltered.sqlite')])
def test_startup_rejects_unsafe_trial_configuration(trial, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    import site_app.internal_archive as module
    with pytest.raises(RuntimeError):
        importlib.reload(module)


def test_startup_rejects_changed_candidate_draft(trial):
    _, out = trial
    with closing(sqlite3.connect(out / 'editorial.sqlite')) as db, db:
        db.execute("UPDATE editorial SET markdown='changed' WHERE uid='a'")
    import site_app.internal_archive as module
    with pytest.raises(RuntimeError):
        importlib.reload(module)
