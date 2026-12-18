import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'contact.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'synthetic-contact-secret-' * 3)
    with TestClient(create_app()) as client:
        yield client


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    client.cookies.set('session', result.json()['token'])
    return result.json()['csrf']


def form_token(client):
    page = client.get('/contact')
    assert page.status_code == 200
    return re.search(r'name="contactCsrf" value="([^"]+)"', page.text).group(1)


def case_id(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute('SELECT id FROM contact_cases ORDER BY created_at DESC LIMIT 1').fetchone()[0]


def test_guest_feedback_and_staff_email_reply(client, monkeypatch):
    import site_app.contact as contact
    sent = []
    monkeypatch.setattr(contact, '_mail_config', lambda settings: object())
    monkeypatch.setattr(contact, 'send_guest_reply', lambda settings, email, reply, case: sent.append((email, reply, case)))
    token = form_token(client)
    sent_form = client.post('/contact', data={'contactCsrf': token, 'category': 'account',
        'body': '无法注册，请协助。', 'email': 'visitor@example.invalid'}, follow_redirects=False)
    assert sent_form.status_code == 303
    ident = case_id(client)
    assert client.get('/staff/contact').status_code in (401, 403)
    csrf = login(client, 's1@campus.example')
    assert '无法注册，请协助。' in client.get('/staff/contact').text
    response = client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '请重试。'}, follow_redirects=False)
    assert response.status_code == 303
    assert sent == [('visitor@example.invalid', '请重试。', ident)]
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '重复'}, follow_redirects=False).status_code == 409
    assert len(sent) == 1


def test_member_reply_is_private_and_not_emailed(client, monkeypatch):
    import site_app.contact as contact
    monkeypatch.setattr(contact, 'send_guest_reply', lambda *args: pytest.fail('member must not receive email'))
    login(client, 'lin.an@campus.example')
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'content', 'body': '公式显示问题'}, follow_redirects=False).status_code == 303
    ident = case_id(client)
    assert '公式显示问题' in client.get('/account/contact').text
    login(client, 'qiao.bei@outside.example')
    assert client.get('/account/contact/' + ident).status_code == 404
    assert '公式显示问题' not in client.get('/account/contact').text
    csrf = login(client, 's1@campus.example')
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '站内回复测试'}, follow_redirects=False).status_code == 303
    login(client, 'lin.an@campus.example')
    assert '站内回复测试' in client.get('/account/contact/' + ident).text
    notifications = client.get('/api/v1/me/notifications')
    assert notifications.status_code == 200 and '站务已回复你的反馈' in notifications.text
    assert '站内回复测试' not in notifications.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT count(*) FROM notifications WHERE body LIKE '%站内回复测试%'").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM notifications WHERE body LIKE '%站务%' AND user_id='user-a'").fetchone()[0] == 1


def test_contact_rejects_missing_csrf_and_invalid_input(client):
    assert client.post('/contact', data={'category': 'account', 'body': 'test', 'email': 'bad'}).status_code == 403
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'bad', 'body': 'test'}).status_code == 422
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'account', 'body': 'test', 'email': 'bad'}).status_code == 422
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT count(*) FROM contact_cases').fetchone()[0] == 0


def test_contact_supports_full_length_chinese_input(client):
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': '数' * 4000}, follow_redirects=False).status_code == 303
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': '数' * 4001}, follow_redirects=False).status_code == 422


def test_failed_delivery_is_visible_to_staff_and_never_auto_retried(client, monkeypatch):
    import site_app.contact as contact
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': '测试问题', 'email': 'guest@example.invalid'}, follow_redirects=False).status_code == 303
    ident = case_id(client)
    csrf = login(client, 's1@campus.example')
    monkeypatch.setattr(contact, 'send_guest_reply', lambda *args: (_ for _ in ()).throw(OSError('simulated')))
    monkeypatch.setattr(contact, '_mail_config', lambda settings: object())
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '回复内容'}, follow_redirects=False).status_code == 503
    page = client.get('/staff/contact')
    assert '回复内容' in page.text and '投递状态不确定' in page.text
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '再次发送'}, follow_redirects=False).status_code == 409


