"""Durable welcome mail for first email verification in the campus trial."""
import asyncio
from contextlib import asynccontextmanager, closing
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import logging
import smtplib
import time

from site_app.db import connect
from site_app.errors import ApiError
from site_app.pilot_mail import CampusMail


log = logging.getLogger('uvicorn.error')
RETRY_SECONDS = (60, 300, 1800, 7200)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS campus_welcome_mail (
        actor_id TEXT PRIMARY KEY REFERENCES users(forum_user_id) ON DELETE CASCADE,
        status TEXT NOT NULL CHECK(status IN ('pending','sending','sent','failed','uncertain','cancelled')),
        attempts INTEGER NOT NULL DEFAULT 0, due INTEGER NOT NULL, updated INTEGER NOT NULL,
        error TEXT NOT NULL DEFAULT '')""")
    db.execute('CREATE INDEX IF NOT EXISTS welcome_due ON campus_welcome_mail(status,due)')


def enqueue(db, uid):
    """Called inside the transaction consuming the verification code. Never scan existing users."""
    now = int(time.time())
    db.execute("""INSERT INTO campus_welcome_mail(actor_id,status,due,updated)
                  SELECT ?, 'pending', ?, ?
                  WHERE EXISTS (SELECT 1 FROM campus_auth_events WHERE actor_id=? AND action='registered')
                  ON CONFLICT(actor_id) DO NOTHING""", (uid, now, now, uid))


def welcome_message(config, origin, user):
    msg = EmailMessage()
    msg['From'] = config.sender
    msg['To'] = config.email(user['email'])
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain=config.sender.rsplit('@', 1)[1])
    msg['Subject'] = '欢迎加入 Mathesis 校园内测'
    msg.set_content(f"""{user['handle']}，你好！

欢迎加入 Mathesis 数学研究平台，感谢你参与校园内测！

连接校园无线网后，用注册邮箱登录即可开始探索。
{origin}/

第一次来，可以从「开放问题」中挑一道感兴趣的题，看看它的原文出处和前置知识。部分题目还在审校中，如果发现表述或公式有误，欢迎在题目页点击「报告题目错误」。

想和同学一起推导，可以在题目页选择「一起研究」，创建研究空间并邀请好友。你们可以在群聊里交流想法，在同一块白板上写公式，再把推导整理到实时文档里。
{origin}/account/spaces

使用中遇到问题，或有想让我们增加的功能，欢迎通过站内「联系我们」告诉我们。

祝你在这里找到值得一起研究的好问题！

Mathesis 数学研究平台团队""")
    return msg


def _claim(db, now):
    # A crash could have happened after SMTP accepted a message. Never resend it blindly.
    with db:
        db.execute("""UPDATE campus_welcome_mail SET status='uncertain', updated=?, error='interrupted'
                      WHERE status='sending' AND updated<=?""", (now, now - 300))
        return db.execute("""UPDATE campus_welcome_mail SET status='sending', attempts=attempts+1, updated=?
                             WHERE actor_id=(SELECT actor_id FROM campus_welcome_mail
                               WHERE status='pending' AND due<=? ORDER BY due,actor_id LIMIT 1)
                             RETURNING actor_id,attempts""", (now, now)).fetchone()


def _deliver(db, config, origin, uid):
    def build():
        user = db.execute("""SELECT email,handle FROM users WHERE forum_user_id=?
                             AND closed=0 AND email_verified=1""", (uid,)).fetchone()
        return welcome_message(config, origin, user) if user else None

    return send_message(config, build)


def send_message(config, build, *, diagnostic=False):
    phase = 'connect'
    try:
        with config.connection() as smtp:
            msg = build()
            if msg is None:
                return 'cancelled', ''
            phase = 'sending'
            refused = smtp.send_message(msg)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
            phase = 'accepted'
    except ApiError:
        return 'cancelled', 'invalid_recipient'
    except OSError as exc:
        # SMTP exceptions inherit OSError. Only retry a known refusal or pre-send transport failure.
        if phase != 'accepted':
            if isinstance(exc, smtplib.SMTPRecipientsRefused):
                code = next(iter(exc.recipients.values()))[0]
            else:
                code = getattr(exc, 'smtp_code', None)
            if code is not None:
                reason = type(exc).__name__
                if diagnostic and isinstance(code, int) and 100 <= code <= 599:
                    reason += f'/{code}'
                return ('pending' if 400 <= code < 500 else 'failed'), reason
            return ('pending' if phase == 'connect' else 'uncertain'), type(exc).__name__
    return 'sent', ''


def process_one(settings, config):
    with closing(connect(settings.db_path)) as db:
        job = _claim(db, int(time.time()))
        if not job:
            return False
        uid, attempts = job
        status, error = _deliver(db, config, settings.public_origin, uid)
        if status == 'pending' and attempts > len(RETRY_SECONDS):
            status = 'failed'
        now = int(time.time())
        due = now + RETRY_SECONDS[attempts - 1] if status == 'pending' else now
        with db:
            db.execute("""UPDATE campus_welcome_mail SET status=?,error=?,due=?,updated=?
                          WHERE actor_id=? AND status='sending' AND attempts=?""",
                       (status, error, due, now, uid, attempts))
        if error:
            log.warning('Campus welcome mail %s after attempt %s (%s)', status, attempts, error)
        return True


@asynccontextmanager
async def delivery_worker(app):
    settings = app.state.settings
    with closing(connect(settings.db_path)) as db, db:
        initialize(db)
    try:
        config = CampusMail.from_settings(settings)
    except ApiError:
        # Registration is disabled when the trial has no mail service configured.
        yield
        return

    from site_app import news_mail
    app.state.news_mail_enabled = True
    wake = app.state.welcome_wakeup = asyncio.Event()
    stopping = False

    async def run():
        while not stopping:
            wake.clear()
            try:
                if await asyncio.to_thread(process_one, settings, config):
                    continue
                if await asyncio.to_thread(news_mail.process_one, settings, config):
                    await asyncio.sleep(0.5)
                    continue
            except Exception as exc:
                log.error('Campus welcome worker error (%s)', type(exc).__name__)
            try:
                await asyncio.wait_for(wake.wait(), timeout=30)
            except TimeoutError:
                pass

    task = asyncio.create_task(run())
    log.info('Campus welcome worker started')
    try:
        yield
    finally:
        stopping = True
        wake.set()
        await task
        app.state.welcome_wakeup = None
        app.state.news_mail_enabled = False
