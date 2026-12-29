"""Reviewer workload, confirmed transfers, per-assignment deadlines and reminders."""
from collections import Counter
from datetime import date, datetime
import hmac
import json
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app import audit_store
from site_app.campus_roles import MANAGER
from site_app.contact import _form
from site_app.errors import ApiError
from site_app.expert_actions import eligible, require, write_action
from site_app.expert_batch import SIZE
from site_app.problem_editorial_store import digest
from site_app.read_api import NEWS_TIMEZONE
from site_app.trial_corrections import PUBLISH, _actor, _text
from site_app.trial_editions import roles_of
from site_app.writes import INTENT, _check_staff_csrf, _db, _html, _notify, _now, _remember, _replay


ROOT = '/staff/reviewer-workload'
BATCH = 'expert-schedule'
ACTIONS = {'deadline':'设置截止日','clear_due':'清除截止日','remind':'发送逾期提醒','transfer':'批量转交'}
STATUS = {'':'待修订','late':'已逾期','today':'今天截止','future':'未到期','unset':'未排期'}


def today():
    return datetime.now(NEWS_TIMEZONE).date().isoformat()


def access(user):
    roles = roles_of(user)
    return next((r for r in (PUBLISH,MANAGER,'staff') if r in roles),None)


def _filters(request):
    q = request.query_params
    raw = q.get('page','')
    return dict(owner=q.get('owner','').strip().removeprefix('@')[:64],q=q.get('q','').strip()[:120],
                status=q.get('status') if q.get('status') in STATUS else '',
                page=max(1,int(raw)) if raw.isdecimal() and len(raw)<7 else 1)


def _url(params, suffix='', **changes):
    query = urlencode({k:v for k,v in {**params,**changes}.items() if v and not (k=='page' and v==1)})
    return ROOT+suffix+('?'+query if query else '')


def pending(db, snapshot, day, *, owner=None, uid=None):
    # A hand-off or return starts a new deadline cycle. Saving a draft does not.
    rows = db.execute("""SELECT t.uid,t.owner,t.state,t.revision,u.handle,u.roles,u.closed,u.email_verified,
          d.title,s.id AS last_id,s.cycle AS scheduled_cycle,s.due,
          (SELECT max(x.day) FROM expert_schedule_events x WHERE x.uid=t.uid AND x.owner=t.owner
             AND x.action='remind') AS reminded,
          (SELECT max(e.id) FROM expert_events e WHERE e.uid=t.uid
             AND e.action IN ('claim','assign','return')) AS cycle
        FROM expert_tasks t JOIN users u ON t.owner=u.forum_user_id
        LEFT JOIN trial_releases r ON r.uid=t.uid
        LEFT JOIN trial_editions d ON d.uid=r.uid AND d.version=r.version
        LEFT JOIN expert_schedule_events s ON s.id=(
            SELECT max(x.id) FROM expert_schedule_events x WHERE x.uid=t.uid AND x.owner=t.owner)
        WHERE t.snapshot=? AND t.state IN ('editing','returned')
          AND (? IS NULL OR t.owner=?) AND (? IS NULL OR t.uid=?)""",(snapshot,owner,owner,uid,uid))
    result = {}
    for row in rows:
        due = row['due'] if row['cycle'] and row['scheduled_cycle']==row['cycle'] else None
        status = 'unset' if not due else 'late' if due<day else 'today' if due==day else 'future'
        result[row['uid']] = dict(uid=row['uid'],owner=row['owner'],handle=row['handle'],state=row['state'],
            title=row['title'],cycle=row['cycle'],revision=row['revision'],due=due,status=status,
            editable=eligible(row) and bool(row['cycle']),reminded=row['reminded'],
            token=digest(json.dumps([row['uid'],row['title'],row['owner'],row['handle'],
                                     row['cycle'],row['revision'],row['last_id'],due])))
    return result


def _people(db, snapshot, tasks):
    people = {}
    for user in db.execute("""SELECT forum_user_id,handle,roles,closed,email_verified FROM users
            WHERE roles LIKE '%archive_editor%' OR forum_user_id IN (
                SELECT owner FROM expert_tasks UNION SELECT actor FROM expert_events WHERE action IN ('agree','submit')
            )"""):
        people[user['forum_user_id']] = dict(handle=user['handle'],active=eligible(user),load=Counter())
    for who,state,n in db.execute("""SELECT owner,state,count(*) FROM expert_tasks
            WHERE snapshot=? AND owner IS NOT NULL GROUP BY owner,state""",(snapshot,)):
        if who in people:
            people[who]['load'][state] = n
            people[who]['load']['total'] += n
    for who,action,n in db.execute("""SELECT e.actor,e.action,count(*) FROM expert_events e
            JOIN expert_tasks t USING(uid) WHERE t.snapshot=? AND e.action IN ('agree','submit')
            GROUP BY e.actor,e.action""",(snapshot,)):
        if who in people:
            people[who]['load'][action] = n
    for task in tasks.values():
        load = people[task['owner']]['load']
        load['pending'] += 1
        load[task['status']] += 1
    return sorted((p for p in people.values() if p['active'] or p['load']),
                  key=lambda p:(-p['load']['late'],-p['load']['pending'],p['handle'].casefold()))


