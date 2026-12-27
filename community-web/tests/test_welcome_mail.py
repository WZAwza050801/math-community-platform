"""Exercise the real campus verification routes with an in-memory SMTP transport."""
from contextlib import closing, contextmanager
import re
import smtplib
import time
from threading import Event

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.pilot_mail import CampusMail
from test_trial_corrections import editions


ACCOUNT = dict(email='new@example.invalid', handle='new-reader', nickname='新读者', password='synthetic-password-123')
SUBJECT = '欢迎加入 Mathesis 校园内测'


@pytest.fixture
def smtp(monkeypatch):
    for key, value in {'PILOT_SMTP_HOST': 'test.example.invalid', 'PILOT_SMTP_FROM': 'team@example.invalid',
                       'PILOT_SMTP_AUTHORIZATION': 'synthetic-only', 'PILOT_SMTP_PORT': '465'}.items():
        monkeypatch.setenv(key, value)

    class Transport:
        sent = []
        error = None
        block = None
        started = Event()

        def __init__(self, host, port, *, timeout, context):
            assert host == 'test.example.invalid' and context.check_hostname and port == 465

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def login(self, user, password):
            assert (user, password) == ('team@example.invalid', 'synthetic-only')

        def send_message(self, message):
            if message['Subject'] == SUBJECT:
                self.started.set()
                if self.block:
                    assert self.block.wait(8)
                if self.error:
                    raise self.error
            self.sent.append(message)
            return {}

    monkeypatch.setattr(smtplib, 'SMTP_SSL', Transport)
    return Transport


def post(client, api, action, data):
    if api:
        return client.post('/api/v1/auth/' + action, json=data)
    return client.post('/' + action, data=data, follow_redirects=False)


def register(client, smtp, api=False):
    response = post(client, api, 'register', ACCOUNT)
    assert response.status_code == (200 if api else 303)
    assert len(smtp.sent) == 1 and '验证邮箱' in smtp.sent[0]['Subject']
    token = re.search(r'验证代码是 (\w{10})', smtp.sent[0].get_content())[1]
    return dict(email=ACCOUNT['email'], token=token)


def check_queue(path, expected):
    with closing(connect(path)) as db:
        for _ in range(200):
            rows = [tuple(r) for r in db.execute('SELECT status,attempts FROM campus_welcome_mail')]
            if rows == expected:
                return
            time.sleep(.02)
        assert rows == expected


@pytest.mark.parametrize('api', [True, False])
def test_first_verification_only(smtp, editions, api):
    client, out = editions
    path = out / 'index.sqlite'
    verify = register(client, smtp, api)
    assert post(client, api, 'verify', dict(verify, token='invalid')).status_code == 400
    check_queue(path, [])
    assert post(client, api, 'verify', verify).status_code == 200
    check_queue(path, [('sent', 1)])
    assert post(client, api, 'verify', verify).status_code == 400
    login = dict(email=ACCOUNT['email'], password=ACCOUNT['password'])
    assert post(client, True, 'login', login).status_code == 200
    assert post(client, True, 'resend-verification', dict(email=login['email'])).is_success
    assert len(smtp.sent) == 2
    message = smtp.sent[1]
    assert message['Subject'] == SUBJECT and message['To'] == ACCOUNT['email']
    assert message['From'] == 'team@example.invalid' and not message['Cc'] and not message['Bcc']
    body = message.get_content()
    assert 'new-reader，你好' in body and 'https://trial.example.invalid/account/spaces' in body
    assert verify['token'] not in body and login['password'] not in body
    assert post(client, True, 'request-password-reset', dict(email=login['email'])).status_code == 202
    assert [m['Subject'] for m in smtp.sent[2:]] == ['数学研究平台 · 重置密码']
    check_queue(path, [('sent', 1)])


