"""Private academic settings, application review and narrowly scoped role management."""
from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app import academic_identity as identity, academic_links as links
from site_app.academic_identity import ADMIN, APPROVE, HOME, REVIEW, STAFF, member, require
from site_app.contact import _form
from site_app.errors import ApiError
from site_app.trial_editions import roles_of
from site_app.writes import _check_staff_csrf, _db, _html, _private_error

PRIVATE={'Cache-Control':'private, no-store','Referrer-Policy':'same-origin'}
NOTICES={'save':'资料和展示设置已保存。','send':'验证码已发出，请在十分钟内输入。',
         'verify':'校园邮箱验证成功。可在展示设置开启域名展示。','unlink_mail':'已解除校园邮箱。',
         'cancel':'已取消 ORCID 授权。','linked':'ORCID 已验证，默认仅自己可见。',
         'unlink_orcid':'已移除本站的 ORCID 绑定。可在 ORCID 的受信任组织中撤销授权。',
         'apply':'申请已提交。','withdraw':'已撤回并清除申请材料。'}
ACCESS={'add_role':(ADMIN,), 'remove_role':(ADMIN,), 'recommend':(REVIEW,),
        'approve':(APPROVE,), 'revoke':(APPROVE,), 'return':(APPROVE,REVIEW)}


def context(user,request):
    roles=roles_of(user)
    key=request.query_params.get('done','')
    return dict(csrf=user['csrf'],owner=user['forum_user_id'],handle=user['handle'],home=HOME,desk=STAFF,
                reviewer=REVIEW in roles,approver=APPROVE in roles,admin=ADMIN in roles,
                role_names=identity.ROLES,actions=identity.ACTIONS,states=identity.STATES,
                notice=NOTICES.get(key,'操作已记录。' if key in ACCESS else ''))


def redirect(path):
    return RedirectResponse(path,status_code=303,headers=PRIVATE)


def settings(request,error=None,form=None):
    with _db(request) as db:
        db.execute('BEGIN')
        user=member(db,request)
        ctx=context(user,request)
        uid=ctx['owner']
        p=identity.profile(db,uid)
        if p['mail']:
            p['until']=datetime.fromtimestamp(p['valid_until'],timezone.utc).date().isoformat()
        history=db.execute('SELECT * FROM identity_cases WHERE owner=? ORDER BY id DESC LIMIT 20',(uid,)).fetchall()
        active=history and history[0]['state'] in ('pending','recommended','approved')
        if error and form.get('action')=='save' and error.status==422:
            p.update({k:form.get(k,'') for k in (*identity.FIELDS,'link')})
            p['visible']=[k for k in identity.LABELS if form.get('show_'+k)=='yes']
        ctx.update(p=p,fields=identity.FIELDS,levels=identity.LEVELS,labels=identity.LABELS,
                   history=history,active=active,domains=links.domains(),enabled=links.configured(),
                   error=error,form=form if form and form.get('action')=='apply' else {})
    response=_html(request,'academic_settings.html',ctx,status=error.status if error else 200)
    response.headers.update(PRIVATE)
    return response


def dashboard(request):
    with _db(request) as db:
        db.execute('BEGIN')
        user=member(db,request,(ADMIN,REVIEW,APPROVE))
        ctx=context(user,request)
        params=request.query_params
        if ctx['admin']:
            ctx['grants']=[(r['handle'],role) for r in db.execute(
                "SELECT handle,roles FROM users WHERE closed=0 AND email_verified=1 ORDER BY handle")
                for role in identity.ROLES if role in roles_of(r)]
            ctx['log']=db.execute("""SELECT e.*,u.handle,v.handle AS affected FROM identity_events e
                          JOIN users u ON u.forum_user_id=e.actor LEFT JOIN users v ON v.forum_user_id=e.target
                          ORDER BY e.id DESC LIMIT 100""").fetchall()
        if ctx['reviewer'] or ctx['approver']:
            state=params.get('state','pending' if ctx['reviewer'] else 'recommended')
            require(state in identity.STATES,'请选择申请状态。',422)
            raw=params.get('page','1')
            page=max(1,int(raw)) if raw.isdecimal() and len(raw)<6 else 1
            counts=dict(db.execute('SELECT state,count(*) FROM identity_cases GROUP BY state'))
            rows=db.execute("""SELECT c.id,c.state,c.updated,c.field,u.handle FROM identity_cases c
                JOIN users u ON c.owner=u.forum_user_id WHERE c.state=? ORDER BY c.id DESC LIMIT 25 OFFSET ?""",
                (state,(page-1)*25)).fetchall()
            ctx.update(state=state,rows=rows,counts=counts,page=page)
        if 'case' in params:
            require(ctx['reviewer'] or ctx['approver'],'没有此申请。',404)
            case=identity.get_case(db,params['case'])
            history=db.execute("""SELECT e.*,u.handle FROM identity_events e JOIN users u
                                  ON u.forum_user_id=e.actor WHERE case_id=? ORDER BY id""",(case['id'],)).fetchall()
            ctx.update(case=case,history=history)
    response=_html(request,'academic_review.html',ctx)
    response.headers.update(PRIVATE)
    return response


def perform(request,form,staff):
    action=form.get('action')
    if not staff and action in ('send','verify'):
        (links.send if action=='send' else links.verify)(request,form)
    else:
        with _db(request) as db:
            db.execute('BEGIN IMMEDIATE')
            require(not staff or action in ACCESS,'操作无效。',422)
            user=member(db,request,ACCESS[action] if staff else None)
            _check_staff_csrf(user,form)
            who=user['forum_user_id']
            if staff:
                if action in ('add_role','remove_role'):
                    identity.manage(db,user,form)
                else:
                    identity.decide(db,user,form)
            elif action in ('save','unlink_mail','unlink_orcid'):
                identity.edit(db,who,form)
            elif action=='orcid_start':
                return redirect(links.begin(db,request,user))
            elif action=='apply':
                identity.submit(db,who,form)
            elif action=='withdraw':
                identity.decide(db,user,form)
            else:
                raise ApiError(422,'bad_action','请重新打开页面。')
    return redirect((STAFF if staff else HOME)+'?done='+action)


def install(app):
    @app.get(HOME,include_in_schema=False)
    def account(request:Request):
        return settings(request)

    @app.get(HOME+'/orcid',include_in_schema=False)
    def callback(request:Request):
        try:
            return redirect(HOME+'?done='+links.finish(request))
        except ApiError as exc:
            response=_private_error(request,exc)
            response.headers.update(PRIVATE)
            return response

    @app.get(STAFF,include_in_schema=False)
    def review(request:Request):
        return dashboard(request)

    @app.get('/api/v1/me/qualification-access',include_in_schema=False)
    def access(request:Request):
        with _db(request) as db:
            roles=[r for r in (REVIEW,APPROVE,ADMIN) if r in request.query_params]
            require(roles,'无权限。',404)
            user=member(db,request,roles)
            require(set(roles)<=set(roles_of(user)),'无权限。',404)
            return JSONResponse({'handle':user['handle']},headers=PRIVATE)

    @app.post(HOME,include_in_schema=False)
    @app.post(STAFF,include_in_schema=False)
    async def update(request:Request):
        form=await _form(request,max_bytes=32768,max_fields=22)
        staff=request.url.path==STAFF
        try:
            return await run_in_threadpool(perform,request,form,staff)
        except ApiError as exc:
            if not staff and exc.status in (409,422,429,503):
                return await run_in_threadpool(settings,request,exc,form)
            raise
