import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.pilot_mail import CampusMail


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'auth.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-auth-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def test_failed_forms_keep_only_safe_fields(client):
    page = client.post('/login', data={'email': '  LIN.AN@CAMPUS.EXAMPLE  ', 'password': 'wrong-secret', 'next': '/discussions/102?postNumber=3#post-3'})
    assert page.status_code == 401 and '邮箱或密码不正确' in page.text
    assert 'lin.an@campus.example' in page.text and 'wrong-secret' not in page.text
    assert '/discussions/102?postNumber=3#post-3' in page.text
    registration = client.post('/register', data={'email': 'new@campus.example', 'handle': 'invalid handle', 'nickname': '小明', 'password': 'secret-value'})
    assert registration.status_code == 422 and 'new@campus.example' in registration.text and '小明' in registration.text
    assert 'secret-value' not in registration.text


@pytest.mark.parametrize('target', ['//outside.example', '/\\outside.example', '/%2foutside.example', '/%255coutside.example', '/%2525252foutside.example', '/\n/outside.example', 'https://outside.example'])
def test_login_rejects_external_or_ambiguous_next(client, target):
    result = client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password', 'next': target}, follow_redirects=False)
    assert result.status_code == 303 and result.headers['location'] == '/account'


def test_login_keeps_same_site_fragment_and_switches_account(client):
    target = '/discussions/102?postNumber=3#post-3'
    first = client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password', 'next': target}, follow_redirects=False)
    assert first.status_code == 303 and first.headers['location'] == target
    assert '林安' in client.get('/account').text
    second = client.post('/login', data={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'}, follow_redirects=False)
    assert second.status_code == 303 and '乔北' in client.get('/account').text


def test_logout_and_expired_session_return_to_login(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    signed_out = client.post('/logout', follow_redirects=False)
    assert signed_out.status_code == 303 and signed_out.headers['location'] == '/'
    assert '登录' in client.get('/').text
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE sessions SET expires_at='2000-01-01T00:00:00Z'")
    expired = client.get('/account', follow_redirects=False)
    assert expired.status_code == 303 and expired.headers['location'].startswith('/login?next=')


def test_staging_unverified_account_and_validation_error_keep_email(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'staging')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'staging.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-staging-auth-secret-at-least-32')
    with TestClient(create_app()) as client:
        response = client.post('/login', data={'email': 'wei.wei@campus.example', 'password': 'fixture-password'})
        assert response.status_code == 403 and '请先验证邮箱' in response.text
        assert 'wei.wei@campus.example' in response.text and 'value="fixture-password"' not in response.text
        response = client.post('/verify', data={'email': 'wei.wei@campus.example', 'token': 'secret-code'})
        assert response.status_code == 503 and 'wei.wei@campus.example' in response.text and 'secret-code' not in response.text


def test_staging_registration_verification_with_stubbed_mail(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'staging')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'staging-mail.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-staging-mail-secret-at-least-32')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'https://community.example.test')
    monkeypatch.setenv('PILOT_SMTP_HOST', 'smtp.example.test')
    monkeypatch.setenv('PILOT_SMTP_FROM', 'sender@campus.example')
    monkeypatch.setenv('PILOT_SMTP_AUTHORIZATION', 'test-only-smtp-secret')
    monkeypatch.setenv('PILOT_EMAIL_DOMAINS', 'campus.example')
    deliveries = []
    monkeypatch.setattr(CampusMail, 'send', lambda self, email, code: deliveries.append((email, code)))
    with TestClient(create_app()) as client:
        email, password = 'staging-user@campus.example', 'synthetic-password-123'
        register = client.post('/register', data={'email': email, 'handle': 'staging-user', 'nickname': '测试成员', 'password': password}, follow_redirects=False)
        assert register.status_code == 303 and register.headers['location'] == '/verify' and len(deliveries) == 1
        assert client.post('/login', data={'email': email, 'password': password}).status_code == 403
        invalid = client.post('/verify', data={'email': email, 'token': 'INVALID123'})
        assert invalid.status_code == 400 and email in invalid.text and 'INVALID123' not in invalid.text
        verified = client.post('/verify', data={'email': email, 'token': deliveries[0][1]})
        assert verified.status_code == 200 and '验证完成' in verified.text
        assert client.post('/verify', data={'email': email, 'token': deliveries[0][1]}).status_code == 400
        assert client.post('/login', data={'email': email, 'password': password}, follow_redirects=False).status_code == 303


def test_web_registration_closed_without_mail_or_demo(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'production')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'production.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '0')
    monkeypatch.setenv('SESSION_SECRET', 'synthetic-production-test-secret-32')
    with TestClient(create_app()) as client:
        page = client.get('/register')
        assert '暂时不能在网页注册' in page.text and 'form action="/register"' not in page.text
        response = client.post('/register', data={'email': 'new@campus.example', 'handle': 'new-user', 'nickname': '测试', 'password': 'test-password'})
        assert response.status_code == 503 and '暂时不能在网页注册' in response.text