def test_slow_mail_neither_blocks_verification_nor_allows_second_claim(smtp, editions):
    from site_app.welcome_mail import process_one
    client, out = editions
    settings = client.app.state.settings
    smtp.block = Event()
    try:
        assert post(client, True, 'verify', register(client, smtp)).status_code == 200
        assert smtp.started.wait(3)
        check_queue(out / 'index.sqlite', [('sending', 1)])
        assert not process_one(settings, CampusMail.from_settings(settings))
        with closing(connect(settings.db_path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            assert db.execute('SELECT email_verified FROM users WHERE handle=?', (ACCOUNT['handle'],)).fetchone()[0]
    finally:
        smtp.block.set()
    check_queue(out / 'index.sqlite', [('sent', 1)])
    assert len(smtp.sent) == 2


@pytest.mark.parametrize('failure,status', [(smtplib.SMTPDataError(550, b'rejected'), 'failed'),
                                            (smtplib.SMTPServerDisconnected('no acknowledgement'), 'uncertain')])
def test_no_blind_resend_on_rejection_or_unknown_delivery(smtp, editions, failure, status):
    from site_app.welcome_mail import process_one
    client, out = editions
    settings = client.app.state.settings
    smtp.error = failure
    assert post(client, False, 'verify', register(client, smtp)).status_code == 200
    check_queue(out / 'index.sqlite', [(status, 1)])
    assert not process_one(settings, CampusMail.from_settings(settings))
    assert post(client, True, 'login', dict(email=ACCOUNT['email'], password=ACCOUNT['password'])).status_code == 200
    assert len(smtp.sent) == 1


@pytest.mark.parametrize('closed', [True, False])
def test_restart_retries_temporary_failure_unless_account_closed(smtp, tmp_path, monkeypatch, closed):
    smtp.error = smtplib.SMTPDataError(451, b'temporary')
    with contextmanager(editions.__wrapped__)(tmp_path, monkeypatch) as (client, out):
        app = client.app
        path = out / 'index.sqlite'
        assert post(client, True, 'verify', register(client, smtp)).status_code == 200
        check_queue(path, [('pending', 1)])
    with closing(connect(path)) as db, db:
        assert db.execute('SELECT due FROM campus_welcome_mail').fetchone()[0] > time.time()
        db.execute('UPDATE campus_welcome_mail SET due=0')
        if closed:
            db.execute('UPDATE users SET closed=1 WHERE handle=?', (ACCOUNT['handle'],))
    smtp.error = None
    with TestClient(app, base_url=app.state.settings.public_origin):
        check_queue(path, [('cancelled', 2) if closed else ('sent', 2)])
    assert len(smtp.sent) == (1 if closed else 2)


def test_rollback_deduplication_and_interrupted_delivery(editions):
    from site_app.welcome_mail import _claim, enqueue
    _, out = editions
    with closing(connect(out / 'index.sqlite')) as db:
        enqueue(db, 'member')
        assert not db.execute('SELECT 1 FROM campus_welcome_mail').fetchone()
        db.execute("INSERT INTO campus_auth_events VALUES(NULL,'member','registered','2026-01-01T00:00:00Z')")
        db.commit()
        enqueue(db, 'member')
        db.rollback()
        assert not db.execute('SELECT 1 FROM campus_welcome_mail').fetchone()
        with db:
            enqueue(db, 'member')
            enqueue(db, 'member')
        now = int(time.time())
        assert tuple(_claim(db, now)) == ('member', 1)
        assert not _claim(db, now + 301)
        assert tuple(db.execute('SELECT status,error FROM campus_welcome_mail').fetchone()) == ('uncertain', 'interrupted')


def test_retry_budget_exhaustion(smtp, tmp_path, monkeypatch):
    from site_app.welcome_mail import process_one
    smtp.error = smtplib.SMTPRecipientsRefused({ACCOUNT['email']: (450, b'try later')})
    with contextmanager(editions.__wrapped__)(tmp_path, monkeypatch) as (client, out):
        settings = client.app.state.settings
        assert post(client, True, 'verify', register(client, smtp)).status_code == 200
        check_queue(settings.db_path, [('pending', 1)])
    config = CampusMail.from_settings(settings)
    with closing(connect(settings.db_path)) as db:
        for i in range(2, 6):
            assert not process_one(settings, config)
            with db:
                db.execute('UPDATE campus_welcome_mail SET due=0')
            assert process_one(settings, config)
            check_queue(settings.db_path, [('pending' if i < 5 else 'failed', i)])
        assert not process_one(settings, config)
        assert len(smtp.sent) == 1