def _overview(db,request,user):
    snapshot = request.app.state.expert_snapshot
    index = request.app.state.expert_index
    day = today()
    tasks = pending(db,snapshot,day)
    people = _people(db,snapshot,tasks)
    params = _filters(request)
    counts = Counter()
    rows = []
    for task in tasks.values():
        if params['owner'] and task['handle'].casefold()!=params['owner'].casefold():
            continue
        uid = task['uid']
        task['title'] = task['title'] or index[uid]['title']
        if params['q'].casefold() not in (uid+' '+task['title']).casefold():
            continue
        counts[''] += 1
        counts[task['status']] += 1
        if not params['status'] or params['status']==task['status']:
            rows.append(task)
    rows.sort(key=lambda row:(row['due'] or 'z',row['uid']))
    pages = max(1,(len(rows)+SIZE-1)//SIZE)
    page = params['page'] = min(pages,params['page'])
    token = request.query_params.get('completed','')
    receipt = None
    if INTENT.fullmatch(token):
        row = db.execute("SELECT response_json FROM intents WHERE actor_id=? AND action=? AND intent_id=?",
                         (user['forum_user_id'],BATCH,token)).fetchone()
        if row:
            receipt = json.loads(row[0])
    receivers = sorted((p for p in people if p['active']),
                       key=lambda p:(p['load']['pending'],p['load']['late'],p['handle'].casefold()))
    return dict(people=people,receivers=receivers,day=day,filters=params,statuses=STATUS,counts=counts,total=len(rows),receipt=receipt,
                page=page,pages=pages,rows=rows[(page-1)*SIZE:page*SIZE],href=lambda **kw:_url(params,**kw))


def _seal(request,who,payload):
    value = json.dumps([BATCH,who,payload],sort_keys=True).encode()
    return hmac.digest(request.app.state.settings.session_secret.encode(),value,'sha256').hex()


def _handoff(db,request,form,payload,tasks,selected,commit):
    target = payload['target']
    editor = db.execute('SELECT * FROM users WHERE handle=?',(target,)).fetchone()
    require(eligible(editor),'请选择仍有审校权限且已验证的接手人。',409 if commit else 422)
    receiver = editor['forum_user_id']
    outgoing = Counter(row['owner'] for row in selected)
    require(receiver not in outgoing,'接手人已负责其中的题目，请取消勾选这些题目。')
    handles = {row['owner']:row['handle'] for row in selected}
    handles[receiver] = editor['handle']
    current = Counter(row['owner'] for row in tasks.values())
    late = Counter(row['owner'] for row in tasks.values() if row['status']=='late')
    changes = [dict(handle=handle,before=current[owner],late=late[owner],
                    after=current[owner]-outgoing[owner]+(len(selected) if owner==receiver else 0))
               for owner,handle in handles.items()]
    forecast = digest(json.dumps([receiver,changes]))
    if not commit:
        payload['forecast'] = forecast
        return changes
    require(forecast==payload['forecast'],'主审工作量或账号已变化，请重新预览。')
    # Reuse single assignment so revision, history, audit and deadline cycles stay in sync.
    for row in selected:
        uid = row['uid']
        single = dict(action='assign',revision=str(row['revision']),target=target,csrf=form['csrf'],
                      reason=f"批量转交 · 原主审 @{row['handle']} · {payload['reason']}",
                      intent='transfer-'+digest(payload['intentId']+'|'+uid))
        write_action(db,request,uid,single)


def _selection(request,form,who,commit):
    action = form.get('action')
    require(action in ACTIONS,'请选择排期、提醒或转交操作。',422)
    intent = form.get('intent','')
    require(INTENT.fullmatch(intent),'请刷新后重新选择任务。',422)
    picks = sorted((k[5:],v) for k,v in form.items() if k.startswith('pick.'))
    require(1<=len(picks)<=SIZE,f'请在本页选择 1 至 {SIZE} 道题。',422)
    fields = {'action','csrf','intent','due'} | {'pick.'+uid for uid,_ in picks}
    due = form.get('due','') if action=='deadline' else ''
    if action=='deadline':
        try:
            valid = date.fromisoformat(due).isoformat()==due
        except ValueError:
            valid = False
        require(valid,'请选择有效的截止日期。',422)
    payload = dict(intentId=intent,action=action,picks=picks,due=due,day=today(),
                   snapshot=request.app.state.expert_snapshot)
    if not commit and not form.get('target') and not form.get('reason'):
        fields.update(('target','reason'))
    if action=='transfer':
        fields.update(('target','reason','forecast'))
        require(form.get('target'),'请选择接手人。',422)
        require(form.get('reason','').strip(),'请填写转交说明。',422)
        payload.update(target=_text(form,'target',64),reason=_text(form,'reason',300),forecast=form.get('forecast',''))
    if commit:
        fields.update(('seal','confirm'))
        require(form.get('confirm')=='yes','请先核对并勾选确认。',422)
        require(hmac.compare_digest(form.get('seal','').encode(),_seal(request,who,payload).encode()),
                '日期或操作已变化，请重新预览。')
    require(not form.keys()-fields,'表单字段无效。',422)
    return payload


def _process(request,form,commit):
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
        user = _actor(db,request,PUBLISH)
        _check_staff_csrf(user,form)
        who = user['forum_user_id']
        payload = _selection(request,form,who,commit)
        token,action,day = payload['intentId'],payload['action'],payload['day']
        if commit and _replay(db,who,BATCH,payload):
            return token
        tasks = pending(db,payload['snapshot'],day)
        selected = []
        recipients = Counter()
        for uid,version in payload['picks']:
            task = tasks.get(uid)
            require(task and task['token']==version,'任务或排期已变化，请重新选择。')
            require(task['cycle'],'未找到分配记录，请核对题目。')
            require(action=='transfer' or task['editable'],'原主审已无审校权限，仅可转交任务。')
            if action=='remind':
                require(task['status']=='late',f'{uid} 尚未逾期。')
                require(task['reminded']!=day,f'{uid} 今天已向当前主审发送提醒。')
            elif action!='transfer':
                require((task['due'] or '')!=payload['due'],f'{uid} 的截止日没有变化。')
            task['title'] = task['title'] or request.app.state.expert_index[uid]['title']
            recipients[task['owner']] += 1
            selected.append(task)
        changes = _handoff(db,request,form,payload,tasks,selected,commit) if action=='transfer' else None
        if not commit:
            return user,dict(selection=payload,seal=_seal(request,who,payload),items=selected,
                             recipients=len(recipients),day=day,changes=changes)
        if action=='transfer':
            _remember(db,who,BATCH,payload,dict(action=action,count=len(selected),target=payload['target']))
            return token
        now = _now()
        for task in selected:
            due = task['due'] if action=='remind' else payload['due'] or None
            db.execute("""INSERT INTO expert_schedule_events(uid,cycle,owner,actor,action,due,day,created)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (task['uid'],task['cycle'],task['owner'],who,action,due,day,now))
            audit_store.record(db,who,'expert',action,task['uid'],role=PUBLISH,related=task['owner'])
        if action=='remind':
            for owner,n in recipients.items():
                _notify(db,owner,f'截至 {day}，你有 {n} 道审校任务已逾期，请在「我的审校」中查看并处理。',
                        None,None,event_key='expert-due:'+digest(who+'|'+token))
        _remember(db,who,BATCH,payload,dict(action=action,count=len(selected),recipients=len(recipients),due=payload['due']))
        return token


def install(app,context):
    def page(user):
        role = access(user)
        require(role,'没有这条可访问的记录。',404)
        return dict(context(user,ROOT),workload=True,staff_role=role,scheduling=ACTIONS)

    @app.get(ROOT,include_in_schema=False)
    def listing(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            user = _actor(db,request)
            data = page(user)
            data.update(_overview(db,request,user))
        return _html(request,'expert_workload.html',data)

    async def schedule(request,commit):
        form = await _form(request,max_bytes=12288,max_fields=SIZE+9)
        back = _url(_filters(request))
        try:
            result = await run_in_threadpool(_process,request,form,commit)
        except ApiError as exc:
            if exc.status not in (409,422):
                raise
            with _db(request) as db:
                data = page(_actor(db,request,PUBLISH))
            return _html(request,'workload_confirm.html',dict(data,error=exc,back=back),exc.status)
        if commit:
            return RedirectResponse(_url(_filters(request),completed=result),status_code=303,
                                    headers={'Cache-Control':'private, no-store'})
        user,selection = result
        return _html(request,'workload_confirm.html',dict(page(user),**selection,back=back,apply_url=_url(_filters(request),'/apply')))

    @app.post(ROOT+'/preview',include_in_schema=False)
    async def preview(request: Request):
        return await schedule(request,False)

    @app.post(ROOT+'/apply',include_in_schema=False)
    async def apply(request: Request):
        return await schedule(request,True)
