"""Preview and atomically commit a page of expert assignments or independent reviews."""
import hmac
import json

from site_app.expert_actions import actor, eligible, require, task_for, write_action
from site_app.problem_editorial_store import digest
from site_app.trial_corrections import PUBLISH, REVIEW, _conflict, _number, _text
from site_app.trial_editions import current, roles_of
from site_app.writes import INTENT, _check_staff_csrf, _db, _remember, _replay


SIZE = 25
BATCH = 'expert-batch'


def editors(db):
    return [r['handle'] for r in db.execute(
        'SELECT handle,roles,email_verified,closed FROM users WHERE email_verified=1 AND closed=0 ORDER BY handle')
        if eligible(r)]


def options(task, user, voted):
    roles = roles_of(user)
    if task['state']=='open' and not task['owner'] and PUBLISH in roles:
        return ['assign']
    if not {REVIEW,PUBLISH}.intersection(roles) or task['owner']==user['forum_user_id']:
        return []
    if task['state']=='review':
        return ['agree','return'] if REVIEW in roles and not voted else ['return']
    if task['state']=='ready' and PUBLISH in roles:
        return ['return']
    return []


def receipt(db, user, token):
    if token and INTENT.fullmatch(token):
        row = db.execute("""SELECT response_json FROM intents WHERE actor_id=? AND action=? AND intent_id=?""",
                         (user['forum_user_id'],BATCH,token)).fetchone()
        if row:
            return json.loads(row[0])


def _selection(db, request, form, commit):
    action = form.get('action')
    require(action in ('assign','agree','return'), '请选择分配、复核通过或退回。',422)
    user = actor(db, request, {'assign':PUBLISH,'agree':REVIEW}.get(action))
    _check_staff_csrf(user,form)
    intent = form.get('intent','')
    require(INTENT.fullmatch(intent), '请刷新题库后重新选择。',422)
    picks = sorted((k[5:],_number(v)) for k,v in form.items() if k.startswith('pick.'))
    require(1<=len(picks)<=SIZE, f'请在当前页选择 1 至 {SIZE} 道题。',422)
    target = form.get('target','') if action=='assign' else ''
    keys = {'action','intent','target','csrf'} | {'pick.'+uid for uid,_ in picks}
    if commit:
        keys.update(('seal','reason','confirm'))
        if action!='assign':
            for uid,_ in picks:
                keys.add('checked.'+uid)
                require(form.get('checked.'+uid)=='yes','请逐题核对当前送审稿。',422)
        require(form.get('confirm')=='yes','请确认本次操作。',422)
    require(not form.keys()-keys, '表单包含未知字段，请刷新。',422)
    payload = dict(intentId=intent, action=action, target=target, picks=picks,
                   snapshot=request.app.state.expert_snapshot)
    if action=='assign':
        editor = db.execute('SELECT * FROM users WHERE handle=?',(target,)).fetchone()
        require(eligible(editor),'请选择一名已验证且仍有审校权限的成员。',422)
        payload['editor_id'] = editor['forum_user_id']
    raw = json.dumps([BATCH,user['forum_user_id'],payload],sort_keys=True).encode()
    seal = hmac.digest(request.app.state.settings.session_secret.encode(),raw,'sha256').hex()
    if commit:
        require(hmac.compare_digest(form.get('seal','').encode(),seal.encode()),
                '选择或操作已改变，请重新预览。')
    return user,payload,seal


def process(request, form, commit):
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
        user,payload,seal = _selection(db,request,form,commit)
        who, action, target = user['forum_user_id'],payload['action'],payload['target']
        if commit:
            payload['reason'] = _text(form,'reason',1000)
            if _replay(db,who,BATCH,payload):
                return payload['intentId']
        rows = []
        for uid,revision in payload['picks']:
            task = task_for(db,request,uid)
            if task['revision']!=revision:
                _conflict()
            voted = db.execute('SELECT 1 FROM expert_votes WHERE uid=? AND number=? AND actor=?',
                               (uid,task['draft'],who)).fetchone()
            require(action in options(task,user,voted), f'题目 {uid} 不符合当前操作条件，请重新选择。')
            draft = None
            if action!='assign':
                draft = db.execute('SELECT * FROM expert_drafts WHERE uid=? AND number=?',
                                   (uid,task['draft'])).fetchone()
                require(draft and draft['checked'] and draft['author']==task['owner'], '送审稿已变化，请重新打开。')
                if action=='agree':
                    edition = current(db,uid)
                    require(draft['base']==(edition['version'] if edition else 0),'主库版本已变化，请先退回修订。')
            rows.append(dict(task=task,item=request.app.state.expert_index[uid],draft=draft))
        if not commit:
            return user, dict(selection=payload,seal=seal,items=rows)
        for uid,revision in payload['picks']:
            single = dict(action=action,revision=str(revision),reason=payload['reason'],target=target,
                          csrf=form['csrf'],intent='batch-'+digest(payload['intentId']+'|'+uid))
            write_action(db,request,uid,single)
        _remember(db,who,BATCH,payload,dict(action=action,count=len(rows),target=target))
        return payload['intentId']
