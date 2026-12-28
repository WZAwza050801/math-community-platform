"""Publisher-only queue, final manuscript review and explicit single-item release."""
from collections import Counter
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app.contact import _form
from site_app.errors import ApiError
from site_app.expert_actions import actor, change, publication_check, require, task_for, write_action
from site_app.expert_batch import SIZE
from site_app.peer_review import differences
from site_app.trial_corrections import PUBLISH
from site_app.trial_editions import current
from site_app.writes import INTENT, _check_staff_csrf, _db, _html


ROOT = '/staff/publication'
SCOPES = {'':'全部待发布', 'new':'首次入库', 'update':'更新主库', 'conflict':'需另人批准'}


def _filters(request):
    query = request.query_params
    scope = query.get('scope','')
    page = query.get('page','')
    return dict(scope=scope if scope in SCOPES else '', q=query.get('q','').strip()[:120],
                page=max(1,int(page)) if page.isdecimal() and len(page)<7 else 1)


def _url(params, task=None, suffix='', **changes):
    path = ROOT
    if task:
        path += '/'+task['uid']+suffix
        changes.update(draft=task['draft'],revision=task['revision'])
    query = urlencode({k:v for k,v in {**params,**changes}.items() if v and not (k=='page' and v==1)})
    return path+('?'+query if query else '')


