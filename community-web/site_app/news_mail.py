"""Opt-in news delivery. All dates in the outbox are Unix seconds."""
from contextlib import closing
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import json
import logging
import secrets
import time
from urllib.parse import quote

from site_app.db import connect
from site_app.errors import ApiError
from site_app.read_api import news_source_href
from site_app.welcome_mail import RETRY_SECONDS, send_message


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS news_delivery(
        user_id TEXT PRIMARY KEY REFERENCES users(forum_user_id) ON DELETE CASCADE,
        onsite INTEGER NOT NULL DEFAULT 1 CHECK(onsite IN (0,1)),
        frequency TEXT NOT NULL DEFAULT 'off' CHECK(frequency IN ('off','instant','daily')),
        revision INTEGER NOT NULL DEFAULT 1)""")
    db.execute("""CREATE TABLE IF NOT EXISTS news_outbox(
        user_id TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
        news_id TEXT NOT NULL REFERENCES news(id) ON DELETE CASCADE,
        frequency TEXT NOT NULL CHECK(frequency IN ('instant','daily')),
        fields TEXT NOT NULL, due INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN
            ('pending','sending','cancelled','sent','failed','uncertain')),
        batch TEXT, updated INTEGER NOT NULL, PRIMARY KEY(user_id,news_id))""")
    db.execute('CREATE INDEX IF NOT EXISTS news_due ON news_outbox(status,due,user_id)')
    db.execute('CREATE INDEX IF NOT EXISTS news_batch ON news_outbox(batch) WHERE batch IS NOT NULL')


def preferences(db, actor):
    row = db.execute('SELECT onsite,frequency,revision FROM news_delivery WHERE user_id=?', (actor,)).fetchone()
    return dict(row) if row else dict(onsite=1, frequency='off', revision=0)


def configure(db, user, form, available):
    actor = user['forum_user_id']
    old = preferences(db, actor)
    revision = form.get('deliveryRevision')
    if revision is None and not any(k in form for k in ('frequency', 'onsite')):
        return  # Older forms only edit the list of fields.
    if revision != str(old['revision']):
        raise ApiError(409, 'changed', '提醒设置已更新，请刷新后再试。')
    frequency = form.get('frequency')
    onsite = form.get('onsite', '0')
    if frequency not in ('off', 'instant', 'daily') or onsite not in ('0', '1'):
        raise ApiError(422, 'invalid_field', '请选择有效的提醒方式。')
    if frequency != 'off':
        if not user['email_verified']:
            raise ApiError(403, 'email_unverified', '请先验证邮箱，再开启新闻邮件。')
        if not available and frequency != old['frequency']:
            raise ApiError(503, 'unavailable', '邮件服务暂不可用。')
    db.execute("""INSERT INTO news_delivery(user_id,onsite,frequency) VALUES(?,?,?)
        ON CONFLICT(user_id) DO UPDATE SET onsite=excluded.onsite,frequency=excluded.frequency,
        revision=news_delivery.revision+1""", (actor, int(onsite), frequency))


def cancel_unwanted(db, actor):
    db.execute("""UPDATE news_outbox AS o SET status='cancelled',batch=NULL
        WHERE user_id=? AND status IN ('pending','sending') AND NOT EXISTS (
          SELECT 1 FROM news_delivery d JOIN news_subscriptions s ON s.user_id=d.user_id
          JOIN json_each(o.fields) f ON f.value=s.field
          WHERE d.user_id=o.user_id AND d.frequency=o.frequency)""", (actor,))


def enqueue(db, news_id, fields):
    now = int(time.time())
    # Midnight UTC is 08:00 in China. Only include articles published before the cutoff.
    digest = (now // 86400 + 1) * 86400
    db.execute("""INSERT INTO news_outbox(user_id,news_id,frequency,fields,due,updated)
        SELECT d.user_id,?,d.frequency,json_group_array(s.field),
            CASE d.frequency WHEN 'daily' THEN ? ELSE ? END, ?
        FROM news_subscriptions s JOIN news_delivery d ON s.user_id=d.user_id
        JOIN users u ON u.forum_user_id=s.user_id
        WHERE u.closed=0 AND u.email_verified=1 AND d.frequency!='off'
            AND s.field IN (SELECT value FROM json_each(?))
        GROUP BY d.user_id,d.frequency ON CONFLICT(user_id,news_id) DO NOTHING""",
        (news_id, digest, now, now, json.dumps(fields)))


def claim(db, now):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("""UPDATE news_outbox SET status='uncertain',batch=NULL
                      WHERE status='sending' AND updated<=?""", (now-300,))
        row = db.execute("""SELECT user_id,news_id,frequency,due,attempts FROM news_outbox
            WHERE status='pending' AND due<=? ORDER BY due,user_id,news_id LIMIT 1""", (now,)).fetchone()
        if not row:
            return None
        batch = secrets.token_hex(16)
        db.execute("""UPDATE news_outbox SET status='sending',batch=?,updated=?,attempts=attempts+1
            WHERE user_id=? AND frequency=? AND status='pending' AND due<=?
              AND (frequency='daily' OR news_id=?)""",
            (batch, now, row['user_id'], row['frequency'], now, row['news_id']))
        return batch, row['user_id'], row['frequency'], row['attempts']+1


def message(db, config, origin, batch, actor, frequency):
    from site_app.news_subscriptions import fields_for

    user = db.execute("""SELECT u.email FROM users u JOIN news_delivery d ON d.user_id=u.forum_user_id
        WHERE d.user_id=? AND d.frequency=? AND u.email_verified=1 AND u.closed=0""",
        (actor, frequency)).fetchone()
    if not user:
        return
    selected = {r[0] for r in db.execute('SELECT field FROM news_subscriptions WHERE user_id=?', (actor,))}
    rows = db.execute("""SELECT n.*,o.fields, EXISTS (
        SELECT 1 FROM news_threads m JOIN topics t ON t.id=m.topic_id
        JOIN communities c ON c.id=t.community_id JOIN posts p ON p.topic_id=t.id AND p.post_number=1
        WHERE m.news_id=n.id AND t.state='published' AND t.visibility='public'
          AND c.visibility='public' AND p.state='published') AS visible
        FROM news_outbox o JOIN news n ON n.id=o.news_id
        WHERE o.batch=? AND o.user_id=? AND o.status='sending'
        ORDER BY n.published_at DESC,n.id""", (batch, actor)).fetchall()
    entries = []
    for row in rows:
        if (row['visible'] and row['state'] == 'published' and row['source_name'] and news_source_href(row['source_url'])
                and selected.intersection(json.loads(row['fields'])).intersection(fields_for(db, row))):
            title = ' '.join(row['title'].split())
            summary = ' '.join(row['summary'].split())
            if len(summary) > 160:
                summary = summary[:159] + '…'
            entries.append(f"{title}\n{summary}\n{origin}/news/{quote(row['slug'], safe='')}")
        else:
            with db:
                db.execute("UPDATE news_outbox SET status='cancelled',batch=NULL WHERE batch=? AND news_id=?",
                           (batch, row['id']))
    if not entries:
        return
    msg = EmailMessage()
    msg['From'] = config.sender
    msg['To'] = config.email(user['email'])
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=config.sender.rsplit('@', 1)[1])
    label = '每日新闻摘要' if frequency == 'daily' else '新闻更新'
    msg['Subject'] = f'Mathesis · {label} · {len(entries)} 篇'
    msg.set_content('你关注的数学方向有新文章。请连接校园网并登录阅读。\n\n' +
                    '\n\n'.join(entries) + f'\n\n修改频率或关闭邮件\n{origin}/news?manage=1#subscriptions')
    return msg


def process_one(settings, config):
    with closing(connect(settings.db_path)) as db:
        job = claim(db, int(time.time()))
        if not job:
            return False
        batch, actor, frequency, attempt = job
        status, error = send_message(config, lambda: message(
            db, config, settings.public_origin, batch, actor, frequency))
        if status == 'pending' and attempt > len(RETRY_SECONDS):
            status = 'failed'
        now = int(time.time())
        due = now + RETRY_SECONDS[attempt-1] if status == 'pending' else now
        with db:
            db.execute("""UPDATE news_outbox SET status=?,updated=?,due=?,batch=NULL
                          WHERE batch=? AND status='sending'""", (status, now, due, batch))
        if error:
            logging.getLogger('uvicorn.error').warning('News mail %s (%s)', status, error)
        return True
