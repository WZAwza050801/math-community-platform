"""Campus-only user directory and delegated role changes."""
import json
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app.campus_inbox import local_time
from site_app.campus_roles import LABELS, MANAGED, MANAGER, parse, save
from site_app.contact import CONTROL, _form
from site_app.errors import ApiError
from site_app.pilot_mail import limit_attempt
from site_app.trial_corrections import NOT_FOUND, _actor
from site_app.writes import _check_staff_csrf, _db, _html, _password_ok


ROOT = '/staff/users'
SIZE = 25
FIELDS = 'forum_user_id,handle,nickname,email_verified,roles'
STATES = {'':'所有账号', 'verified':'已验证', 'unverified':'未验证'}
DESCRIPTIONS = {
    'staff':'处理用户反馈、举报与站务事项，查看访问统计。',
    'archive_editor':'处理私密题目纠错，修订题目，参与专家复核。',
    'archive_publisher':'核对已审稿件并发布，负责专家审校任务分配。',
}


def _profile(row):
    if row is None:
        raise ApiError(404, 'not_found', NOT_FOUND)
    try:
        roles = parse(row['roles'])
    except (ValueError, TypeError):
        raise ApiError(409, 'invalid_roles', '账号角色记录异常，请联系服务器管理员核对。') from None
    return dict(row, roles=roles, url=ROOT+'/'+quote(row['forum_user_id'], safe=''))


def _target(db, uid):
    return _profile(db.execute(f'SELECT {FIELDS} FROM users WHERE forum_user_id=? AND closed=0', (uid,)).fetchone())


def _revision(db, uid):
    return db.execute('SELECT coalesce(max(id),0) FROM campus_role_changes WHERE target=?', (uid,)).fetchone()[0]


def _list(db, q, role, state, page):
    q = q.strip().removeprefix('@')
    if len(q)>80 or CONTROL.search(q) or role not in ('', *MANAGED, MANAGER) or state not in STATES:
        raise ApiError(422, 'invalid_filter', '请检查用户名和筛选条件。')
    where, args = ['closed=0'], []
    if q:
        where.append('(instr(lower(handle),lower(?)) OR instr(lower(nickname),lower(?)))')
        args.extend((q,q))
    if role:
        where.append("EXISTS(SELECT 1 FROM json_each(CASE WHEN json_valid(roles) THEN roles ELSE '[]' END) WHERE value=?)")
        args.append(role)
    if state:
        where.append('email_verified=?')
        args.append(int(state=='verified'))
    condition = ' AND '.join(where)
    total = db.execute('SELECT count(*) FROM users WHERE '+condition, args).fetchone()[0]
    pages = max(1,(total+SIZE-1)//SIZE)
    page = min(pages,max(1,page))
    rows = db.execute(f"""SELECT {FIELDS} FROM users WHERE {condition}
        ORDER BY handle COLLATE NOCASE,forum_user_id LIMIT ? OFFSET ?""", [*args,SIZE,(page-1)*SIZE])
    def link(n):
        return ROOT+'?'+urlencode(dict(q=q,role=role,state=state,page=n))

    return dict(rows=[_profile(r) for r in rows],total=total,q=q,role=role,state=state,states=STATES,
                page=page,pages=pages,previous=link(page-1) if page>1 else None,
                more=link(page+1) if page<pages else None)


def _history(db, uid, page):
    rows = db.execute("""SELECT c.id,c.actor,c.granted,c.revoked,c.reason,c.created_at,u.handle
        FROM campus_role_changes c LEFT JOIN users u ON c.actor=u.forum_user_id AND u.closed=0
        WHERE target=? ORDER BY c.id DESC LIMIT ? OFFSET ?""", (uid,SIZE+1,(page-1)*SIZE)).fetchall()
    return [dict(row, granted=json.loads(row['granted']),revoked=json.loads(row['revoked']))
            for row in rows[:SIZE]], len(rows)>SIZE


def _authorize(db, request, form):
    user = _actor(db, request, MANAGER)
    _check_staff_csrf(user, form)
    return user


def _update(request, uid, form):
    with _db(request) as db:
        actor = _authorize(db, request, form)
        if (form.keys()-{'csrf','handle','revision','reason','password','confirm',*MANAGED}
                or any(form[key]!='1' for key in MANAGED if key in form)
                or form.get('confirm')!='yes'):
            raise ApiError(422, 'invalid_roles', '请核对用户及角色后确认。')
        reason = form.get('reason','').strip()
        if not reason or len(reason)>300 or CONTROL.search(reason):
            raise ApiError(422, 'invalid_reason', '请填写不超过 300 字的权限变更原因。')
        limit_attempt(db, request.app.state.settings, actor['email'], 'role-change')
        password = form.get('password','')
        if not 1 <= len(password) <= 256 or not _password_ok(password, actor['password_hash']):
            raise ApiError(403, 'reauth', '管理员密码不正确，请返回用户详情后重试。')

        # Re-check the live session, grant and target after password verification, under the writer lock.
        db.execute('BEGIN IMMEDIATE')
        current = _authorize(db, request, form)
        if current['forum_user_id']!=actor['forum_user_id'] or current['password_hash']!=actor['password_hash']:
            raise ApiError(409, 'changed', '登录状态已变更，请重新打开管理页。')
        target = _target(db,uid)
        before = target['roles']
        if uid==current['forum_user_id'] or MANAGER in before or not target['email_verified']:
            raise ApiError(403, 'protected', '仅可调整其他已验证、非权限管理员账号。')
        if form.get('handle')!=target['handle'] or form.get('revision')!=str(_revision(db,uid)):
            raise ApiError(409, 'changed', '账号或角色已变更，请刷新后重新核对。')
        after = before.difference(MANAGED) | (form.keys() & MANAGED.keys())
        if before==after:
            raise ApiError(422, 'unchanged', '角色没有变化，无需保存。')
        change = save(db,uid,before,after,actor=actor['forum_user_id'],reason=reason)
        return target['url']+'?saved='+str(change)


def install(app):
    @app.get(ROOT)
    def users(request: Request, q: str='', role: str='', state: str='', page: int=1):
        with _db(request) as db:
            db.execute('BEGIN')
            actor = _actor(db, request, MANAGER)
            context = _list(db,q,role,state,page)
        return _html(request, 'campus_users.html', dict(context, labels=LABELS, managed=MANAGED,
                     manager=MANAGER, me=actor['forum_user_id']))

    @app.get(ROOT+'/{uid}')
    def detail(request: Request, uid: str, page: int=1, saved: str=''):
        with _db(request) as db:
            db.execute('BEGIN')
            actor = _actor(db, request, MANAGER)
            target = _target(db,uid)
            page = min(100000,max(1,page))
            changes,more = _history(db,uid,page)
            revision = _revision(db,uid)
            success = bool(changes and changes[0]['actor']==actor['forum_user_id'] and
                           str(changes[0]['id'])==saved==str(revision))
        return _html(request,'campus_users.html',dict(target=target,manager=MANAGER,managed=MANAGED,
            labels=LABELS,descriptions=DESCRIPTIONS,me=actor['forum_user_id'],csrf=actor['csrf'],
            revision=revision,changes=changes,page=page,more=more,success=success,local_time=local_time))

    @app.post(ROOT+'/{uid}/roles')
    async def update(request: Request, uid: str):
        form = await _form(request, max_bytes=8192, max_fields=12)
        url = await run_in_threadpool(_update, request, uid, form)
        return RedirectResponse(url,status_code=303,headers={'Cache-Control':'private, no-store'})