def test_unconfigured_mail_preserves_open_request(client, monkeypatch):
    monkeypatch.delenv('PILOT_SMTP_HOST', raising=False)
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'account', 'body': '注册问题', 'email': 'guest@example.invalid'}, follow_redirects=False).status_code == 303
    ident = case_id(client)
    csrf = login(client, 's1@campus.example')
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': '请重试'}, follow_redirects=False).status_code == 503
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state,reply FROM contact_cases WHERE id=?', (ident,)).fetchone() == ('open', None)


def test_guest_can_submit_without_email_and_staff_can_close(client):
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'suggestion', 'body': '希望支持功能'}, follow_redirects=False).status_code == 303
    ident = case_id(client)
    csrf = login(client, 's1@campus.example')
    assert client.post(f'/staff/contact/{ident}/close', data={'csrf': csrf}, follow_redirects=False).status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT state FROM contact_cases WHERE id=?', (ident,)).fetchone()[0] == 'closed'


def test_contact_content_is_escaped_and_rate_limited(client):
    token = form_token(client)
    for i in range(5):
        response = client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': f'<script>{i}</script>'}, follow_redirects=False)
        assert response.status_code == 303
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': 'too many'}, follow_redirects=False).status_code == 429
    login(client, 's1@campus.example')
    page = client.get('/staff/contact')
    assert '<script>0</script>' not in page.text and '&lt;script&gt;0&lt;/script&gt;' in page.text


def test_account_export_contains_only_owners_contact_cases(client):
    from contextlib import closing
    from site_app.account_export import build_export
    from site_app.db import connect
    login(client, 'lin.an@campus.example')
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'bug', 'body': '本人反馈'}, follow_redirects=False).status_code == 303
    login(client, 'qiao.bei@outside.example')
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'bug', 'body': '他人反馈'}, follow_redirects=False).status_code == 303
    with closing(connect(client.app.state.settings.db_path)) as db:
        user = db.execute("SELECT * FROM users WHERE handle='lin-an'").fetchone()
        data = build_export(db, user)
    assert [row['body'] for row in data['scope']['contact_cases']] == ['本人反馈']


def test_account_closure_deletes_only_owners_feedback(client):
    login(client, 'lin.an@campus.example')
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'bug', 'body': '本人反馈'}, follow_redirects=False).status_code == 303
    client.cookies.clear()
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'other', 'body': '访客反馈'}, follow_redirects=False).status_code == 303
    login(client, 'lin.an@campus.example')
    response = client.post('/api/v1/account/closure', json={'email': 'lin.an@campus.example',
        'password': 'fixture-password', 'confirmation': '注销社区账号', 'intentId': 'contact-closure-test-01'})
    assert response.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT body FROM contact_cases').fetchall() == [('访客反馈',)]


def test_guest_mail_constructed_without_sending_real_email(client, monkeypatch):
    from dataclasses import replace
    from site_app.contact import send_guest_reply
    from site_app.pilot_mail import CampusMail
    for key, value in {'PILOT_SMTP_HOST': 'smtp.example.invalid', 'PILOT_SMTP_FROM': 'sender@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only'}.items():
        monkeypatch.setenv(key, value)
    messages = []
    monkeypatch.setattr(CampusMail, '_deliver', lambda self, message, error: messages.append(message))
    settings = replace(client.app.state.settings, public_origin='https://example.invalid')
    send_guest_reply(settings, 'visitor@example.invalid', '站务回复', 'ct-123')
    assert messages[0]['To'] == 'visitor@example.invalid' and '站务回复' in messages[0].get_content()


def test_staff_authorization_rechecked_after_revocation(client):
    token = form_token(client)
    assert client.post('/contact', data={'contactCsrf': token, 'category': 'account', 'body': '隐私反馈'}, follow_redirects=False).status_code == 303
    ident = case_id(client)
    csrf = login(client, 's1@campus.example')
    page = client.get('/staff/contact')
    assert 'contact-staff.js' in page.text and '隐私反馈' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE users SET roles='[]' WHERE email='s1@campus.example'")
    assert client.get('/staff/contact').status_code == 403
    assert client.post(f'/staff/contact/{ident}/reply', data={'csrf': csrf, 'reply': 'no'}, follow_redirects=False).status_code == 403
