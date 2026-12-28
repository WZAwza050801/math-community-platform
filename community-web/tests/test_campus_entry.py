"""Guest access is limited to the trial landing page and account flows."""
from contextlib import closing
from unittest.mock import patch

from site_app.db import connect
from site_app.pilot_mail import CampusMail
from test_trial_corrections import editions


def test_public_home_and_old_qr_never_load_member_content(editions):
    client, _ = editions
    client.follow_redirects = False
    with patch('site_app.main.home_payload', side_effect=AssertionError('member data accessed')):
        for url in ('/', '/register'):
            page = client.get(url)
            assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
            assert 'id="orbit"' in page.text and 'campus-orbit.js' in page.text
            assert 'href="#signup"' in page.text and 'action="/register"' in page.text
            assert 'Mathesis' in page.text and '登录访问题库' in page.text
            assert '/problems/a' not in page.text and '数学内容' not in page.text
    for url in ('/problems', '/problems/a', '/search', '/discussions', '/staff/traffic', '/internal/cards'):
        page = client.get(url)
        assert page.status_code == 303 and page.headers['location'].startswith('/login?next=')
    for url in ('/api/v1/problems/a', '/api/v1/search', '/api/v1/campus-trial-access'):
        assert client.get(url).status_code == 401
    assert client.get('/', headers={'host': 'elsewhere.invalid'}).status_code == 403
    assert client.get('http://trial.example.invalid/').status_code == 403
    assert client.post('/').status_code == 401
    client.cookies.set('session', 'member')
    assert 'data-home-scenes' in client.get('/').text
    assert client.get('/problems/a').status_code == 200


def test_auth_design_validation_and_recovery(editions, monkeypatch):
    client, out = editions
    for key, value in {'PILOT_SMTP_HOST':'mail.example.invalid', 'PILOT_SMTP_FROM':'unit@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION':'fixture-only'}.items():
        monkeypatch.setenv(key, value)
    for url in ('/login', '/verify', '/register?form=1'):
        page = client.get(url)
        assert page.status_code == 200 and 'campus-entry.css' in page.text
        assert 'id="orbit"' not in page.text and 'data-auth-form' in page.text
        assert 'no-store' in page.headers['cache-control']
    assert '/recovery' in client.get('/login').text
    assert '重置密码' in client.get('/recovery').text
    assert 'name="next" value="/problems"' in client.get('/login?next=/problems').text
    assert 'outside.example' not in client.get('/login?next=//outside.example').text
    account = dict(handle='new-user', email='reader@example.net', nickname='读者', password='pass-for-test-only')
    bad = client.post('/register',data=dict(account,confirm_password='other-pass-for-test'))
    assert bad.status_code == 422 and '密码不一致' in bad.text
    assert '读者' in bad.text and 'pass-for-test' not in bad.text and 'id="orbit"' not in bad.text
    with closing(connect(out / 'index.sqlite')) as db:
        assert not db.execute('SELECT 1 FROM users WHERE handle=?',(account['handle'],)).fetchone()
    deliveries = {}
    monkeypatch.setattr(CampusMail, 'send', lambda self,email,code: deliveries.update({email: code}))
    good = client.post('/register',data=dict(account,confirm_password=account['password']),follow_redirects=False)
    assert good.status_code == 303 and good.headers['location'] == '/verify'
    assert client.post('/login', data=account).status_code == 403
    assert client.get('/problems',follow_redirects=False).status_code == 303
    email = account['email']
    page = client.post('/verify', data={'email':email,'action':'resend'})
    assert page.status_code == 200 and email in page.text and deliveries[email] not in page.text
    bad = client.post('/verify', data={'email':email,'token':'not-a-code'})
    assert bad.status_code == 400 and email in bad.text and 'not-a-code' not in bad.text
    verified = client.post('/verify', data={'email':email,'token':deliveries[email]})
    assert '验证完成' in verified.text and '/login?next=/problems' in verified.text
    logged = client.post('/login',data=dict(account,next='/problems'),follow_redirects=False)
    assert logged.headers['location'] == '/problems'
    assert client.get('/problems').status_code == 200
