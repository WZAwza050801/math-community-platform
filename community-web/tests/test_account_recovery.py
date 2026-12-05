"""Recovery security checks use synthetic databases and mail doubles only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event
from urllib.parse import urlencode
import asyncio
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app import pilot_mail, writes
from site_app.config import Settings
from site_app.db import connect, hash_password
from site_app.errors import ApiError
from site_app.main import create_app

REQUEST = '/api/v1/auth/request-password-reset'
RESET = '/api/v1/auth/reset-password'
EMAIL = 'alice@campus.test'
OLD_PASSWORD = 'old-synthetic-password'
NEW_PASSWORD = 'new-synthetic-password'
RECOVERY_SEND = pilot_mail.CampusMail.send_recovery
VERIFY_SEND = pilot_mail.CampusMail.send


class Clock(datetime):
    current = datetime(2026, 12, 2, 12, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)


@pytest.fixture(autouse=True)
def isolated_mail(monkeypatch):
    for key, value in {
        'PILOT_SMTP_HOST': 'smtp.example.test', 'PILOT_SMTP_PORT': '465',
        'PILOT_SMTP_FROM': 'sender@example.test', 'PILOT_SMTP_AUTHORIZATION': 'synthetic-only',
        'PILOT_EMAIL_DOMAINS': 'campus.test',
    }.items():
        monkeypatch.setenv(key, value)
    def forbidden_smtp(*args, **kwargs):
        pytest.fail('Real SMTP must never run in recovery tests')
    monkeypatch.setattr(pilot_mail.smtplib, 'SMTP_SSL', forbidden_smtp)
    monkeypatch.setattr(Clock, 'current', datetime(2026, 12, 2, 12, tzinfo=UTC))
    monkeypatch.setattr(pilot_mail, 'datetime', Clock)
    monkeypatch.setattr(pilot_mail.CampusMail, 'send', lambda *args: None)
    sent = []
    monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery', lambda self, to, code: sent.append((to, code)))
    return sent


@pytest.fixture
def settings(tmp_path):
    return Settings('staging', tmp_path / 'recovery.sqlite', False, 'synthetic-secret-' * 3,
                    'https://pilot.example.test')


@contextmanager
def database(settings):
    with closing(connect(settings.db_path)) as db:
        with db:
            yield db


def seed(settings):
    with database(settings) as db:
        for uid, verified, closed in [('alice', 1, 0), ('bob', 1, 0), ('pending', 0, 0), ('closed', 1, 1)]:
            db.execute('INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified,closed,roles) '
                       'VALUES(?,?,?,?,?,?,?,?)',
                       (uid, uid, uid + '@campus.test', hash_password(OLD_PASSWORD, uid), uid,
                        verified, closed, '["member","staff"]' if uid == 'alice' else '["member"]'))


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), base_url=settings.public_origin) as instance:
        seed(settings)
        yield instance


def reset_payload(code, **extra):
    return {'email': EMAIL, 'token': code, 'password': NEW_PASSWORD,
            'passwordConfirmation': NEW_PASSWORD, **extra}


def issue(client, sent):
    response = client.post(REQUEST, json={'email': EMAIL})
    assert response.status_code == 202
    return sent[-1][1]


def private(response):
    assert response.headers['cache-control'] == 'private, no-store'


@pytest.mark.parametrize('changes,missing,available', [
    ({}, None, True), ({'env': 'dev'}, None, False), ({'env': 'test'}, None, False),
    ({'env': 'production'}, None, False), ({'demo_fixtures': True}, None, False),
    ({'public_origin': 'http://pilot.example.test'}, None, False),
    ({'session_secret': 'short'}, None, False), ({}, 'PILOT_SMTP_AUTHORIZATION', False),
    ({}, 'PILOT_SMTP_HOST', False), ({}, 'PILOT_EMAIL_DOMAINS', False),
    ({}, 'PILOT_SMTP_FROM', False),
])
def test_recovery_capability_gate_matrix(settings, monkeypatch, changes, missing, available):
    if missing:
        monkeypatch.delenv(missing)
    settings = replace(settings, **changes)
    with TestClient(create_app(settings)) as c:
        page = c.get('/recovery')
        assert page.status_code == (200 if available else 503)
        private(page)
        assert page.headers['referrer-policy'] == 'no-referrer'
        assert ('action="/recovery"' in page.text) == available
        assert ('href="/recovery"' in c.get('/login').text) == available
        if not available:
            for path in (REQUEST, RESET, '/recovery'):
                response = c.post(path, json={'email': EMAIL, 'action': 'request'})
                assert response.status_code == 503
                private(response)


def test_request_response_does_not_reveal_account_state(client, settings, isolated_mail, monkeypatch):
    responses = [client.post(REQUEST, json={'email': email}) for email in
                 (EMAIL, 'missing@campus.test', 'pending@campus.test', 'closed@campus.test')]
    assert all(r.status_code == 202 and r.json() == responses[0].json() for r in responses)
    assert [to for to, code in isolated_mail] == [EMAIL]
    for response in responses:
        private(response)
    with database(settings) as db:
        assert [r[0] for r in db.execute('SELECT forum_user_id FROM email_tokens')] == ['alice']
    Clock.current += timedelta(seconds=60)
    def failed_delivery(self, to, code):
        # Delivery observes committed data and can take a separate write lock.
        with database(settings) as db:
            db.execute('BEGIN IMMEDIATE')
            assert db.execute('SELECT token FROM email_tokens WHERE token=?',
                              (self.recovery_digest('alice', code),)).fetchone()
        raise ApiError(503, 'mail_unavailable', 'synthetic mail failure')
    monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery', failed_delivery)
    response = client.post(REQUEST, json={'email': EMAIL})
    assert response.status_code == 202 and response.json() == responses[0].json()
    private(response)
    monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery',
                        lambda *args: (_ for _ in ()).throw(ApiError(503, 'unexpected', 'synthetic')))
    Clock.current += timedelta(seconds=60)
    response = client.post(REQUEST, json={'email': EMAIL})
    assert response.status_code == 202 and response.json() == responses[0].json()
    private(response)


@pytest.mark.parametrize('path', [REQUEST, '/recovery'])
def test_recovery_response_sent_while_smtp_blocked(client, settings, monkeypatch, path):
    response_complete, smtp_entered, release, smtp_finished, db_closed = (Event() for _ in range(5))
    observations = []
    original_db = writes._db

    @contextmanager
    def tracked_db(request):
        with original_db(request) as conn:
            yield conn
        # Check on the request worker thread, so this cannot be a thread-affinity error.
        with pytest.raises(sqlite3.ProgrammingError, match='closed'):
            conn.execute('SELECT 1')
        db_closed.set()

    class BlockingSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def login(self, *args):
            pass

        def send_message(self, message):
            code = message.get_content().split('代码是 ', 1)[1].split('，', 1)[0]
            config = pilot_mail.CampusMail.from_settings(settings)
            # A different connection sees the committed digest and acquires a write lock.
            with database(settings) as db:
                db.execute('BEGIN IMMEDIATE')
                committed = db.execute('SELECT 1 FROM email_tokens WHERE token=? AND purpose=?',
                                       (config.recovery_digest('alice', code),
                                        pilot_mail.RECOVERY_PURPOSE)).fetchone() is not None
            observations.append((db_closed.is_set(), committed))
            smtp_entered.set()
            if not release.wait(10):
                observations.append('SMTP release timed out')
            smtp_finished.set()
            return {}

    monkeypatch.setattr(writes, '_db', tracked_db)
    monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery', RECOVERY_SEND)
    monkeypatch.setattr(pilot_mail.smtplib, 'SMTP_SSL', BlockingSMTP)

    async def exercise():
        messages = []
        body = (json.dumps({'email': EMAIL}).encode() if path == REQUEST else
                urlencode({'action': 'request', 'email': EMAIL}).encode())
        content_type = b'application/json' if path == REQUEST else b'application/x-www-form-urlencoded'
        scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'},
                 'http_version': '1.1', 'method': 'POST', 'scheme': 'https',
                 'path': path, 'raw_path': path.encode(), 'query_string': b'', 'root_path': '',
                 'headers': [(b'host', b'pilot.example.test'), (b'content-type', content_type),
                             (b'content-length', str(len(body)).encode())],
                 'client': ('127.0.0.1', 12345), 'server': ('pilot.example.test', 443)}
        received = False
        disconnected = asyncio.Event()

        async def receive():
            nonlocal received
            if not received:
                received = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            await disconnected.wait()
            return {'type': 'http.disconnect'}

        async def send(message):
            # This is the outermost send passed to the complete application, middleware included.
            messages.append(dict(message))
            if message['type'] == 'http.response.body' and not message.get('more_body', False):
                response_complete.set()

        task = asyncio.create_task(client.app(scope, receive, send))
        try:
            assert await asyncio.to_thread(response_complete.wait, 5), 'complete response not sent'
            assert await asyncio.to_thread(smtp_entered.wait, 5), 'SMTP double not entered'
            assert not release.is_set() and not smtp_finished.is_set() and not task.done()
            start, = [m for m in messages if m['type'] == 'http.response.start']
            assert start['status'] == 202
            headers = dict(start['headers'])
            assert headers[b'cache-control'] == b'private, no-store'
            content = b''.join(m.get('body', b'') for m in messages if m['type'] == 'http.response.body')
            if path == REQUEST:
                assert json.loads(content)['ok'] is True
            else:
                assert headers[b'referrer-policy'] == b'no-referrer'
                assert '如果该邮箱对应可恢复账号' in content.decode()
            assert observations == [(True, True)]
        finally:
            release.set()
            await asyncio.wait_for(task, 5)
        assert smtp_finished.is_set() and observations == [(True, True)]

    asyncio.run(exercise())


@pytest.mark.parametrize('path', [REQUEST, '/recovery'])
@pytest.mark.parametrize('failure', ['smtp', 'api', 'unexpected'])
def test_recovery_background_failure_is_private(client, settings, monkeypatch, caplog, path, failure):
    secrets = (EMAIL, 'CODE-PRIVATE-MARKER', 'AUTH-PRIVATE-MARKER')
    private_error = ' '.join(secrets)
    if failure == 'smtp':
        class FailedSMTP:
            def __init__(self, *args, **kwargs):
                raise OSError(private_error)
        monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery', RECOVERY_SEND)
        monkeypatch.setattr(pilot_mail.smtplib, 'SMTP_SSL', FailedSMTP)
    else:
        def failed_delivery(*args):
            if failure == 'api':
                raise ApiError(503, 'unexpected', private_error)
            raise RuntimeError(private_error)
        monkeypatch.setattr(pilot_mail.CampusMail, 'send_recovery', failed_delivery)
    responses = []
    for email in (EMAIL, 'missing@campus.test'):
        responses.append(client.post(path, json={'email': email}) if path == REQUEST else
                         client.post(path, data={'action': 'request', 'email': email}))
    assert all(r.status_code == 202 for r in responses)
    for response in responses:
        private(response)
    if path == REQUEST:
        assert responses[0].json() == responses[1].json()
    else:
        assert all('如果该邮箱对应可恢复账号' in r.text for r in responses)
        assert all(r.headers['referrer-policy'] == 'no-referrer' for r in responses)
    expected = {'smtp': 'ApiError', 'api': 'ApiError', 'unexpected': 'RuntimeError'}[failure]
    records = [r for r in caplog.records if r.name in {'site_app.writes', 'site_app.pilot_mail'}]
    assert any(r.getMessage() == 'recovery mail delivery error: ' + expected for r in records)
    assert all(r.exc_info is None and r.stack_info is None for r in records)
    assert all(secret not in caplog.text for secret in secrets)


@pytest.mark.parametrize('path', [REQUEST, '/recovery'])
def test_recovery_background_skips_ineligible_and_cooldown(client, isolated_mail, path):
    for email in (EMAIL, EMAIL, 'missing@campus.test', 'pending@campus.test', 'closed@campus.test'):
        response = (client.post(path, json={'email': email}) if path == REQUEST else
                    client.post(path, data={'action': 'request', 'email': email}))
        assert response.status_code == 202
        private(response)
    assert len(isolated_mail) == 1 and isolated_mail[0][0] == EMAIL


@pytest.mark.parametrize('path', [REQUEST, '/recovery'])
def test_recovery_commit_failure_never_schedules_delivery(client, settings, isolated_mail, monkeypatch, path):
    from site_app import db as db_module
    scheduled, connections = [], []

    class FailingCommit:
        def __init__(self, conn):
            self.conn, self.commits, self.closed = conn, 0, False

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def commit(self):
            self.commits += 1
            if self.commits == 2:  # Limit commit succeeds; token commit fails.
                raise sqlite3.OperationalError('synthetic commit failure')
            self.conn.commit()

        def close(self):
            self.conn.close()
            self.closed = True

    def failing_connect(path):
        conn = FailingCommit(connect(path))
        connections.append(conn)
        return conn

    monkeypatch.setattr(db_module, 'connect', failing_connect)
    monkeypatch.setattr(writes.BackgroundTasks, 'add_task', lambda *args, **kwargs: scheduled.append(args))
    with pytest.raises(sqlite3.OperationalError, match='synthetic commit failure'):
        if path == REQUEST:
            client.post(path, json={'email': EMAIL})
        else:
            client.post(path, data={'action': 'request', 'email': EMAIL})
    assert not scheduled and not isolated_mail
    assert connections and all(conn.closed for conn in connections)
    with database(settings) as db:
        assert db.execute('SELECT count(*) FROM email_tokens').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM campus_login_windows').fetchone()[0] == 2


def test_recovery_token_digest_purpose_expiry_and_resend(client, settings, isolated_mail):
    config = pilot_mail.CampusMail.from_settings(settings)
    first = issue(client, isolated_mail)
    with database(settings) as db:
        row = db.execute('SELECT * FROM email_tokens').fetchone()
        assert row['token'] == config.recovery_digest('alice', first) != first
        assert row['purpose'] == pilot_mail.RECOVERY_PURPOSE
        assert row['expires_at'] == '2026-12-02T12:15:00Z'
        assert config.recovery_digest('bob', first) != row['token'] != config.digest('alice', first)
        db.execute("INSERT INTO email_tokens VALUES('demo-verify','alice','verify','2999-01-01T00:00:00Z',0)")
        db.execute('INSERT INTO email_tokens VALUES(?,?,?,?,0)',
                   (config.digest('alice', first), 'alice', pilot_mail.PURPOSE, '2999-01-01T00:00:00Z'))
    assert client.post(RESET, json=reset_payload(first, email='bob@campus.test')).status_code == 400
    Clock.current += timedelta(seconds=59)
    assert client.post(REQUEST, json={'email': EMAIL}).status_code == 202
    assert len(isolated_mail) == 1
    Clock.current += timedelta(seconds=1)
    assert client.post(REQUEST, json={'email': EMAIL}).status_code == 202
    second = isolated_mail[-1][1]
    assert len(isolated_mail) == 2
    assert client.post(RESET, json=reset_payload(first)).status_code == 400
    with database(settings) as db:
        assert db.execute('SELECT count(*) FROM email_tokens WHERE purpose<>?',
                          (pilot_mail.RECOVERY_PURPOSE,)).fetchone()[0] == 2
    Clock.current += timedelta(seconds=900)
    assert client.post(RESET, json=reset_payload(second)).status_code == 400
    assert client.post(RESET, json=reset_payload(first)).status_code == 400


def test_verification_purposes_cannot_reset_password(client, settings):
    config = pilot_mail.CampusMail.from_settings(settings)
    code = '23456789AB'
    with database(settings) as db:
        for token, purpose in [(code, 'verify'), (config.digest('alice', code), pilot_mail.PURPOSE)]:
            db.execute('INSERT INTO email_tokens VALUES(?,?,?,?,0)',
                       (token, 'alice', purpose, '2999-01-01T00:00:00Z'))
    assert client.post(RESET, json=reset_payload(code)).status_code == 400


def test_demo_mailboxes_only_expose_verify_purpose(settings):
    settings = replace(settings, env='test', demo_fixtures=True)
    with TestClient(create_app(settings)) as c:
        with database(settings) as db:
            uid = db.execute('SELECT forum_user_id FROM users LIMIT 1').fetchone()[0]
            for marker, purpose in [('VISIBLE-VERIFY', 'verify'), ('HIDDEN-PILOT', pilot_mail.PURPOSE),
                                    ('HIDDEN-RECOVERY', pilot_mail.RECOVERY_PURPOSE)]:
                db.execute('INSERT INTO email_tokens VALUES(?,?,?,?,0)',
                           (marker, uid, purpose, '2999-01-01T00:00:00Z'))
        for path in ('/api/v1/demo/mailbox', '/demo/mailbox'):
            response = c.get(path)
            assert response.status_code == 200 and 'VISIBLE-VERIFY' in response.text
            assert 'HIDDEN-PILOT' not in response.text and 'HIDDEN-RECOVERY' not in response.text


@pytest.mark.parametrize('path,operation,limit', [(REQUEST, 'recovery-mail', 5), (RESET, 'recovery-reset', 12)])
def test_recovery_limits_persist_across_restart(client, settings, path, operation, limit):
    payload = reset_payload('23456789AB', email='missing@campus.test')
    expected = 202 if path == REQUEST else 400
    for _ in range(limit):
        assert client.post(path, json=payload).status_code == expected
    with TestClient(create_app(settings)) as restarted:
        denied = restarted.post(path, json=payload)
        assert denied.status_code == 429
        private(denied)
        other = RESET if path == REQUEST else REQUEST
        assert restarted.post(other, json=payload).status_code == (400 if other == RESET else 202)
    with database(settings) as db:
        scopes = [r[0] for r in db.execute('SELECT scope FROM campus_login_windows')]
        assert operation + ':all' in scopes and all('campus.test' not in s for s in scopes)


@pytest.mark.parametrize('path,operation,total', [(REQUEST, 'recovery-mail', 300), (RESET, 'recovery-reset', 800)])
def test_recovery_global_limits(client, settings, path, operation, total):
    with database(settings) as db:
        db.execute('INSERT INTO campus_login_windows VALUES(?,?,?)',
                   (operation + ':all', int(Clock.current.timestamp()) // 900, total))
    response = client.post(path, json=reset_payload('23456789AB', email='new@campus.test'))
    assert response.status_code == 429
    private(response)


def add_sessions(settings):
    with database(settings) as db:
        for token, uid in [('alice-cookie', 'alice'), ('alice-bearer', 'alice'), ('bob-session', 'bob')]:
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)', (token, uid, 'csrf-' + token, '2999-01-01T00:00:00Z'))


def test_reset_changes_password_and_revokes_all_sessions(client, settings, isolated_mail):
    add_sessions(settings)
    code = issue(client, isolated_mail)
    client.cookies.set('session', 'alice-cookie')
    response = client.post(RESET, json=reset_payload(code))
    assert response.status_code == 200 and response.json() == {'ok': True, 'sessionsRevoked': True}
    assert 'session=""' in response.headers['set-cookie']
    private(response)
    assert client.post(RESET, json=reset_payload(code)).status_code == 400
    for token in ('alice-cookie', 'alice-bearer'):
        assert client.get('/api/v1/me', headers={'Authorization': 'Bearer ' + token}).status_code == 401
    client.cookies.clear()
    client.cookies.set('session', 'alice-cookie')
    assert client.get('/api/v1/me').status_code == 401
    assert client.get('/api/v1/me', headers={'Authorization': 'Bearer bob-session'}).status_code == 200
    with database(settings) as db:
        user = db.execute("SELECT * FROM users WHERE forum_user_id='alice'").fetchone()
        assert user['password_hash'].startswith('scrypt$')
        assert user['email_verified'] == 1 and user['closed'] == 0 and user['roles'] == '["member","staff"]'
        assert db.execute("SELECT count(*) FROM email_tokens WHERE forum_user_id='alice' AND purpose=?",
                          (pilot_mail.RECOVERY_PURPOSE,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM campus_auth_events WHERE action='password_reset'").fetchone()[0] == 1
    assert client.post('/api/v1/auth/login', json={'email': EMAIL, 'password': OLD_PASSWORD}).status_code == 401
    assert client.post('/api/v1/auth/login', json={'email': EMAIL, 'password': NEW_PASSWORD}).status_code == 200


def security_snapshot(settings):
    with database(settings) as db:
        return {table: [tuple(row) for row in db.execute('SELECT * FROM ' + table)]
                for table in ('users', 'email_tokens', 'sessions', 'campus_auth_events')}


@pytest.mark.parametrize('trigger', [
    "BEFORE DELETE ON sessions WHEN OLD.forum_user_id='alice'",
    "BEFORE DELETE ON email_tokens WHEN OLD.purpose='pilot-password-reset'",
    "BEFORE INSERT ON campus_auth_events WHEN NEW.action='password_reset'",
])
def test_reset_failure_rolls_back_all_security_changes(client, settings, isolated_mail, trigger):
    code = issue(client, isolated_mail)
    add_sessions(settings)
    before = security_snapshot(settings)
    with database(settings) as db:
        db.execute("CREATE TRIGGER synthetic_reset_failure " + trigger +
                   " BEGIN SELECT RAISE(ABORT,'synthetic recovery rollback'); END")
    with pytest.raises(sqlite3.IntegrityError, match='synthetic recovery rollback'):
        client.post(RESET, json=reset_payload(code))
    assert security_snapshot(settings) == before


def test_concurrent_resets_have_one_winner(client, settings, isolated_mail, monkeypatch):
    code = issue(client, isolated_mail)
    add_sessions(settings)
    barrier = Barrier(2)
    original = pilot_mail.password_hash
    def synchronized_hash(password):
        barrier.wait(timeout=10)
        return original(password)
    monkeypatch.setattr(pilot_mail, 'password_hash', synchronized_hash)
    config = pilot_mail.CampusMail.from_settings(settings)
    def attempt():
        try:
            with database(settings) as db:
                pilot_mail.reset_password(db, config, reset_payload(code))
            return 200
        except ApiError as exc:
            return exc.status
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(attempt) for _ in range(2)]
        assert sorted(f.result(timeout=20) for f in futures) == [200, 400]
    with database(settings) as db:
        assert db.execute("SELECT count(*) FROM campus_auth_events WHERE action='password_reset'").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM sessions WHERE forum_user_id='alice'").fetchone()[0] == 0


def test_reset_wins_before_login_session_insert(client, settings, isolated_mail, monkeypatch):
    code = issue(client, isolated_mail)
    checked, resume = Event(), Event()
    original = writes._password_ok
    def paused_check(password, stored):
        result = original(password, stored)
        checked.set()
        assert resume.wait(timeout=10)
        return result
    monkeypatch.setattr(writes, '_password_ok', paused_check)
    def login():
        try:
            with database(settings) as db:
                writes._login(db, {'email': EMAIL, 'password': OLD_PASSWORD}, campus=True)
            return 200
        except ApiError as exc:
            return exc.status
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(login)
        try:
            assert checked.wait(timeout=10)
            assert client.post(RESET, json=reset_payload(code)).status_code == 200
        finally:
            resume.set()
        assert future.result(timeout=15) == 401
    with database(settings) as db:
        assert db.execute("SELECT count(*) FROM sessions WHERE forum_user_id='alice'").fetchone()[0] == 0


def test_reset_revokes_session_committed_before_it(client, isolated_mail):
    code = issue(client, isolated_mail)
    login = client.post('/api/v1/auth/login', json={'email': EMAIL, 'password': OLD_PASSWORD})
    assert login.status_code == 200
    token = login.json()['token']
    assert client.post(RESET, json=reset_payload(code)).status_code == 200
    assert client.get('/api/v1/me', headers={'Authorization': 'Bearer ' + token}).status_code == 401


def test_expiry_and_account_changes_during_hashing_are_rechecked(client, settings, isolated_mail, monkeypatch):
    code = issue(client, isolated_mail)
    original = pilot_mail.password_hash
    def delayed_hash(password):
        result = original(password)
        Clock.current += timedelta(seconds=900)
        return result
    monkeypatch.setattr(pilot_mail, 'password_hash', delayed_hash)
    before = security_snapshot(settings)
    assert client.post(RESET, json=reset_payload(code)).status_code == 400
    assert security_snapshot(settings) == before


@pytest.mark.parametrize('change', ["closed=1", "email_verified=0", "password_hash='changed$hash'"])
def test_account_state_is_rechecked_under_reset_lock(client, settings, isolated_mail, monkeypatch, change):
    code = issue(client, isolated_mail)
    original = pilot_mail.password_hash
    def state_change(password):
        result = original(password)
        with database(settings) as db:
            db.execute("UPDATE users SET " + change + " WHERE forum_user_id='alice'")
        return result
    monkeypatch.setattr(pilot_mail, 'password_hash', state_change)
    assert client.post(RESET, json=reset_payload(code)).status_code == 400
    with database(settings) as db:
        assert db.execute("SELECT count(*) FROM campus_auth_events WHERE action='password_reset'").fetchone()[0] == 0
        assert db.execute('SELECT consumed FROM email_tokens WHERE purpose=?',
                          (pilot_mail.RECOVERY_PURPOSE,)).fetchone()[0] == 0


def test_closure_invalidates_recovery_and_blocks_reset(client, settings, isolated_mail):
    code = issue(client, isolated_mail)
    add_sessions(settings)
    client.cookies.set('session', 'alice-cookie')
    response = client.post('/api/v1/account/closure', json={
        'email': EMAIL, 'password': OLD_PASSWORD, 'confirmation': '注销社区账号', 'intentId': 'recovery-closure-test'})
    assert response.status_code == 200
    assert client.post(RESET, json=reset_payload(code)).status_code == 400
    count = len(isolated_mail)
    assert client.post(REQUEST, json={'email': EMAIL}).status_code == 202
    assert len(isolated_mail) == count
    with database(settings) as db:
        assert db.execute("SELECT count(*) FROM email_tokens WHERE forum_user_id='alice'").fetchone()[0] == 0


@pytest.mark.parametrize('password,confirmation', [('short', 'short'), ('x' * 257, 'x' * 257),
                                                   (NEW_PASSWORD, 'different-password'), (None, None)])
def test_reset_rejects_invalid_password_without_consuming_code(client, settings, isolated_mail, password, confirmation):
    code = issue(client, isolated_mail)
    before = security_snapshot(settings)
    response = client.post(RESET, json=reset_payload(code, password=password, passwordConfirmation=confirmation))
    assert response.status_code == 422
    private(response)
    assert security_snapshot(settings) == before


def test_malformed_recovery_requests_are_private(client):
    for path in (REQUEST, RESET, '/recovery'):
        for content in ('{broken-json', '[1, 2]'):
            response = client.post(path, content=content, headers={'Content-Type': 'application/json'})
            assert response.status_code == 422
            private(response)
    for value in ('outside@outside.test', '', None, ['alice@campus.test']):
        response = client.post(REQUEST, json={'email': value})
        assert response.status_code == 422
        private(response)


def test_consumed_recovery_code_is_rejected(client, settings, isolated_mail):
    code = issue(client, isolated_mail)
    with database(settings) as db:
        db.execute('UPDATE email_tokens SET consumed=1 WHERE purpose=?', (pilot_mail.RECOVERY_PURPOSE,))
    before = security_snapshot(settings)
    assert client.post(RESET, json=reset_payload(code)).status_code == 400
    assert security_snapshot(settings) == before


def test_reusing_same_password_still_changes_hash_and_revokes_sessions(client, settings, isolated_mail):
    first = issue(client, isolated_mail)
    assert client.post(RESET, json=reset_payload(first)).status_code == 200
    with database(settings) as db:
        previous = db.execute("SELECT password_hash FROM users WHERE forum_user_id='alice'").fetchone()[0]
    Clock.current += timedelta(seconds=60)
    second = issue(client, isolated_mail)
    add_sessions(settings)
    assert client.post(RESET, json=reset_payload(second)).status_code == 200
    with database(settings) as db:
        current = db.execute("SELECT password_hash FROM users WHERE forum_user_id='alice'").fetchone()[0]
        assert current != previous and pilot_mail.password_matches(NEW_PASSWORD, current)
        assert db.execute("SELECT count(*) FROM sessions WHERE forum_user_id='alice'").fetchone()[0] == 0


def test_mail_transport_and_purpose_specific_messages(settings, monkeypatch):
    config = pilot_mail.CampusMail.from_settings(settings)
    delivered = []
    class FakeSMTP:
        def __init__(self, host, port, *, timeout, context):
            assert host == 'smtp.example.test' and port == 465 and timeout == 8
            assert context.minimum_version == pilot_mail.ssl.TLSVersion.TLSv1_2
            assert context.check_hostname and context.verify_mode == pilot_mail.ssl.CERT_REQUIRED
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def login(self, sender, authorization):
            assert sender == config.sender and authorization == 'synthetic-only'
        def send_message(self, message):
            delivered.append(message)
            return {}
    monkeypatch.setattr(pilot_mail.smtplib, 'SMTP_SSL', FakeSMTP)
    VERIFY_SEND(config, EMAIL, 'VERIFY-CODE')
    RECOVERY_SEND(config, EMAIL, 'RESET-CODE')
    assert [str(m['Subject']) for m in delivered] == ['数学研究平台 · 验证校园邮箱', '数学研究平台 · 重置密码']
    assert '30 分钟' in delivered[0].get_content() and 'VERIFY-CODE' in delivered[0].get_content()
    assert '15 分钟' in delivered[1].get_content() and 'RESET-CODE' in delivered[1].get_content()
    assert '/recovery' in delivered[1].get_content()


def test_mail_failure_log_excludes_private_values(settings, monkeypatch, caplog):
    config = pilot_mail.CampusMail.from_settings(settings)
    def fail(*args, **kwargs):
        raise OSError('synthetic-private-error ' + EMAIL + ' SECRET-CODE synthetic-only')
    monkeypatch.setattr(pilot_mail.smtplib, 'SMTP_SSL', fail)
    with pytest.raises(ApiError) as error:
        RECOVERY_SEND(config, EMAIL, 'SECRET-CODE')
    assert error.value.code == 'mail_unavailable'
    assert 'OSError' in caplog.text
    assert EMAIL not in caplog.text and 'SECRET-CODE' not in caplog.text and 'synthetic-only' not in caplog.text


def test_recovery_web_flow_and_sensitive_responses(client, settings, isolated_mail):
    page = client.get('/recovery', params={'token': 'URL-SECRET', 'password': 'URL-PASSWORD', 'next': '//outside.test'})
    assert page.status_code == 200 and page.text.count('action="/recovery"') == 2
    assert 'URL-SECRET' not in page.text and 'URL-PASSWORD' not in page.text and 'name="next"' not in page.text
    assert 'autocomplete="new-password"' in page.text and 'name="passwordConfirmation"' in page.text
    private(page)
    assert page.headers['referrer-policy'] == 'no-referrer'
    response = client.post('/recovery', data={'action': 'request', 'email': EMAIL})
    assert response.status_code == 202
    private(response)
    code = isolated_mail[-1][1]
    failed = client.post('/recovery', data={**reset_payload(code), 'action': 'reset', 'passwordConfirmation': 'mismatch'})
    assert failed.status_code == 422
    assert code not in failed.text and NEW_PASSWORD not in failed.text
    assert EMAIL in failed.text
    private(failed)
    invalid = client.post('/recovery', data={'action': 'unknown'})
    assert invalid.status_code == 422
    private(invalid)
    client.cookies.set('session', 'obsolete-browser-cookie')
    done = client.post('/recovery', data={**reset_payload(code), 'action': 'reset'})
    assert done.status_code == 200 and '所有设备上的登录已失效' in done.text
    assert 'action="/recovery"' not in done.text and code not in done.text and NEW_PASSWORD not in done.text
    assert 'session=""' in done.headers['set-cookie']
    assert client.get('/api/v1/me').status_code == 401
    private(done)
    assert done.headers['referrer-policy'] == 'no-referrer'
