"""Staff-only quality dashboard, expert work queue and revision comparison."""
from collections import Counter
from datetime import datetime
import difflib
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app import bank_progress, expert_batch, expert_workload, peer_review, publication, release_history
from site_app.campus_audit_reading import GRADES, KINDS
from site_app.campus_roles import MANAGER
from site_app.contact import _form
from site_app.errors import ApiError
from site_app.expert_actions import ACTIONS, CHECKS, STATES, actor, change, require, task_for
from site_app.expert_store import admitted
from site_app.read_api import NEWS_TIMEZONE
from site_app.trial_corrections import PUBLISH, REVIEW, _actor
from site_app.trial_editions import current, roles_of
from site_app.writes import _db, _html, _new_intent

ROOT = '/staff/expert-review'
BANK = '/staff/question-bank'
SIZE = expert_batch.SIZE
RELEASES = {'snapshot':'仅试读稿', 'pending':'主库试读', 'reviewed':'主库已发布'}


TASKS = '/staff/review-tasks'
TASK_STATES = {'':'全部', 'returned':'已退回', 'editing':'待修订', 'review':'复核中',
               'ready':'待批准', 'released':'已入库'}


def _local_time(value):
    return datetime.fromisoformat(value).astimezone(NEWS_TIMEZONE).strftime('%Y-%m-%d %H:%M') if value else ''


def _task_filters(request):
    params = request.query_params
    state = params.get('state', '')
    raw = params.get('page', '1')
    return dict(state=state if state in TASK_STATES else '', q=params.get('q','').strip()[:120],
                late='1' if params.get('late')=='1' else '',
                page=max(1, int(raw)) if raw.isdecimal() and len(raw)<7 else 1)


def _task_url(values, uid=None):
    path = ROOT+'/'+uid if uid else TASKS
    query = {k:v for k,v in values.items() if v and not (k=='page' and v==1)}
    if uid:
        query['mine'] = 1
    return path+('?'+urlencode(query) if query else '')


