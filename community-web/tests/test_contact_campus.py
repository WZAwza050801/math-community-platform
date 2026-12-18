import re
import sqlite3

from test_campus_trial_access import trial


def test_campus_visitor_can_submit_without_signing_in(trial):
    client, index = trial
    page = client.get('/contact')
    assert page.status_code == 200
    assert 'secure' in page.headers['set-cookie'].lower()
    token = re.search(r'name="contactCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/contact', data={'contactCsrf': token, 'category': 'account',
        'body': '无法登录', 'email': 'visitor@example.invalid'}, follow_redirects=False)
    assert response.status_code == 303
    assert client.get('/contact/thanks').status_code == 200
    with sqlite3.connect(index / 'index.sqlite') as db:
        assert db.execute('SELECT user_id,email FROM contact_cases').fetchone() == (None, 'visitor@example.invalid')


def test_unverified_session_is_treated_as_guest_for_contact(trial):
    client, index = trial
    client.cookies.set('session', 'unverified-session')
    page = client.get('/contact')
    assert page.status_code == 200 and 'name="email"' in page.text
    token = re.search(r'name="contactCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/contact', data={'contactCsrf': token, 'category': 'account',
        'body': '账号无法访问', 'email': 'visitor@example.invalid'}, follow_redirects=False)
    assert response.status_code == 303
    with sqlite3.connect(index / 'index.sqlite') as db:
        assert db.execute('SELECT user_id,email FROM contact_cases').fetchone() == (None, 'visitor@example.invalid')


def test_verified_non_school_member_uses_in_site_contact(trial):
    client, index = trial
    client.cookies.set('session', 'external-session')
    page = client.get('/contact')
    assert page.status_code == 200 and 'name="email"' not in page.text
    token = re.search(r'name="contactCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/contact', data={'contactCsrf': token, 'category': 'bug', 'body': '成员反馈'}, follow_redirects=False)
    assert response.status_code == 303
    with sqlite3.connect(index / 'index.sqlite') as db:
        assert db.execute('SELECT user_id,email FROM contact_cases').fetchone() == ('external', None)
    assert '成员反馈' in client.get('/account/contact').text
