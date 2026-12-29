"""Outbox tests use synthetic identities and an in-memory transport only."""
from contextlib import closing, contextmanager
from types import SimpleNamespace
import smtplib
import time

import pytest
from site_app import news_mail
from site_app.db import connect
from site_app.writes import _save_news, _publish_news
from test_trial_corrections import editions
from test_welcome_mail import smtp


class Mail:
    sender = 'sender@example.invalid'

    def __init__(self):
        self.sent = []
        self.failure = None

    def email(self, email):
        assert email.endswith('@example.invalid')
        return email

    @contextmanager
    def connection(self):
        yield self

    def send_message(self, msg):
        if self.failure:
            raise self.failure
        self.sent.append(msg)
        return {}


def publish(db, title='数论与代数几何新进展'):
    user = db.execute("SELECT * FROM users WHERE forum_user_id='staff'").fetchone()
    news = _save_news(db, user, dict(title=title, summary='学术报告', body='正文', sourceName='测试',
                                    sourceUrl='https://example.invalid/demo'), None)
    _publish_news(db, news['newsId'], {'expectedVersion': 1}, withdraw=False)
    return news['newsId']


def save(client, frequency, actor='member', revision=0, onsite=False):
    client.cookies.set('session', actor)
    data = {'mode':'replace', 'csrf':actor, 'previous':'math.AG,math.NT' if revision else '',
            'deliveryRevision':str(revision), 'frequency':frequency, 'field:math.NT':'1', 'field:math.AG':'1'}
    if onsite:
        data['onsite'] = '1'
    return client.post('/account/news/subscriptions', data=data, follow_redirects=False)


@pytest.fixture
def context(editions):
    client, out = editions
    client.app.state.news_mail_enabled = True
    return client, client.app.state.settings, Mail()


def test_channels_cutoff_dedup_and_withdrawal(context, monkeypatch):
    client, settings, mail = context
    clock = SimpleNamespace(time=lambda: 86401)
    monkeypatch.setattr(news_mail, 'time', clock)
    assert save(client, 'daily', onsite=True).status_code == 303
    assert save(client, 'instant', 'peer').status_code == 303
    assert save(client, 'instant', 'peer').status_code == 409
    with closing(connect(settings.db_path)) as db, db:
        first = publish(db)
        second = publish(db, '数论新结果')
        dropped = publish(db, '数论旧稿')
        _publish_news(db, dropped, {'expectedVersion':2}, withdraw=True)
        publish(db, '流体力学')
        assert {r[0] for r in db.execute("SELECT user_id FROM notifications WHERE kind='news'")} == {'member'}
        assert db.execute("SELECT count(*) FROM news_outbox WHERE status='pending'").fetchone()[0] == 4
    for _ in range(2):
        assert news_mail.process_one(settings, mail)
    assert not news_mail.process_one(settings, mail)
    assert len(mail.sent) == 2 and all(str(m['To']) == 'peer@example.invalid' for m in mail.sent)
    clock.time = lambda: 172799
    assert not news_mail.process_one(settings, mail)
    clock.time = lambda: 172800
    assert news_mail.process_one(settings, mail)
    assert not news_mail.process_one(settings, mail)
    digest = mail.sent[-1]
    assert str(digest['To']) == 'member@example.invalid' and '每日新闻摘要' in digest['Subject']
    body = digest.get_body(preferencelist=('plain',)).get_content()
    assert '阅读全文' in digest.get_body().get_content()
    assert first in body and second in body and dropped not in body and '#subscriptions' in body
    assert settings.public_origin + '/news/' in body and '学术报告' in body


def test_disable_unverified_and_stale(context):
    client, settings, mail = context
    assert save(client, 'bad').status_code == 422
    client.app.state.news_mail_enabled = False
    assert save(client, 'instant').status_code == 503
    client.app.state.news_mail_enabled = True
    assert save(client, 'instant').status_code == 303
    with closing(connect(settings.db_path)) as db, db:
        publish(db)
    assert save(client, 'off', revision=1).status_code == 303
    assert not news_mail.process_one(settings, mail)
    assert save(client, 'instant', revision=2).status_code == 303
    with closing(connect(settings.db_path)) as db, db:
        publish(db)
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
    assert news_mail.process_one(settings, mail)
    assert not mail.sent
    assert save(client, 'daily', revision=3).status_code == 403