def _personal(db, request, user):
    filters = _task_filters(request)
    dates = expert_workload.pending(db,request.app.state.expert_snapshot,expert_workload.today(),owner=user['forum_user_id'])
    late = sum(d['status']=='late' for d in dates.values())
    q = filters['q'].casefold()
    counts = Counter()
    rows = []
    tasks = db.execute("""
        SELECT t.uid,t.state,t.draft,t.updated,d.title,d.base,r.version,
          coalesce(r.review,'snapshot') AS release,
          (SELECT count(*) FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft) AS votes,
          (SELECT e.reason FROM expert_events e WHERE e.uid=t.uid
           AND e.action IN ('claim','assign','return') ORDER BY e.id DESC LIMIT 1) AS note
        FROM expert_tasks t LEFT JOIN expert_drafts d ON d.uid=t.uid AND d.number=t.draft
        LEFT JOIN trial_releases r ON r.uid=t.uid
        WHERE t.owner=? AND t.snapshot=?
        ORDER BY CASE t.state WHEN 'returned' THEN 0 WHEN 'editing' THEN 1 WHEN 'review' THEN 2
                 WHEN 'ready' THEN 3 ELSE 4 END, t.updated DESC, t.uid""",
        (user['forum_user_id'], request.app.state.expert_snapshot))
    for task in tasks:
        item = request.app.state.expert_index[task['uid']]
        if q and q not in ' '.join([task['uid'],item['key'],item['title'],task['title'] or '',*item['msc']]).casefold():
            continue
        if filters['late'] and dates.get(task['uid'],{}).get('status')!='late':
            continue
        counts[''] += 1
        counts[task['state']] += 1
        if not filters['state'] or filters['state']==task['state']:
            rows.append((task,item))

    pages = max(1,(len(rows)+SIZE-1)//SIZE)
    page = filters['page'] = min(pages, filters['page'])

    def href(uid=None, **changes):
        return _task_url({**filters, **changes},uid)

    return dict(rows=rows[(page-1)*SIZE:page*SIZE], counts=counts, filters=filters, task_states=TASK_STATES,dates=dates,late_count=late,
                href=href, page=page, pages=pages, total=len(rows), personal=True)


def admissions(request):
    with _db(request) as db:
        return admitted(db)


def _context(user, root=ROOT):
    roles = roles_of(user)
    return dict(root=root, tasks_url=TASKS, can_schedule=expert_workload.access(user), local_time=_local_time, releases=RELEASES, states=STATES, grades=GRADES, kinds=KINDS, checks=CHECKS, actions=ACTIONS,
                staff_role=REVIEW if REVIEW in roles else PUBLISH, editor=REVIEW in roles,
                publisher=PUBLISH in roles, me=user['forum_user_id'], csrf=user['csrf'], intent=_new_intent())


def _overview(db, request, user, root):
    index = request.app.state.expert_index
    library = request.app.state.campus_library
    active = library.active(db)
    params = request.query_params
    q = params.get('q','').strip()[:120]
    filters = {k:params.get(k,'') for k in ('grade','kind','state','mine','issue','active','revised','release','owner')}
    mine = user['forum_user_id']
    counts = Counter()
    releases = Counter()
    issues = Counter()
    queue = []
    metric = params.get('metric','')
    filters['metric'] = metric if metric in bank_progress.METRICS else ''
    log = bank_progress.events(db,request.app.state.expert_snapshot) if metric in bank_progress.HISTORY else {}
    for task in bank_progress.tasks(db,request,mine):
        item = index[task['uid']]
        state = task['state']
        counts[state] += 1
        releases[task['release']] += 1
        if state != 'released':
            issues.update(item['pending'])
            counts[item['grade']] += 1
        if filters['metric'] and not bank_progress.matches(task,metric,log):
            continue
        if filters['release'] and filters['release']!=task['release']:
            continue
        if filters['owner'] and (task['handle'] or '').casefold()!=filters['owner'].strip().removeprefix('@').casefold():
            continue
        if filters['revised']=='1' and task['uid'] not in active:
            continue
        if filters['active']=='1' and state=='released':
            continue
        if filters['state'] and filters['state']!=state:
            continue
        if filters['mine']=='1' and task['owner']!=mine:
            continue
        if filters['mine']=='review' and (state!='review' or task['owner']==mine or task['voted']):
            continue
        if any(filters[k] and filters[k]!=item[k] for k in ('grade','kind')):
            continue
        if filters['issue'] and (filters['issue'] not in item['pending'] or state=='released'):
            continue
        if q and q.casefold() not in ' '.join([item['uid'],item['key'],*item['msc'],item['title'],
                                               task['handle'] or '',task['published_title'] or '',item['markdown']]).casefold():
            continue
        queue.append((dict(task,options=expert_batch.options(task,user,task['voted'])),item))
    queue.sort(key=lambda pair:('ECB'.index(pair[1]['grade']),pair[0]['uid']))
    pages = max(1,(len(queue)+SIZE-1)//SIZE)
    raw = params.get('page','1')
    page = max(1,min(pages,int(raw))) if raw.isdecimal() and len(raw)<7 else 1

    def href(**values):
        query = dict(filters,q=q,page=1)
        query.update(values)
        return root+'?'+urlencode({k:v for k,v in query.items() if v})

    return dict(board_url=bank_progress.link(filters['kind']),metric_label=bank_progress.METRICS.get(metric),
                revisions=library.revisions, active_revisions=active, rows=queue[(page-1)*SIZE:page*SIZE],total=len(queue),size=len(index),q=q,
                filters=filters,counts=counts,issues=issues.most_common(),pending=sum(issues.values()),
                release_counts=releases,editors=expert_batch.editors(db) if PUBLISH in roles_of(user) else [],
                receipt=expert_batch.receipt(db,user,params.get('completed')),
                page=page,pages=pages,href=href)


def _diff(left,right):
    def lines(d):
        return [d['title'],d.get('source',''),*d['markdown'].splitlines()]
    return list(difflib.unified_diff(lines(left),lines(right),fromfile=left['label'],tofile=right['label'],lineterm=''))


def _versions(db,uid,item,edition):
    versions = {0:dict(item,label='AI 试读原稿')}
    if edition:
        versions[-1] = dict(edition,label=f"当前主库 · 第 {edition['version']} 版")
    for row in db.execute('SELECT * FROM expert_drafts WHERE uid=? ORDER BY number',(uid,)):
        versions[row['number']] = dict(row,label=f"修订 {row['number']} · "+('送审' if row['checked'] else '草稿'))
    return versions


def _detail(db,request,user,uid,left,right):
    task = task_for(db,request,uid)
    item = request.app.state.expert_index[uid]
    me = user['forum_user_id']
    edition = current(db,uid)
    versions = _versions(db,uid,item,edition)
    n = task['draft']
    if left is None:
        left = max(0,n-1) if n else (-1 if edition else 0)
    if right is None:
        right = n
    require(left in versions and right in versions,'未找到这个版本。',404)
    latest = versions[n]
    voters = db.execute("""SELECT v.*,u.handle FROM expert_votes v JOIN users u ON u.forum_user_id=v.actor
        WHERE uid=? AND number=? ORDER BY created""",(uid,n)).fetchall()
    history = db.execute("""SELECT e.*,u.handle,a.handle AS assigned FROM expert_events e
        LEFT JOIN users u ON u.forum_user_id=e.actor LEFT JOIN users a ON a.forum_user_id=e.target
        WHERE e.uid=? ORDER BY e.id DESC""",(uid,)).fetchall()
    editors = expert_batch.editors(db) if PUBLISH in roles_of(user) else []
    owner = db.execute('SELECT handle FROM users WHERE forum_user_id=?',(task['owner'],)).fetchone()
    if task['state'] not in ('review','ready','released'):
        voters = []
    people = {v['actor'] for v in voters}
    corrections = db.execute("""SELECT id,state FROM reading_corrections
        WHERE uid=? AND state IN ('accepted','received','reviewing')
        ORDER BY state='accepted' DESC,created_at,id""", (uid,)).fetchall() if REVIEW in roles_of(user) else []
    handoff = next((e for e in history if e['action'] in ('assign','claim','release')),None)
    advice = next((e for e in history if e['action'] in ('assign','claim','return','submit')),None)
    last = history[0] if history else None
    reason = last['reason'] if last and last['action']=='save' and last['actor']==me else ''
    back = _task_url(_task_filters(request)) if request.query_params.get('mine')=='1' else TASKS
    deadline = expert_workload.pending(db,request.app.state.expert_snapshot,expert_workload.today(),uid=uid).get(uid)
    return dict(tasks_url=back, deadline=deadline, handoff=handoff, advice=advice, draft_reason=reason, last=last,
                task=task,record=item,edition=edition,owner=owner[0] if owner else None,corrections=corrections,
                assigned=me==task['owner'],conflicted=me in people or me==task['owner'],voted=me in people,
                editors=editors,voters=voters,history=history,latest=latest,versions=versions,left=left,right=right,
                changes=_diff(versions[left],versions[right]),base=edition['version'] if edition else 0)


def _peer_page(request, uid, draft, left, opinion=False, error=None, form=None):
    params = peer_review.filters(request)
    with _db(request) as db:
        db.execute('BEGIN')
        user = actor(db,request,REVIEW)
        task = task_for(db,request,uid)
        who = user['forum_user_id']
        context = _context(user,peer_review.ROOT)
        context.update(peer=True, back=peer_review.link(params), task=task, opinion=opinion, error=error,
                       submitted=form or {}, filters=params)
        votes = db.execute('SELECT actor FROM expert_votes WHERE uid=? AND number=?',
                           (uid,task['draft'])).fetchall()
        blocked = (task['state']!='review' or who==task['owner'] or any(v[0]==who for v in votes)
                   or (draft is not None and draft!=task['draft']) or (error and error.status==409))
        if blocked:
            context.update(unavailable=True)
        else:
            item = request.app.state.expert_index[uid]
            owner = db.execute('SELECT handle FROM users WHERE forum_user_id=?',(task['owner'],)).fetchone()
            versions = _versions(db,uid,item,current(db,uid))
            context.update(peer_review.comparison(db,task,versions,left), item=item,
                           owner=owner[0] if owner else None, votes=len(votes))
            context.update(compare_url=peer_review.link(params,uid,draft=task['draft'],left=context['left']),
                           opinion_url=peer_review.link(params,uid,opinion=True,draft=task['draft'],left=context['left']))
    return _html(request,'peer_detail.html',context,status=error.status if error else 409 if blocked else 200)


def install(app):
    from site_app.campus_library import Library
    app.state.campus_library = Library(app.state.expert_index)
    from site_app import expert_allocation
    expert_workload.install(app,_context)
    expert_allocation.install(app,_context)
    publication.install(app,_context)
    release_history.install(app,_context)
    @app.get(peer_review.ROOT,include_in_schema=False)
    def pending_reviews(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            user = actor(db,request,REVIEW)
            context = _context(user,peer_review.ROOT)
            context.update(peer_review.queue(db,request,user),peer=True)
        return _html(request,'peer_queue.html',context)

    @app.get(peer_review.ROOT+'/{uid}',include_in_schema=False)
    def compare(request: Request, uid:str, draft:int|None=None, left:int|None=None):
        return _peer_page(request,uid,draft,left)

    @app.get(peer_review.ROOT+'/{uid}/opinion',include_in_schema=False)
    def opinion(request: Request, uid:str, draft:int|None=None, left:int|None=None):
        return _peer_page(request,uid,draft,left,True)

    @app.post(peer_review.ROOT+'/{uid}/opinion',include_in_schema=False)
    async def decide(request: Request, uid:str, draft:int|None=None, left:int|None=None):
        form = await _form(request)
        try:
            await run_in_threadpool(peer_review.decide,request,uid,form,draft)
        except ApiError as exc:
            if exc.status not in (409,422):
                raise
            return await run_in_threadpool(_peer_page,request,uid,draft,left,True,exc,form)
        target = peer_review.link(peer_review.filters(request),completed=form['intent'])
        return RedirectResponse(target,status_code=303,headers={'Cache-Control':'private, no-store'})

    @app.get(TASKS,include_in_schema=False)
    def personal(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            user = actor(db,request,REVIEW)
            context = _context(user,TASKS)
            context.update(_personal(db,request,user))
        return _html(request,'expert_tasks.html',context)

    @app.get(bank_progress.ROOT,include_in_schema=False)
    @app.get(BANK,include_in_schema=False)
    @app.get(ROOT,include_in_schema=False)
    def dashboard(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            root = request.url.path
            user = _actor(db,request) if root!=ROOT else actor(db,request)
            role = next((r for r in (REVIEW,PUBLISH,MANAGER,'staff') if r in roles_of(user)),None)
            require(role, '没有这条可访问的记录。',404)
            context = _context(user,root)
            context.update(staff_role=role,desk=ROOT)
            if root==bank_progress.ROOT:
                context.update(bank_progress.report(db,request,user,BANK))
            else:
                context.update(_overview(db,request,user,root))
        return _html(request,'bank_progress.html' if root==bank_progress.ROOT else 'expert_queue.html',context)

    def batch(request, form, commit):
        result = expert_batch.process(request,form,commit)
        if commit:
            return RedirectResponse(BANK+'?completed='+result,status_code=303,
                                    headers={'Cache-Control':'private, no-store'})
        user,context = result
        context.update(_context(user))
        return _html(request,'expert_batch.html',context)

    @app.post(ROOT+'/batch/preview',include_in_schema=False)
    async def preview(request: Request):
        form = await _form(request,max_bytes=8192,max_fields=SIZE+4)
        return await run_in_threadpool(batch,request,form,False)

    @app.post(ROOT+'/batch/apply',include_in_schema=False)
    async def apply_batch(request: Request):
        form = await _form(request,max_bytes=24576,max_fields=SIZE*2+7)
        return await run_in_threadpool(batch,request,form,True)

    @app.get(ROOT+'/{uid}',include_in_schema=False)
    def detail(request: Request,uid:str,left:int|None=None,right:int|None=None):
        return render_detail(request,uid,left,right)

    def render_detail(request,uid,left=None,right=None,error=None,form=None):
        with _db(request) as db:
            db.execute('BEGIN')
            user = actor(db,request)
            context = _context(user)
            context.update(_detail(db,request,user,uid,left,right))
        context.update(error=error,submitted={},recovery=None)
        if error and form.get('action') in ('save','submit'):
            task = context['task']
            if (context['assigned'] and context['editor'] and task['state'] in ('editing','returned')
                    and str(task['revision'])==form.get('revision') and str(context['base'])==form.get('base')):
                context['submitted'] = form
                context['latest'] = dict(context['latest'],**{
                    k:form.get(k,'') for k in ('title','markdown','source')})
            else:
                context['recovery'] = '\n\n'.join(form.get(k,'') for k in ('title','markdown','source','reason'))
        return _html(request,'expert_detail.html',context,status=error.status if error else 200)

    @app.post(ROOT+'/{uid}',include_in_schema=False)
    async def perform(request: Request,uid:str):
        form = await _form(request,max_bytes=384*1024,max_fields=18)
        try:
            await run_in_threadpool(change,request,uid,form)
        except ApiError as exc:
            if exc.status not in (409,422,503):
                raise
            return await run_in_threadpool(render_detail,request,uid,error=exc,form=form)
        target = ROOT+'/'+uid
        if request.query_params.get('mine')=='1':
            target = _task_url(_task_filters(request),uid)
        return RedirectResponse(target,status_code=303,headers={'Cache-Control':'private, no-store'})
