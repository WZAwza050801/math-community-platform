"""Campus news delivery history, one row per SMTP attempt."""
from datetime import date, datetime, timedelta
import time
from urllib.parse import urlencode

from fastapi import Request
from starlette.responses import RedirectResponse

from site_app import audit_store
from site_app.campus_inbox import LOCAL
from site_app.campus_roles import MANAGER
from site_app.errors import ApiError
from site_app.trial_corrections import _actor
from site_app.writes import _body, _check_staff_csrf, _db, _html, _run

ROOT = '/staff/news-mail'
KINDS = {'daily':'每日新闻摘要', 'instant':'即时新闻', 'test':'本人测试'}
STATES = {'sent':'已提交', 'failed':'发送失败', 'pending':'临时失败', 'sending':'发送中',
          'uncertain':'结果未知', 'cancelled':'已取消'}
REASONS = {
    'SMTPAuthenticationError':'发件服务认证失败，请检查服务配置',
    'SMTPRecipientsRefused':'邮件服务拒收，请核对收件状态',
    'SMTPSenderRefused':'发件地址被拒绝',
    'SMTPDataError':'邮件服务器拒绝接收内容',
    'SMTPConnectError':'无法连接邮件服务',
    'SMTPServerDisconnected':'邮件连接中断',
    'TimeoutError':'连接或发送超时',
    'ConnectionRefusedError':'邮件服务拒绝连接',
    'gaierror':'无法解析邮件服务地址',
    'SSLCertVerificationError':'邮件服务证书校验失败',
    'interrupted':'投递进程中断，未收到结果',
    'invalid_recipient':'收件地址未通过验证',
}
SIZE = 25


def describe(row):
    kind, _, code = row['reason'].partition('/')
    reason = REASONS.get(kind, '邮件服务或网络异常' if kind else '')
    if code.isdecimal() and len(code) == 3:
        reason += f' · SMTP {code}'
    if not reason and row['status'] == 'cancelled':
        reason = '收件条件或新闻内容发生变化'
    return dict(row, reason=reason)


def stamp(ts):
    return datetime.fromtimestamp(ts, LOCAL).strftime('%Y-%m-%d %H:%M:%S')


def listing(db, day, frequency, status, page):
    if (frequency and frequency not in KINDS) or (status and status not in STATES):
        raise ApiError(422, 'invalid_filter', '请检查筛选条件。')
    where, args = ['1=1'], []
    if day:
        try:
            start = datetime.combine(date.fromisoformat(day), datetime.min.time(), LOCAL)
            where.append('l.started>=? AND l.started<?')
            args.extend([int(start.timestamp()), int((start+timedelta(days=1)).timestamp())])
        except (OverflowError, ValueError, OSError):
            raise ApiError(422, 'invalid_filter', '请检查投递日期。') from None
    if frequency:
        where.append('l.frequency=?')
        args.append(frequency)
    base = ' FROM news_mail_log l JOIN users u ON l.user_id=u.forum_user_id WHERE ' + ' AND '.join(where)
    counts = dict(db.execute('SELECT l.status,count(*)'+base+' GROUP BY l.status', args))
    total = counts.get(status, 0) if status else sum(counts.values())
    if status:
        base += ' AND l.status=?'
        args.append(status)
    pages = max(1, (total+SIZE-1)//SIZE)
    page = min(max(page,1),pages)
    rows = db.execute("""SELECT l.*,u.handle,
        EXISTS(SELECT 1 FROM news_outbox o WHERE o.batch=l.batch AND o.status='failed') AS retryable,
        (SELECT min(due) FROM news_outbox o WHERE o.batch=l.batch AND o.status='pending') AS due
        """ + base + ' ORDER BY l.started DESC,l.id DESC LIMIT ? OFFSET ?', [*args,SIZE,(page-1)*SIZE])
    filters = dict(day=day, frequency=frequency, status=status)

    def link(n):
        return ROOT+'?'+urlencode(dict(filters,page=n))

    queue = db.execute("""SELECT count(*),min(due) FROM (
        SELECT min(due) due FROM news_outbox WHERE status='pending' AND (?='' OR frequency=?)
        GROUP BY user_id,frequency,batch,CASE WHEN frequency='instant' THEN news_id END)""",
                       (frequency,frequency)).fetchone()
    return dict(filters, kinds=KINDS, states=STATES, counts=counts, total=total, stamp=stamp,
                queue=queue, rows=[describe(row) for row in rows], page=page, pages=pages,
                previous=link(page-1) if page>1 else None, more=link(page+1) if page<pages else None)


def retry(db, request, number, form):
    admin = _actor(db, request, MANAGER)
    _check_staff_csrf(admin, form)
    if not getattr(request.app.state, 'news_mail_enabled', False):
        raise ApiError(503, 'unavailable', '邮件服务尚未开启。')
    if not 0 < number < 2**63:
        raise ApiError(404, 'not_found', '记录不存在。')
    row = db.execute("""SELECT l.* FROM news_mail_log l JOIN users u ON u.forum_user_id=l.user_id
        JOIN news_delivery d ON d.user_id=l.user_id AND d.frequency=l.frequency
        WHERE l.id=? AND l.status='failed' AND l.retried IS NULL AND l.frequency IN ('daily','instant')
        AND u.closed=0 AND u.email_verified=1""", (number,)).fetchone()
    if not row:
        raise ApiError(409, 'changed', '记录不可重试，请刷新后查看。')
    now = int(time.time())
    changed = db.execute("""UPDATE news_outbox SET status='pending',due=?,updated=?
        WHERE batch=? AND user_id=? AND status='failed' AND frequency=?""",
        (now,now,row['batch'],row['user_id'],row['frequency'])).rowcount
    if not changed:
        raise ApiError(409, 'changed', '已无可重试的订阅内容。')
    db.execute('UPDATE news_mail_log SET retried=? WHERE id=?', (now,number))
    audit_store.record(db, admin['forum_user_id'], 'news_mail', 'retry', str(number), role=MANAGER)


def install(app):
    @app.get(ROOT)
    def history(request: Request, day: str='', frequency: str='', status: str='', page: int=1):
        with _db(request) as db:
            db.execute('BEGIN')
            actor = _actor(db, request, MANAGER)
            context = listing(db, day, frequency, status, page)
            context.update(csrf=actor['csrf'], enabled=getattr(request.app.state,'news_mail_enabled',False))
        response = _html(request, 'news_delivery_admin.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post(ROOT+'/{number}/retry')
    async def requeue(request: Request, number: int):
        form = await _body(request)
        with _db(request) as db:
            _run(db, lambda: retry(db, request, number, form))
        return RedirectResponse(ROOT+'?queued=1', status_code=303, headers={'Cache-Control':'no-store'})
