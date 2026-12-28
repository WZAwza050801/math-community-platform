"""Private independent review of the exact submitted revision."""
from collections import Counter
from difflib import SequenceMatcher
from urllib.parse import urlencode

from site_app.expert_actions import actor, require, write_action
from site_app.expert_batch import SIZE
from site_app.trial_corrections import REVIEW, _number
from site_app.writes import INTENT, _check_staff_csrf, _db


ROOT = '/staff/peer-review'
STAGES = {'':'全部', 'first':'尚未复核', 'second':'已有一人通过', 'again':'再次送审'}
FIELDS = {'title':'题名', 'markdown':'正文', 'source':'来源与定位'}


def filters(request):
    params = request.query_params
    stage = params.get('stage','')
    raw = params.get('page','')
    return dict(stage=stage if stage in STAGES else '', q=params.get('q','').strip()[:120],
                page=max(1,int(raw)) if raw.isdecimal() and len(raw)<7 else 1)


def link(params, uid=None, *, opinion=False, **changes):
    path = ROOT + ('/'+uid if uid else '') + ('/opinion' if opinion else '')
    query = {k:v for k,v in {**params, **changes}.items() if v or k=='left'}
    if query.get('page')==1:
        del query['page']
    return path+('?'+urlencode(query) if query else '')


def queue(db, request, user):
    params = filters(request)
    who = user['forum_user_id']
    tasks = db.execute("""
        SELECT t.uid,t.draft,d.created,d.title,u.handle,
               (SELECT count(*) FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft) AS votes,
               EXISTS(SELECT 1 FROM expert_drafts p WHERE p.uid=t.uid AND p.number<t.draft AND p.checked) AS again,
               d.base!=coalesce(r.version,0) AS stale, s.reason
        FROM expert_tasks t JOIN expert_drafts d ON d.uid=t.uid AND d.number=t.draft
        LEFT JOIN users u ON u.forum_user_id=t.owner LEFT JOIN trial_releases r ON r.uid=t.uid
        LEFT JOIN expert_events s ON s.uid=t.uid AND s.number=t.draft AND s.action='submit'
        WHERE t.snapshot=? AND t.state='review' AND t.owner!=? AND d.checked AND d.author=t.owner
          AND NOT EXISTS(SELECT 1 FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft AND v.actor=?)
        ORDER BY d.created,t.uid""", (request.app.state.expert_snapshot,who,who))
    counts = Counter()
    rows = []
    for task in tasks:
        item = request.app.state.expert_index[task['uid']]
        if params['q'] and params['q'].casefold() not in ' '.join(
                [item['uid'],item['key'],item['title'],task['title'],*item['msc']]).casefold():
            continue
        stages = ['', 'second' if task['votes'] else 'first']
        if task['again']:
            stages.append('again')
        counts.update(stages)
        if params['stage'] in stages:
            rows.append((task,item))
    pages = max(1,(len(rows)+SIZE-1)//SIZE)
    page = params['page'] = min(pages,params['page'])
    receipt = None
    token = request.query_params.get('completed','')
    if INTENT.fullmatch(token):
        receipt = db.execute("""SELECT e.uid,e.action,e.number,e.reason,e.created FROM expert_events e
            JOIN expert_tasks t ON t.uid=e.uid WHERE e.actor=? AND e.intent=? AND t.snapshot=?
            AND e.action IN ('agree','return')""", (who,token,request.app.state.expert_snapshot)).fetchone()
    return dict(filters=params, stages=STAGES, counts=counts, total=len(rows), pages=pages, page=page,
                rows=rows[(page-1)*SIZE:page*SIZE], receipt=receipt,
                href=lambda **kw:link(params,**kw))


def _change(i, old, j, new):
    if not old or not new or max(len(old),len(new))>500 or '\n' in old or '\n' in new:
        return i, ([(False,old)] if old is not None else None), j, ([(False,new)] if new is not None else None)
    a, b = [], []
    for op,start,end,left,right in SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
        if start<end:
            a.append((op!='equal',old[start:end]))
        if left<right:
            b.append((op!='equal',new[left:right]))
    return i,a,j,b


def differences(before, after):
    """Only changed source lines. Bound matching work for long or repetitive manuscripts."""
    result = {}
    for key,label in FIELDS.items():
        a = before.get(key,'') or ''
        b = after.get(key,'') or ''
        if a==b:
            continue
        old, new = a.split('\n'), b.split('\n')
        changes = []
        if len(old)+len(new)>1400:
            changes.append(_change(1,a,1,b))
        else:
            for op,i,j,k,l in SequenceMatcher(None,old,new).get_opcodes():
                if op!='equal':
                    changes.append(_change(i+1,'\n'.join(old[i:j]) if i<j else None,
                                           k+1,'\n'.join(new[k:l]) if k<l else None))
        result[label] = changes
    return result


def comparison(db, task, versions, left):
    number = task['draft']
    choices = {n:v for n,v in versions.items() if n<number}
    previous = max((n for n,v in choices.items() if n>0 and v['checked']),default=0)
    if left is None:
        left = previous
    require(left in choices,'未找到可用的对比基准。',404)
    draft = versions[number]
    require(draft['checked'] and draft['author']==task['owner'],'送审稿已变化，请重新打开。')
    reason = db.execute("""SELECT reason FROM expert_events WHERE uid=? AND number=? AND action='submit'""",
                        (task['uid'],number)).fetchone()
    returned = db.execute("""SELECT reason FROM expert_events WHERE uid=? AND action='return'
                             AND number=? ORDER BY id DESC LIMIT 1""",(task['uid'],previous)).fetchone()
    return dict(before=choices[left], draft=draft, left=left, choices=choices, previous=previous,
                differences=differences(choices[left],draft), reason=reason[0] if reason else '',
                returned=returned[0] if returned else '', stale=draft['base']!=versions.get(-1,{}).get('version',0))


def decide(request, uid, form, draft):
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        user = actor(db,request,REVIEW)
        _check_staff_csrf(user,form)
        require(form.get('action') in ('agree','return'),'请选择通过或退回修订。',422)
        require(form.get('reason','').strip(),'请填写复核依据或具体修改建议。',422)
        require(form.get('confirm')=='yes','请确认已核对本次送审稿和来源。',422)
        require(INTENT.fullmatch(form.get('intent','')),'请重新打开复核意见页。',422)
        require(set(form)=={'csrf','intent','revision','draft','action','reason','confirm'},
                '复核表单不完整，请重新打开。',422)
        number = _number(form['draft'])
        require(draft is None or draft==number,'送审稿已变化，请重新打开。')
        write_action(db,request,uid,form,peer_draft=number)