def test_transient_retry_and_uncertain(context):
    client, settings, mail = context
    assert save(client, 'instant').status_code == 303
    with closing(connect(settings.db_path)) as db, db:
        publish(db)
    mail.failure = smtplib.SMTPDataError(451, b'temporary')
    assert news_mail.process_one(settings, mail)
    with closing(connect(settings.db_path)) as db, db:
        assert db.execute('SELECT status FROM news_outbox').fetchone()[0] == 'pending'
        db.execute('UPDATE news_outbox SET due=0')
    mail.failure = smtplib.SMTPServerDisconnected()
    assert news_mail.process_one(settings, mail)
    with closing(connect(settings.db_path)) as db:
        assert db.execute('SELECT status FROM news_outbox').fetchone()[0] == 'uncertain'
    assert not news_mail.process_one(settings, mail)


def test_worker_with_fake_smtp(smtp, editions):
    client, out = editions
    assert save(client, 'instant').status_code == 303
    with closing(connect(out/'index.sqlite')) as db, db:
        publish(db)
    client.portal.call(client.app.state.welcome_wakeup.set)
    for _ in range(120):
        if smtp.sent:
            break
        time.sleep(.05)
    assert len(smtp.sent) == 1 and '新闻更新' in smtp.sent[0]['Subject']


PREVIEW = '/account/news/preview'


def test_preview_and_send_only_to_self(context, monkeypatch):
    import re
    from site_app.pilot_mail import CampusMail

    client, settings, mail = context
    monkeypatch.setattr(CampusMail, 'from_settings', lambda settings: mail)
    client.cookies.clear()
    assert client.get(PREVIEW, follow_redirects=False).status_code == 303
    assert client.post(PREVIEW+'/send').status_code == 401
    assert save(client, 'off').status_code == 303
    with closing(connect(settings.db_path)) as db, db:
        publish(db, '数论 <b> & 代数几何')
        publish(db, '流体力学')
    page = client.get(PREVIEW)
    assert 'no-store' in page.headers['cache-control']
    assert '数论 &lt;b&gt; &amp;' in page.text and '流体力学' not in page.text
    assert not mail.sent and 'm***@example.invalid' in page.text
    data = dict(csrf='member', revision=re.search('name="revision" value="(.*?)"', page.text)[1])
    send = PREVIEW + '/send'
    assert client.post(send, data={**data, 'csrf':'bad'}).status_code == 403
    assert client.post(send, data={**data, 'email':'peer@example.invalid'}).status_code == 422
    assert client.post(send, data=data).status_code == 200
    assert client.post(send, data=data).status_code == 429
    msg, = mail.sent
    assert '【测试】' in msg['Subject'] and str(msg['To']) == 'member@example.invalid'
    assert msg.get_body().get_content().strip() in page.text
    assert '数论 <b> &' in msg.get_body(preferencelist=('plain',)).get_content()
    with closing(connect(settings.db_path)) as db:
        assert news_mail.preferences(db, 'member')['frequency'] == 'off'
        assert not db.execute('SELECT * FROM news_outbox').fetchall()


def test_preview_sample_and_revalidation(context, monkeypatch):
    from site_app.pilot_mail import CampusMail

    client, settings, mail = context
    monkeypatch.setattr(CampusMail, 'from_settings', lambda settings: mail)
    client.cookies.set('session', 'member')
    send = PREVIEW + '/send'
    with closing(connect(settings.db_path)) as db, db:
        nid = publish(db)
        letter, rev = news_mail.preview(db, 'member', settings.public_origin)
        assert '示例' in letter['intro']
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
    data = dict(csrf='member', revision=rev)
    assert client.post(send, data=data).status_code == 403
    assert '发送测试邮件</button>' not in client.get(PREVIEW).text
    with closing(connect(settings.db_path)) as db, db:
        db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='member'")
        _publish_news(db, nid, {'expectedVersion':2}, withdraw=True)
    assert client.post(send, data=data).status_code == 409
    assert news_mail.send_test(settings, 'member', 'peer@example.invalid', rev) == 'cancelled'
    with closing(connect(settings.db_path)) as db, db:
        publish(db)
        data['revision'] = news_mail.preview(db, 'member', settings.public_origin)[1]
    client.app.state.news_mail_enabled = False
    assert client.post(send, data=data).status_code == 503
    client.app.state.news_mail_enabled = True
    mail.failure = smtplib.SMTPServerDisconnected()
    assert client.post(send, data=data).status_code == 503
    assert not mail.sent
