"""Publisher-confirmed, workload-aware allocation of unclaimed tasks."""
from collections import Counter
import hmac
import json
import re

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app.campus_fields import AREAS, AREA_BY_CODE
from site_app.contact import _form
from site_app.errors import ApiError
from site_app.expert_actions import eligible, require, write_action
from site_app.problem_editorial_store import digest
from site_app.trial_corrections import PUBLISH, _actor
from site_app.writes import INTENT, _check_staff_csrf, _db, _html, _remember, _replay


ROOT = '/staff/reviewer-workload/allocate'
BATCH = 'expert-allocation'
LABELS = {key:value[0] for key,value in AREAS.items()}
LABELS['fallback'] = '跨方向补位'
NAMES = {name:key for key,(label,classes) in AREAS.items() for name in (key,label,*classes.values())}
NAMES.update({'代数':'algebra','几何':'geometry','拓扑':'geometry','分析':'analysis','组合数学':'discrete',
              '图论':'discrete','概率论':'probability','概率':'probability','应用数学':'applications'})


def directions(raw):
    result = set()
    for value in json.loads(raw):
        if not isinstance(value,str):
            continue
        for term in re.split(r'[,，、;；/]',value.casefold()):
            term = term.strip()
            match = re.fullmatch(r'(?:msc[-: ]*)?(\d{2})(?:[a-z]\d{2})?',term)
            key = AREA_BY_CODE.get(match[1]) if match else NAMES.get(term)
            if key:
                result.add(key)
    return sorted(result)


def roster(db,snapshot):
    load = Counter(r[0] for r in db.execute("""SELECT owner FROM expert_tasks
        WHERE snapshot=? AND state IN ('editing','returned')""",(snapshot,)))
    return [dict(handle=u['handle'],identity=u['forum_user_id'],current=load[u['forum_user_id']],
                 fields=directions(u['research_areas']))
            for u in db.execute("""SELECT handle,forum_user_id,roles,closed,email_verified,research_areas
                FROM users WHERE roles LIKE '%archive_editor%' ORDER BY handle""") if eligible(u)]


def plan(people,tasks,choices,cap):
    """Prioritize scarce matches, then the smallest projected queue. Never move existing work."""
    loads = {p['handle']:p['current'] for p in people}
    added = Counter()
    queue = []
    for uid,revision,fields in tasks:
        matches = [h for h in loads if fields.intersection(choices.get(h,()))]
        queue.append((len(matches) or len(people)+1,uid,revision,fields,matches))
    fallback = [h for h in loads if 'fallback' in choices.get(h,())]
    rows = []
    for _,uid,revision,fields,matches in sorted(queue):
        def lightest(pool):
            return min((h for h in pool if not cap or loads[h]<cap),
                       key=lambda h:(loads[h],added[h],h),default=None)
        handle = lightest(matches)
        if handle:
            reason = '、'.join(LABELS[k] for k in sorted(fields.intersection(choices[handle])))
        else:
            handle = lightest(fallback)
            reason = '跨方向补位' if handle else '达到上限' if matches or fallback else '无匹配方向'
        if handle:
            loads[handle] += 1
            added[handle] += 1
        rows.append((uid,revision,handle,reason))
    return rows,added


def _run(request,form,context):
    with _db(request) as db:
        commit = form is not None and form.get('step')=='apply'
        db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
        user = _actor(db,request,PUBLISH)
        who = user['forum_user_id']
        data = dict(context(user,ROOT),workload=True,labels=LABELS)
        state = request.app.state
        snapshot = state.expert_snapshot
        people = roster(db,snapshot)
        tasks = db.execute("""SELECT uid,revision FROM expert_tasks WHERE snapshot=? AND state='open'
                              AND owner IS NULL ORDER BY uid""",(snapshot,)).fetchall()
        data.update(people=people,total=len(state.expert_index),available=len(tasks))
        if form is None:
            token = request.query_params.get('done','')
            receipt = db.execute('SELECT response_json FROM intents WHERE actor_id=? AND action=? AND intent_id=?',
                                 (who,BATCH,token)).fetchone()
            if receipt:
                data['receipt'] = json.loads(receipt[0])
            return data
        _check_staff_csrf(user,form)
        token = form.get('intent','')
        require(INTENT.fullmatch(token) and form.get('step') in ('preview','apply'),'请刷新分配页。',422)
        limit = form.get('limit','')
        require(not limit or (re.fullmatch('[1-9][0-9]{0,3}',limit)),'请填写 1 至 9999 的待修订上限。',422)
        selected = sorted(k for k,v in form.items() if k.startswith('area.') and v=='yes')
        keys = {'csrf','intent','step','limit',*selected}
        if commit:
            keys.update(('confirm','seal'))
        require(selected and not form.keys()-keys,'请至少选择一名审校员和方向。',422)
        payload = dict(intentId=token,snapshot=snapshot,selected=selected,limit=limit,seal=form.get('seal',''))
        if commit:
            require(form.get('confirm')=='yes','请先核对并确认方案。',422)
            if _replay(db,who,BATCH,payload):
                return token
        options = {f"area.{key}.{p['handle']}":(p['handle'],key) for p in people for key in LABELS}
        require(all(k in options for k in selected),'审校员资格已变化，请重新选择。')
        choices = {}
        for name in selected:
            handle,key = options[name]
            choices.setdefault(handle,[]).append(key)
        areas = state.campus_library.area_members(db,AREAS)
        inputs = [(uid,rev,{k for k,ids in areas.items() if uid in ids}) for uid,rev in tasks]
        rows,added = plan(people,inputs,choices,int(limit or 0))
        content = json.dumps([BATCH,who,token,snapshot,people,selected,limit,rows],sort_keys=True).encode()
        seal = hmac.digest(state.settings.session_secret.encode(),content,'sha256').hex()
        count = sum(added.values())
        if not commit:
            return dict(data,preview=True,seal=seal,selected=selected,choices=choices,limit=limit,intent=token,
                        rows=rows,index=state.expert_index,added=added,count=count,
                        fallback=sum(reason=='跨方向补位' for _,_,_,reason in rows))
        require(count and hmac.compare_digest(payload['seal'].encode(),seal.encode()),
                '方案、账号或工作量已变化，请重新预览。')
        for uid,revision,target,reason in rows:
            if target:
                write_action(db,request,uid,dict(action='assign',target=target,revision=str(revision),
                    csrf=form['csrf'],intent='auto-'+digest(token+'|'+uid),reason='自动分配 · '+reason))
        _remember(db,who,BATCH,payload,dict(count=count,people=len(added),remaining=len(rows)-count))
        return token


def install(app,context):
    @app.get(ROOT,include_in_schema=False)
    def listing(request: Request):
        return _html(request,'expert_allocation.html',_run(request,None,context))

    @app.post(ROOT,include_in_schema=False)
    async def allocate(request: Request):
        form = await _form(request,max_bytes=262144,max_fields=10000)
        try:
            result = await run_in_threadpool(_run,request,form,context)
        except ApiError as exc:
            if exc.status not in (409,422):
                raise
            with _db(request) as db:
                data = context(_actor(db,request,PUBLISH),ROOT)
            return _html(request,'expert_allocation.html',dict(data,error=exc,workload=True),exc.status)
        if isinstance(result,str):
            return RedirectResponse(ROOT+'?done='+result,303,headers={'Cache-Control':'private, no-store'})
        return _html(request,'expert_allocation.html',result)
