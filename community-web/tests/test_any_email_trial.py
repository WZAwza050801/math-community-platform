"""Email verification grants trial membership, not a school badge or staff role."""
import sqlite3

import pytest

from site_app.pilot_mail import CampusMail
from test_campus_trial_access import trial


@pytest.mark.parametrize('email,handle', [('reader@example.net', 'reader-one'),
                                           ('student@university.example', 'student-two')])
def test_any_verified_email_joins_without_school_badge_or_invitation(trial, monkeypatch, email, handle):
    client, out = trial
    for key, value in {'PILOT_SMTP_HOST': 'smtp.example.invalid', 'PILOT_SMTP_FROM': 'sender@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('PILOT_EMAIL_DOMAINS', raising=False)
    sent = []
    monkeypatch.setattr(CampusMail, 'send', lambda self, address, code: sent.append((address, code)))
    page = client.get('/register')
    assert page.status_code == 200 and '邮箱' in page.text and '邀请码' not in page.text
    data = {'email': email, 'handle': handle, 'nickname': '王安安', 'password': 'synthetic-password-123'}
    assert client.post('/register', data=data, follow_redirects=False).status_code == 303
    assert len(sent) == 1 and sent[0][0] == email
    assert client.post('/login', data={'email': email, 'password': data['password']}).status_code == 403
    assert client.post('/verify', data={'email': email, 'token': sent[0][1]}).status_code == 200
    assert client.post('/verify', data={'email': email, 'token': sent[0][1]}).status_code == 400
    assert client.post('/login', data={'email': email, 'password': data['password']}, follow_redirects=False).status_code == 303
    assert '王安安' in client.get('/account').text
    assert client.get('/api/v1/problems/a').status_code == 200
    assert client.get('/internal/problems/a/discuss').status_code == 200
    assert client.get('/internal/editorial').status_code == 404
    assert 'name="email"' not in client.get('/contact').text
    login = client.post('/api/v1/auth/login', json={'email': email, 'password': data['password']})
    assert login.status_code == 200
    client.cookies.set('session', login.json()['token'])
    csrf = {'X-CSRF-Token': login.json()['csrf']}
    profile = client.put('/api/v1/me', headers=csrf, json={'nickname': '测试成员', 'researchAreas': [], 'campusBadgeVisible': True})
    assert profile.status_code == 200 and profile.json()['campusBadge'] is False
    topic = client.post('/api/v1/discussions', headers=csrf, json={'communityId': 'research-problems-l188',
        'title': '跨域邮箱测试', 'sourceMarkdown': r'讨论 \(x^2\)', 'intentId': 'any-email-topic-0001', 'problemUid': 'a'})
    assert topic.status_code == 200, topic.text
    with sqlite3.connect(out / 'index.sqlite') as db:
        topic_id = db.execute("SELECT topic_id FROM topic_problems WHERE problem_uid='a'").fetchone()[0]
    reply = client.post(f'/api/v1/discussions/{topic_id}/replies', headers=csrf,
                        json={'sourceMarkdown': r'回复 \(y^2\)', 'intentId': 'any-email-reply-0001'})
    assert reply.status_code == 200, reply.text
    with sqlite3.connect(out / 'index.sqlite') as db:
        assert db.execute('SELECT email_verified,campus_eligible,campus_badge_visible FROM users WHERE email=?', (email,)).fetchone() == (1, 0, 0)
    assert '校内成员' not in client.get('/users/' + handle).text


def test_closed_or_unverified_user_still_denied_and_verified_user_revoked(trial):
    client, out = trial
    for name in ('unverified', 'closed'):
        client.cookies.set('session', name + '-session')
        assert client.get('/api/v1/problems/a').status_code == 403
    client.cookies.set('session', 'external-session')
    assert client.get('/api/v1/problems/a').status_code == 200
    with sqlite3.connect(out / 'index.sqlite') as db:
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='external'")
    assert client.get('/api/v1/problems/a').status_code == 403


def test_invalid_email_does_not_register(trial, monkeypatch):
    client, _ = trial
    for key, value in {'PILOT_SMTP_HOST': 'smtp.example.invalid', 'PILOT_SMTP_FROM': 'sender@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only'}.items():
        monkeypatch.setenv(key, value)
    data = {'email': 'not-an-email', 'handle': 'invalid-user', 'nickname': '测试', 'password': 'synthetic-password-123'}
    assert client.post('/register', data=data).status_code == 422


def test_any_email_password_reset_revokes_existing_session(trial, monkeypatch):
    client, _ = trial
    for key, value in {'PILOT_SMTP_HOST': 'smtp.example.invalid', 'PILOT_SMTP_FROM': 'sender@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('PILOT_EMAIL_DOMAINS', raising=False)
    verify_codes, reset_codes = [], []
    monkeypatch.setattr(CampusMail, 'send', lambda self, email, code: verify_codes.append(code))
    monkeypatch.setattr(CampusMail, 'send_recovery', lambda self, email, code: reset_codes.append(code))
    email = 'reader@example.net'
    data = {'email': email, 'handle': 'reset-reader', 'nickname': '测试', 'password': 'synthetic-password-123'}
    assert client.post('/register', data=data, follow_redirects=False).status_code == 303
    assert client.post('/verify', data={'email': email, 'token': verify_codes[0]}).status_code == 200
    assert client.post('/login', data={'email': email, 'password': data['password']}, follow_redirects=False).status_code == 303
    assert client.get('/api/v1/problems/a').status_code == 200
    assert client.post('/api/v1/auth/request-password-reset', json={'email': email}).status_code == 202
    assert len(reset_codes) == 1
    new_password = 'new-synthetic-password-456'
    reset = client.post('/api/v1/auth/reset-password', json={'email': email, 'token': reset_codes[0],
                        'password': new_password, 'passwordConfirmation': new_password})
    assert reset.status_code == 200
    assert client.get('/api/v1/problems/a').status_code == 401
    assert client.post('/login', data={'email': email, 'password': new_password}, follow_redirects=False).status_code == 303
