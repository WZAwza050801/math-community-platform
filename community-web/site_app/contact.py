"""Private contact requests for members and visitors; staff replies are audited."""
from __future__ import annotations

from email.message import EmailMessage
import hashlib
import hmac
from ipaddress import ip_address
import os
import re
import secrets
import sqlite3
import time
from urllib.parse import parse_qs, urlsplit

from anyio import to_thread
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from site_app.errors import ApiError
from site_app.pilot_mail import CampusMail, EMAIL
from site_app.writes import (_check_staff_csrf, _db, _html, _now, _notify, _optional_user,
                             _private_error, _require_role, _require_user)

CONTACT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS contact_cases (
  id TEXT PRIMARY KEY, user_id TEXT, email TEXT, category TEXT NOT NULL,
  body TEXT NOT NULL, state TEXT NOT NULL, reply TEXT, replied_by TEXT,
  created_at TEXT NOT NULL, replied_at TEXT,
  FOREIGN KEY(user_id) REFERENCES users(forum_user_id)
);
CREATE INDEX IF NOT EXISTS contact_cases_state ON contact_cases(state, created_at, id);
CREATE INDEX IF NOT EXISTS contact_cases_user ON contact_cases(user_id, created_at, id);
CREATE TABLE IF NOT EXISTS contact_handling (
  case_id TEXT PRIMARY KEY REFERENCES contact_cases(id) ON DELETE CASCADE,
  started_by TEXT NOT NULL, started_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS contact_limits (
  scope TEXT NOT NULL, window INTEGER NOT NULL, attempts INTEGER NOT NULL,
  PRIMARY KEY(scope, window)
);
'''
CATEGORIES = {'account': '账号问题', 'bug': '功能故障', 'content': '问题库内容', 'suggestion': '意见建议', 'other': '其他'}
CASE_ID = re.compile(r'ct-[0-9a-f]{24}\Z')
CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


async def _form(request: Request, *, max_bytes: int = 65536, max_fields: int = 8) -> dict:
    if request.headers.get('content-type', '').split(';', 1)[0].lower() != 'application/x-www-form-urlencoded':
        raise ApiError(415, 'invalid_form', '请使用网页表单提交。')
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > max_bytes:
            raise ApiError(413, 'too_large', '提交内容过长。')
    try:
        parsed = parse_qs(raw.decode('utf-8'), keep_blank_values=True, max_num_fields=max_fields, strict_parsing=True)
    except (UnicodeError, ValueError):
        raise ApiError(422, 'invalid_form', '表单无效。') from None
    if any(len(values) != 1 for values in parsed.values()):
        raise ApiError(422, 'invalid_form', '表单无效。')
    return {key: value[0] for key, value in parsed.items()}


def _private(response):
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def _contact_member(conn, request):
    user = _optional_user(conn, request)
    if not user or user['closed']:
        return None
    if (getattr(request.app.state, 'research_access_mode', None) == 'campus'
            and (not user['email_verified'] or (not request.app.state.settings.allow_any_email and not user['campus_eligible']))):
        return None
    return user


def _limit(conn, request):
    peer = request.client.host if request.client else 'unknown'
    # Only enable when the local proxy overwrites X-Real-IP with the socket peer.
    if peer in ('127.0.0.1', '::1') and os.environ.get('CONTACT_TRUST_LOOPBACK_PROXY') == '1':
        addresses = request.headers.getlist('x-real-ip')
        if len(addresses) == 1:
            try:
                peer = str(ip_address(addresses[0]))
            except ValueError:
                pass
    secret = request.app.state.settings.session_secret.encode('utf-8')
    scope = hmac.new(secret, ('contact:' + peer).encode('utf-8'), hashlib.sha256).hexdigest()
    window = int(time.time()) // 3600
    try:
        conn.execute('DELETE FROM contact_limits WHERE window<?', (window - 2,))
        for key, maximum in ((scope, 5), ('total', 200)):
            count = conn.execute('''INSERT INTO contact_limits(scope,window,attempts) VALUES(?,?,1)
                ON CONFLICT(scope,window) DO UPDATE SET attempts=attempts+1 RETURNING attempts''', (key, window)).fetchone()[0]
            if count > maximum:
                conn.commit()
                raise ApiError(429, 'rate_limited', '提交过于频繁，请稍后再试。')
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise


def _mail_config(settings):
    origin = urlsplit(settings.public_origin)
    host = os.environ.get('PILOT_SMTP_HOST', '').strip()
    sender = os.environ.get('PILOT_SMTP_FROM', '').strip()
    authorization = os.environ.get('PILOT_SMTP_AUTHORIZATION', '')
    port = os.environ.get('PILOT_SMTP_PORT', '465')
    if (origin.scheme != 'https' or not origin.hostname or len(settings.session_secret) < 32
            or not host or not EMAIL.fullmatch(sender.lower()) or not authorization
            or not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535):
        raise ApiError(503, 'mail_unavailable', '邮件服务尚未配置。')
    return CampusMail(host, int(port), sender, authorization, frozenset(), settings.session_secret)


def send_guest_reply(settings, email: str, reply: str, case_id: str):
    """Send only after a staff action; transport is configured independently of domain policy."""
    config = _mail_config(settings)
    message = EmailMessage()
    message['From'], message['To'], message['Subject'] = config.sender, email, '数学研究平台 · 站务回复'
    message.set_content('你好，你提交的问题已有站务回复：\n\n' + reply + '\n\n反馈编号：' + case_id + '\n')
    config._deliver(message, '邮件发送状态不确定。')


STATES = {
    'open': '待处理', 'handling': '处理中', 'replied': '已回复', 'closed': '已办结',
    'sending': '邮件提交中', 'delivery_unknown': '待核实投递', 'mail_submitted': '邮件已提交',
}
PENDING = ('open', 'handling', 'sending', 'delivery_unknown')
PAGE_SIZE = 20


def _case_list(conn, request, owner=None):
    from urllib.parse import urlencode
    from site_app.campus_inbox import local_time

    staff = owner is None
    params = request.query_params
    state = params.get('state', '')
    category = params.get('category', '')
    number = params.get('number', '').strip().lower()
    page = params.get('page', '1')
    if ((category and category not in CATEGORIES) or state not in ('', 'pending', 'done', *STATES)
            or not re.fullmatch('[1-9][0-9]{0,5}', page)
            or (number and not re.fullmatch(r'(?:ct-)?[a-f0-9]{1,24}', number))):
        raise ApiError(422, 'invalid_field', '请检查筛选条件和反馈编号。')
    page = int(page)
    where = ['1'] if staff else ['user_id=?']
    args = [] if staff else [owner]
    counts = dict(conn.execute('SELECT state,count(*) FROM contact_cases WHERE ' + where[0] + ' GROUP BY state', args))
    labels = {'': '全部', 'open': '待处理', 'handling': '处理中', 'done': '已办结'}
    if staff:
        labels.update(pending='待跟进')
    totals = {'': sum(counts.values()), 'pending': sum(counts.get(k,0) for k in PENDING)}
    totals.update(open=counts.get('open',0), handling=counts.get('handling',0))
    totals['done'] = totals[''] - totals['pending']
    if state in ('pending', 'done'):
        where.append('state ' + ('NOT ' if state == 'done' else '') + 'IN (?,?,?,?)')
        args.extend(PENDING)
    elif state:
        where.append('state=?')
        args.append(state)
    if category:
        where.append('category=?')
        args.append(category)
    if number:
        where.append('id LIKE ?')
        args.append('ct-' + number.removeprefix('ct-') + '%')
    sql = ' FROM contact_cases WHERE ' + ' AND '.join(where)
    total = conn.execute('SELECT count(*)' + sql, args).fetchone()[0]
    order = "CASE state WHEN 'open' THEN 0 WHEN 'handling' THEN 1 WHEN 'delivery_unknown' THEN 2 WHEN 'sending' THEN 2 ELSE 3 END," if staff else ''
    items = [dict(row) for row in conn.execute(
        "SELECT id,category,state,created_at,substr(body,1,120) AS body,user_id,email IS NOT NULL AS has_email,"
        "CASE WHEN state IN ('sending','delivery_unknown') THEN substr(reply,1,120) END AS unsent"
        + sql + ' ORDER BY ' + order + 'created_at DESC,id DESC LIMIT ? OFFSET ?',
        [*args, PAGE_SIZE, (page-1)*PAGE_SIZE])]
    path = request.url.path
    def url(p=1, selected=state):
        values = dict(state=selected,category=category,number=number,page=p if p>1 else '')
        return path+'?'+urlencode({k:v for k,v in values.items() if v})
    return dict(items=items, categories=CATEGORIES, states=STATES, total=total, page=page,
                pages=max(1,(total+PAGE_SIZE-1)//PAGE_SIZE), category=category, number=number,
                local_time=local_time, state=state, path=path, staff=staff,
                tabs=[(v,totals[k],url(selected=k),k==state) for k,v in labels.items()],
                previous=url(page-1) if page>1 else '', more=url(page+1) if page*PAGE_SIZE<total else '')


def _case_detail(conn, case_id, owner=None):
    from site_app.campus_inbox import local_time

    params = [case_id]
    sql = """SELECT c.*,h.started_at,h.started_by
             FROM contact_cases c LEFT JOIN contact_handling h ON h.case_id=c.id WHERE c.id=?"""
    if owner is not None:
        sql += ' AND c.user_id=?'
        params.append(owner)
    row = conn.execute(sql, params).fetchone()
    if not row:
        raise ApiError(404, 'not_found', '没有这条反馈。')
    return dict(item=dict(row), categories=CATEGORIES, states=STATES, local_time=local_time)


def _staff_write(conn, request, payload):
    conn.execute('BEGIN IMMEDIATE')
    user = _require_user(conn, request)
    _require_role(user, 'staff')
    _check_staff_csrf(user, payload)
    return user


def _staff_redirect(case_id):
    return RedirectResponse('/staff/contact/' + case_id, status_code=303,
                            headers={'Cache-Control': 'private, no-store'})


def _submit(request, payload):
    with _db(request) as conn:
        conn.execute('BEGIN IMMEDIATE')
        user = _contact_member(conn, request)
        expected = user['csrf'] if user else request.cookies.get('contact_csrf', '')
        token = payload.get('contactCsrf', '')
        if not expected or not secrets.compare_digest(token.encode(), expected.encode()):
            raise ApiError(403, 'forbidden', '页面已失效，请重新打开。')
        category, body = payload.get('category', ''), payload.get('body', '').strip()
        email = payload.get('email', '').strip().lower() if not user else ''
        if (category not in CATEGORIES or not 1 <= len(body) <= 4000 or CONTROL.search(body)
                or len(email) > 254 or (email and not EMAIL.fullmatch(email))):
            raise ApiError(422, 'invalid_field', '请检查反馈类型、内容和联系邮箱。')
        owner = user['forum_user_id'] if user else None
        # Old forms without an intent still work. Reposting the same form returns its receipt.
        intent = payload.get('intent', secrets.token_hex(16))
        if not re.fullmatch('[a-f0-9]{32}', intent):
            raise ApiError(422, 'invalid_field', '请重新打开反馈页面。')
        key = request.app.state.settings.session_secret.encode()
        ident = 'ct-' + hmac.new(key, ('case:'+expected+':'+intent).encode(), hashlib.sha256).hexdigest()[:24]
        previous = conn.execute('SELECT user_id,email,category,body FROM contact_cases WHERE id=?', (ident,)).fetchone()
        values = (owner,email or None,category,body)
        if previous:
            if tuple(previous) != values:
                raise ApiError(409, 'conflict', '此表单已提交。请重新打开页面提交新的反馈。')
        else:
            _limit(conn, request)
            conn.execute('INSERT INTO contact_cases(id,user_id,email,category,body,state,created_at) VALUES(?,?,?,?,?,?,?)',
                         (ident,*values,'open',_now()))
    response = RedirectResponse('/account/contact/'+ident if owner else '/contact/thanks', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})
    if not owner:
        response.set_cookie('contact_receipt', ident, max_age=600, httponly=True,
                            secure=request.url.scheme=='https', samesite='lax', path='/contact/thanks')
    return response


def install(app: FastAPI):
    @app.get('/contact')
    def contact_page(request: Request):
        with _db(request) as conn:
            user = _contact_member(conn, request)
            token = user['csrf'] if user else request.cookies.get('contact_csrf','')
            if not user and not re.fullmatch('[A-Za-z0-9_-]{43}', token):
                token = secrets.token_urlsafe(32)
        selected = request.query_params.get('category', '')
        uid = request.query_params.get('problem', '') if user else ''
        library = getattr(request.app.state, 'campus_library', None)
        if not library or uid not in library.index:
            uid = ''
        response = _private(_html(request, 'contact.html', {
            'contactCsrf': token, 'contactMember': bool(user), 'categories': CATEGORIES,
            'selected': 'content' if uid else selected, 'problem': uid, 'intent': secrets.token_hex(16)}))
        if not user:
            response.set_cookie('contact_csrf', token, max_age=1800, httponly=True,
                                secure=request.url.scheme == 'https', samesite='lax', path='/contact')
        return response

    @app.post('/contact')
    async def submit_contact(request: Request):
        try:
            return await to_thread.run_sync(_submit, request, await _form(request))
        except ApiError as exc:
            return _private_error(request, exc)

    @app.get('/contact/thanks')
    def contact_thanks(request: Request):
        receipt = request.cookies.get('contact_receipt','')
        return _private(_html(request, 'contact_thanks.html', {'receipt': receipt if CASE_ID.fullmatch(receipt) else ''}))

    @app.get('/account/contact')
    def my_contacts(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            context = _case_list(conn, request, user['forum_user_id'])
        return _private(_html(request, 'contact_mine.html', context))

    @app.get('/account/contact/{case_id}')
    def my_contact(case_id: str, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            context = _case_detail(conn, case_id, user['forum_user_id'])
            if getattr(request.app.state, 'trial_release_selection', None):
                context['correction'] = conn.execute("""SELECT id,state FROM trial_corrections
                    WHERE contact_id=? AND user_id=? AND state<>'withdrawn' """,
                    (case_id, user['forum_user_id'])).fetchone()
        return _private(_html(request, 'contact_detail.html', context))

    @app.get('/staff/contact')
    def staff_contacts(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            context = _case_list(conn, request)
        return _private(_html(request, 'contact_staff.html', context))

    @app.get('/staff/contact/{case_id}')
    def staff_detail(case_id: str, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            context = _case_detail(conn, case_id)
            context['csrf'] = user['csrf']
            context['staff'] = True
            case = context['item']
            context['handles'] = dict(conn.execute(
                'SELECT forum_user_id,handle FROM users WHERE closed=0 AND forum_user_id IN (?,?,?)',
                (case['user_id'],case['started_by'],case['replied_by'])))
            if getattr(request.app.state, 'trial_release_selection', None):
                context['correction'] = conn.execute(
                    "SELECT id FROM trial_corrections WHERE contact_id=? AND state<>'withdrawn'", (case_id,)).fetchone()
        return _private(_html(request, 'contact_staff.html', context))

    @app.post('/staff/contact/{case_id}/start')
    async def staff_start(case_id: str, request: Request):
        try:
            payload = await _form(request)
            with _db(request) as conn:
                user = _staff_write(conn, request, payload)
                changed = conn.execute("UPDATE contact_cases SET state='handling' WHERE id=? AND state='open'",
                                       (case_id,)).rowcount
                if changed != 1:
                    raise ApiError(409, 'conflict', '这条反馈已在处理或已办结，请刷新列表。')
                conn.execute('INSERT INTO contact_handling(case_id,started_by,started_at) VALUES(?,?,?)',
                             (case_id,user['forum_user_id'],_now()))
            return _staff_redirect(case_id)
        except ApiError as exc:
            return _private_error(request, exc)

    @app.post('/staff/contact/{case_id}/reply')
    async def staff_reply(case_id: str, request: Request):
        try:
            payload = await _form(request)
            reply = payload.get('reply', '').strip()
            if not CASE_ID.fullmatch(case_id) or not 1 <= len(reply) <= 4000 or CONTROL.search(reply):
                raise ApiError(422, 'invalid_field', '请填写不超过 4000 字的回复。')
            with _db(request) as conn:
                user = _staff_write(conn, request, payload)
                case = conn.execute('SELECT * FROM contact_cases WHERE id=?', (case_id,)).fetchone()
                if not case:
                    raise ApiError(404, 'not_found', '没有这条反馈。')
                if case['state'] not in ('open','handling'):
                    raise ApiError(409, 'conflict', '这条反馈已有回复或正在处理。')
                if not case['user_id'] and not case['email']:
                    raise ApiError(422, 'no_contact', '访客未留下邮箱，无法发送回复。')
                if case['email']:
                    _mail_config(request.app.state.settings)
                state = 'replied' if case['user_id'] else 'sending'
                conn.execute('UPDATE contact_cases SET state=?,reply=?,replied_by=?,replied_at=? WHERE id=?',
                             (state, reply, user['forum_user_id'], _now(), case_id))
                if case['user_id']:
                    _notify(conn, case['user_id'], '站务已回复你的反馈，请在“我的反馈”中查看。', None, None,
                            event_key='contact-reply:' + case_id)
                email = case['email']
            if email:
                try:
                    await to_thread.run_sync(send_guest_reply, request.app.state.settings, email, reply, case_id)
                except Exception:
                    with _db(request) as conn:
                        conn.execute("UPDATE contact_cases SET state='delivery_unknown' WHERE id=? AND state='sending'", (case_id,))
                    raise ApiError(503, 'mail_unavailable', '邮件投递状态不确定，请核实后处理。') from None
                with _db(request) as conn:
                    conn.execute("UPDATE contact_cases SET state='mail_submitted' WHERE id=? AND state='sending'", (case_id,))
            return _staff_redirect(case_id)
        except ApiError as exc:
            return _private_error(request, exc)

    @app.post('/staff/contact/{case_id}/close')
    async def close_uncontactable(case_id: str, request: Request):
        try:
            payload = await _form(request)
            with _db(request) as conn:
                user = _staff_write(conn, request, payload)
                changed = conn.execute("UPDATE contact_cases SET state='closed',replied_by=?,replied_at=? "
                    "WHERE id=? AND state IN ('open','handling') AND user_id IS NULL AND email IS NULL",
                    (user['forum_user_id'], _now(), case_id)).rowcount
                if changed != 1:
                    raise ApiError(409, 'conflict', '此反馈不能按无联系方式处理。')
            return _staff_redirect(case_id)
        except ApiError as exc:
            return _private_error(request, exc)