def _queue(db, request, who):
    params = _filters(request)
    index = request.app.state.expert_index
    tasks = db.execute("""SELECT t.uid,t.draft,t.revision,t.updated,u.handle,d.title,d.base,r.version,
        (t.owner=? OR EXISTS(SELECT 1 FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft AND v.actor=?)) AS conflict,
        (SELECT count(*) FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft) AS votes
        FROM expert_tasks t JOIN expert_drafts d ON t.uid=d.uid AND d.number=t.draft
        LEFT JOIN users u ON u.forum_user_id=t.owner LEFT JOIN trial_releases r ON r.uid=t.uid
        WHERE t.snapshot=? AND t.state='ready' ORDER BY t.updated,t.uid""",
        (who,who,request.app.state.expert_snapshot))
    counts = Counter()
    rows = []
    term = params['q'].casefold().removeprefix('@')
    for task in tasks:
        item = index[task['uid']]
        if term and term not in ' '.join([task['uid'],task['title'],item['title'],task['handle'] or '',*item['msc']]).casefold():
            continue
        groups = ['', 'update' if task['version'] else 'new']
        if task['conflict']:
            groups.append('conflict')
        counts.update(groups)
        if params['scope'] in groups:
            rows.append((task,item))
    pages = max(1,(len(rows)+SIZE-1)//SIZE)
    page = params['page'] = min(pages,params['page'])
    receipt = None
    token = request.query_params.get('completed','')
    if INTENT.fullmatch(token):
        receipt = db.execute("""SELECT e.uid,e.number,e.action,e.created,a.version FROM expert_events e
            JOIN expert_tasks t ON t.uid=e.uid LEFT JOIN expert_admissions a ON a.uid=e.uid AND a.number=e.number
            WHERE t.snapshot=? AND e.actor=? AND e.intent=? AND e.action IN ('publish','return')""",
            (request.app.state.expert_snapshot,who,token)).fetchone()
    return dict(filters=params, scopes=SCOPES, counts=counts, receipt=receipt, total=len(rows),
                rows=rows[(page-1)*SIZE:page*SIZE], page=page, pages=pages, href=lambda **kw:_url(params,**kw))


def _review(db, request, task, who, intent):
    uid, n = task['uid'], task['draft']
    item = request.app.state.expert_index[uid]
    draft = db.execute('SELECT * FROM expert_drafts WHERE uid=? AND number=?',(uid,n)).fetchone()
    require(draft and draft['author']==task['owner'] and draft['checked'],'未找到有效送审稿。',404)
    owner = db.execute('SELECT handle FROM users WHERE forum_user_id=?',(task['owner'],)).fetchone()
    votes = db.execute("""SELECT v.reason,v.created,u.handle FROM expert_votes v
        LEFT JOIN users u ON u.forum_user_id=v.actor
        WHERE v.uid=? AND v.number=? ORDER BY v.created,v.actor""",(uid,n)).fetchall()
    note = db.execute("SELECT reason FROM expert_events WHERE uid=? AND number=? AND action='submit'",(uid,n)).fetchone()
    edition = current(db,uid)
    before = (dict(edition,label=f"主库第 {edition['version']} 版") if edition else dict(item,label='AI 试读原稿'))
    blocker,seal = '',None
    try:
        _,_,_,seal = publication_check(db,request,task,who,intent)
    except ApiError as exc:
        if exc.status!=409:
            raise
        blocker = exc.message
    manuscript = dict(draft,label=f'修订 {n}')
    return dict(item=item, draft=manuscript, edition=edition, votes=votes, before=before,
                differences=differences(before,manuscript), owner=owner[0] if owner else None,
                reason=note[0] if note else '', blocker=blocker, seal=seal, may_return=task['owner']!=who)


def _decide(request, uid, form, approve):
    with _db(request) as db:
        if not approve:
            db.execute('BEGIN IMMEDIATE')
        user = actor(db,request,PUBLISH)
        _check_staff_csrf(user,form)
        require(form.get('action')==('publish' if approve else 'return'),'请重新选择处理方式。',422)
        require(form.get('reason','').strip(),'请填写批准依据。' if approve else '请填写退回原因与修改建议。',422)
        require(INTENT.fullmatch(form.get('intent','')),'请重新打开审核页。',422)
        for key in ('draft','revision'):
            require(form.get(key) and request.query_params.get(key,form[key])==form[key],
                    '稿件版本已变化，请重新打开审核页。')
        if not approve:
            write_action(db,request,uid,form)
            return
    # Formula checks run without holding the database writer lock.
    change(request,uid,form)


def install(app, context):
    def page(user):
        return dict(context(user,ROOT),publication=True,staff_role=PUBLISH)

    @app.get(ROOT,include_in_schema=False)
    def listing(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            user = actor(db,request,PUBLISH)
            data = page(user)
            data.update(_queue(db,request,data['me']))
        return _html(request,'publication_queue.html',data)

    def review(request, uid, confirm, error=None, form=None):
        params = _filters(request)
        with _db(request) as db:
            db.execute('BEGIN')
            user = actor(db,request,PUBLISH)
            task = task_for(db,request,uid)
            data = page(user)
            stale = (task['state']!='ready' or (error and error.status==409) or
                     any(request.query_params.get(k,str(task[k]))!=str(task[k]) for k in ('draft','revision')))
            data.update(task=task, confirm=confirm, back=_url(params), detail_url=_url(params,task),
                        confirm_url=_url(params,task,'/confirm'), return_url=_url(params,task,'/return'),
                        error=error, submitted=form or {}, unavailable=stale)
            if not stale:
                data.update(_review(db,request,task,data['me'],data['intent']))
        status = error.status if error else 409 if stale or (confirm and data['blocker']) else 200
        return _html(request,'publication_detail.html',data,status=status)

    @app.get(ROOT+'/{uid}',include_in_schema=False)
    def detail(request: Request, uid:str):
        return review(request,uid,False)

    @app.get(ROOT+'/{uid}/confirm',include_in_schema=False)
    def confirmation(request: Request, uid:str):
        return review(request,uid,True)

    async def decide(request, uid, approve):
        form = await _form(request)
        try:
            await run_in_threadpool(_decide,request,uid,form,approve)
        except ApiError as exc:
            if exc.status not in (409,422,503):
                raise
            return await run_in_threadpool(review,request,uid,approve,exc,form)
        return RedirectResponse(_url(_filters(request),completed=form['intent']),status_code=303,
                                headers={'Cache-Control':'private, no-store'})

    @app.post(ROOT+'/{uid}/confirm',include_in_schema=False)
    async def publish(request: Request, uid:str):
        return await decide(request,uid,True)

    @app.post(ROOT+'/{uid}/return',include_in_schema=False)
    async def send_back(request: Request, uid:str):
        return await decide(request,uid,False)
