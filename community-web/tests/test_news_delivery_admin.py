import smtplib
from contextlib import closing

import pytest
from site_app import news_mail
from site_app.db import connect
from test_news_mail import context, editions, publish, save

ROOT = '/staff/news-mail'


def failed_batch(context, error):
    client, settings, mail = context
    assert save(client, 'daily').status_code == 303
    with closing(connect(settings.db_path)) as db, db:
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE forum_user_id='staff'""")
        publish(db)
        publish(db, '数论与新问题')
        db.execute("UPDATE news_outbox SET due=0")
    mail.failure = error
    assert news_mail.process_one(settings, mail)
    assert client.get(ROOT).status_code == 404
    assert client.post(ROOT+'/1/retry', data={'csrf':'member'}).status_code == 404
    client.cookies.set('session','staff')
    return client, settings, mail


def test_digest_history_and_retry(context):
    client, settings, mail = failed_batch(context, smtplib.SMTPDataError(550,b'private reply'))
    r = client.get(ROOT+'?frequency=daily&status=failed')
    assert 'no-store' in r.headers['cache-control']
    assert 'SMTP 550' in r.text and '2 篇' in r.text and 'private reply' not in r.text
    assert 'member@example.invalid' not in r.text
    assert 'SMTP 550' not in client.get(ROOT+'?frequency=instant').text
    assert client.get(ROOT+'?day=bad').status_code == 422
    url = ROOT+'/1/retry'
    assert client.post(url,data={'csrf':'bad'}).status_code == 403
    assert client.post(url,data={'csrf':'staff'},follow_redirects=False).status_code == 303
    assert client.post(url,data={'csrf':'staff'}).status_code == 409
    assert '重新排队' in client.get('/staff/audit').text
    mail.failure = None
    assert news_mail.process_one(settings, mail)
    assert not news_mail.process_one(settings, mail)
    assert len(mail.sent)==1 and '2 篇' in mail.sent[0]['Subject']
    history = client.get(ROOT+'?status=sent').text
    assert '第 2 次尝试' in history and '上一次 #1' in history
    assert client.post(ROOT+'/2/retry',data={'csrf':'staff'}).status_code == 409


@pytest.mark.parametrize('failure', [smtplib.SMTPServerDisconnected(), smtplib.SMTPDataError(451,b'try')])
def test_no_blind_retry(context, failure):
    client, settings, mail = failed_batch(context, failure)
    assert client.post(ROOT+'/1/retry',data={'csrf':'staff'}).status_code == 409
    assert '重新排队发送' not in client.get(ROOT).text
    assert not news_mail.process_one(settings, mail)


def test_retry_after_opt_out(context):
    client, settings, mail = failed_batch(context, smtplib.SMTPDataError(550,b'refused'))
    assert save(client,'off',revision=1).status_code == 303
    assert save(client, 'daily', revision=2).status_code == 303
    client.cookies.set('session','staff')
    assert client.post(ROOT+'/1/retry',data={'csrf':'staff'}).status_code == 409
    assert not mail.sent
