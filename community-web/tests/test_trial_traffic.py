"""The campus trial only exposes aggregate traffic to current staff."""
from contextlib import closing
from datetime import datetime, timedelta
import sqlite3

from site_app import trial_traffic as stats
from site_app.db import connect
from site_app.pilot_mail import CampusMail
from test_trial_corrections import editions


HTML = {'Accept': 'text/html'}


def read(out, days=7):
    with closing(connect(out / 'index.sqlite')) as db:
        return stats.report(db, days)


def test_daily_browser_marker_and_exclusions(editions, monkeypatch):
    client, out = editions
    start = stats.now().replace(hour=23, minute=59, second=30, microsecond=0)
    monkeypatch.setattr(stats, 'now', lambda: start)
    for path in ['/health/live', '/api/v1/me', '/static/site.css', '/missing', '/staff/traffic']:
        client.get(path, headers=HTML, follow_redirects=False)
    for extra in [{'Purpose': 'prefetch'}, {'Sec-Purpose': 'prefetch;prerender'}, {'Sec-Fetch-Dest': 'iframe'}]:
        client.get('/login', headers={**HTML, **extra})
    client.get('/login')  # Non-browser check with no HTML accept header.
    assert read(out)['rows'][0]['views'] == 0
    page = client.get('/login', headers=HTML)
    assert page.status_code == 200
    cookie = page.headers['set-cookie']
    assert all(item in cookie for item in [stats.COOKIE, 'Max-Age=30', 'HttpOnly', 'Secure', 'SameSite=lax'])
    assert client.cookies[stats.COOKIE] == start.date().isoformat()
    client.get('/register', headers=HTML)
    client.cookies.set('session', 'member')
    client.get('/problems', headers=HTML)
    row = read(out)['rows'][0]
    assert (row['visitors'], row['views']) == (1, 3)
    client.cookies.clear()
    client.get('/login', headers=HTML)
    assert read(out)['rows'][0]['visitors'] == 2
    monkeypatch.setattr(stats, 'now', lambda: start + timedelta(seconds=31))
    client.get('/login', headers=HTML)
    assert [(r['visitors'], r['views']) for r in read(out)['rows']] == [(1, 1), (2, 4)]


def test_access_and_private_aggregates(editions):
    client, out = editions
    assert client.get('/staff/traffic', follow_redirects=False).status_code == 303
    for role in ['member', 'reviewer', 'publisher']:
        client.cookies.set('session', role)
        assert client.get('/staff/traffic').status_code == 404
    client.cookies.set('session', 'staff')
    assert '/staff/traffic' in client.get('/staff/workbench', headers=HTML).text
    result = client.get('/staff/traffic?days=30', headers=HTML)
    assert result.status_code == 200 and 'no-store' in result.headers['cache-control']
    assert '每日明细' in result.text and 'trial-staff-access?role=staff' in result.text
    assert 'member@example.invalid' not in result.text and 'peer@example.invalid' not in result.text
    assert read(out)['rows'][0]['views'] == 0
    assert client.get('/staff/traffic?days=99999').status_code == 422
    assert client.get('/staff/traffic?offset=-7').status_code == 422
    assert client.get('/staff/traffic?offset=7').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='staff'")
    assert client.get('/staff/traffic').status_code == 404
    assert client.get('/api/v1/trial-staff-access?role=staff').status_code == 404


def test_beijing_boundaries_auth_dedup_and_empty_days(editions, monkeypatch):
    client, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute('DELETE FROM trial_daily_traffic')
        monkeypatch.setattr(stats, 'now', lambda: datetime(2026, 1, 1, 14, tzinfo=stats.BEIJING))
        stats.initialize(db)
        monkeypatch.setattr(stats, 'now', lambda: datetime(2026, 1, 9, 12, tzinfo=stats.BEIJING))
        stats.initialize(db)
        db.executemany('INSERT INTO campus_auth_events(actor_id,action,occurred_at) VALUES (?,?,?)', [
            ('member', 'registered', '2026-01-08T15:59:59Z'),
            ('member', 'email_verified', '2026-01-08T16:00:00Z'),
            ('peer', 'registered', '2026-01-08T16:00:01Z'),
            ('member', 'login_success', '2026-01-08T16:00:02Z'),
            ('member', 'login_success', '2026-01-09T02:00:00Z'),
            ('peer', 'login_success', '2026-01-09T02:01:00Z'),
            ('peer', 'password_reset', '2026-01-09T02:02:00Z'),
            ('staff', 'login_success', '2026-01-09T16:00:00Z')])
    data = read(out)
    assert data['started'] == '2026-01-01 14:00' and data['has_older']
    assert len(data['rows']) == 7
    assert data['rows'][0] == dict(day='2026-01-09', registrations=1, verified=1, logins=2,
                                   successes=3, visitors=0, views=0)
    assert data['rows'][1]['registrations'] == 1
    assert data['rows'][2]['logins'] == data['rows'][2]['views'] == 0
    client.cookies.set('session', 'staff')
    older = client.get('/staff/traffic?days=7&offset=7')
    assert older.status_code == 200 and 'datetime="2026-01-01"' in older.text
    assert 'datetime="2026-01-03"' not in older.text


def test_busy_counter_does_not_block_page_or_mark_browser(editions, monkeypatch):
    client, out = editions
    def busy(*args):
        raise sqlite3.OperationalError('database is locked')
    monkeypatch.setattr(stats, '_increment', busy)
    assert client.get('/login', headers=HTML).status_code == 200
    assert stats.COOKIE not in client.cookies
    assert read(out)['rows'][0]['views'] == 0


def test_registration_verification_and_repeated_login_forms(editions, monkeypatch):
    client, out = editions
    monkeypatch.setenv('PILOT_SMTP_HOST', 'smtp.example.invalid')
    monkeypatch.setenv('PILOT_SMTP_FROM', 'test@example.invalid')
    monkeypatch.setenv('PILOT_SMTP_AUTHORIZATION', 'synthetic-only')
    codes = {}
    monkeypatch.setattr(CampusMail, 'send', lambda self, email, code: codes.update({email: code}))
    credentials = {'email': 'traffic@example.net', 'password': 'synthetic-password-123'}
    client.follow_redirects = False
    assert client.get('/register', headers=HTML).status_code == 200
    form = dict(credentials, handle='traffic-test', nickname='测试')
    assert client.post('/register', data=form).status_code == 303
    assert client.post('/register', data=form).status_code == 303
    assert client.post('/login', data=credentials).status_code == 403
    assert read(out)['rows'][0]['logins'] == 0
    email = credentials['email']
    assert client.post('/verify', data={'email': email, 'token': codes[email]}).status_code == 200
    assert client.post('/login', data=credentials).status_code == 303
    assert client.post('/login', data=credentials).status_code == 303
    assert client.get('/problems', headers=HTML).status_code == 200
    row = read(out)['rows'][0]
    assert (row['visitors'], row['views'], row['registrations'], row['verified'],
            row['logins'], row['successes']) == (1, 2, 1, 1, 1, 2)
