"""Transactional review actions. Keep unpublished versions out of the member catalog."""
import hmac
import json
import re
import subprocess

from site_app.errors import ApiError
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.trial_corrections import REVIEW, PUBLISH, _actor, _conflict, _number, _text
from site_app.trial_editions import content_digest, current, is_member, reindex_edition, roles_of
from site_app.writes import _check_staff_csrf, _db, _now

STATES = {'open':'待认领','editing':'修订中','returned':'已退回','review':'多人复核',
          'ready':'待批准','released':'已入库'}
ACTIONS = {'claim':'认领','assign':'分配','release':'放回队列','save':'保存草稿','submit':'送交复核',
           'agree':'复核通过','return':'退回修订','publish':'批准入库'}
CHECKS = {'source_ok':'原始来源与引用位置可查','meaning_ok':'题意、量词、条件与结论完整',
          'teaching_ok':'定义、符号、前置与示例适合本科生','status_ok':'研究状态与文献日期已核实',
          'rights_ok':'已核对署名、使用范围及可能重复的题目'}


def require(ok, message, status=409):
    if not ok:
        raise ApiError(status, 'expert_review', message)


def actor(db, request, role=None):
    user = _actor(db, request, role)
    require({REVIEW,PUBLISH}.intersection(roles_of(user)), '没有这条可访问的记录。', 404)
    return user


def task_for(db, request, uid):
    require(uid in request.app.state.expert_index, '未找到审校记录。', 404)
    row = db.execute('SELECT * FROM expert_tasks WHERE uid=? AND snapshot=?',
                     (uid,request.app.state.expert_snapshot)).fetchone()
    require(row, '未找到审校记录。', 404)
    return row


def eligible(row):
    return is_member(row) and REVIEW in roles_of(row)


def _check(db, request, uid, form):
    action = form.get('action')
    require(action in ACTIONS, '无效操作。', 422)
    role = PUBLISH if action in ('assign','publish') else None if action=='return' else REVIEW
    user = actor(db, request, role)
    _check_staff_csrf(user, form)
    who = user['forum_user_id']
    task = task_for(db, request, uid)
    intent = form.get('intent','')
    require(re.fullmatch(r'[A-Za-z0-9_-]{16,100}',intent), '请重新打开表单。', 422)
    payload = digest(json.dumps([uid, {k:v for k,v in form.items() if k != 'csrf'}],sort_keys=True))
    replay = db.execute('SELECT payload FROM expert_events WHERE actor=? AND intent=?',(who,intent)).fetchone()
    if replay:
        require(replay['payload']==payload, '操作标识已用于其他提交。')
        return None
    if task['revision'] != _number(form.get('revision')) or task['state']=='released':
        _conflict()
    return user, task, payload


def publication_check(db, request, task, who, intent):
    """Bind confirmation to this publisher, reviewed manuscript, votes and release baseline."""
    uid = task['uid']
    require(task['state']=='ready', '尚未完成两名专家的独立复核。')
    draft = db.execute('SELECT * FROM expert_drafts WHERE uid=? AND number=?',(uid,task['draft'])).fetchone()
    require(draft and draft['checked'] and draft['author']==task['owner']
            and draft['digest']==content_digest(draft['title'],draft['markdown']), '稿件已变化，需重新送审。')
    reviews = db.execute('SELECT actor,reason,created FROM expert_votes WHERE uid=? AND number=? ORDER BY actor',
                         (uid,task['draft'])).fetchall()
    voters = [r['actor'] for r in reviews]
    people = [*voters,task['owner']]
    require(len(voters)==2 and len(set(people+[who]))==4, '主审、两名复核人与发布员须分别由不同账号担任。')
    for person in people:
        require(eligible(db.execute('SELECT * FROM users WHERE forum_user_id=?',(person,)).fetchone()),
                '主审或复核人已无审校权限，请退回重审。')
    edition = current(db, uid)
    require((edition['version'] if edition else 0)==draft['base'],'主库版本已变化，请退回主审重新核对。')
    if not edition:
        require(request.app.state.expert_index[uid]['kind'] in ('added','candidate') and
                not db.execute('SELECT 1 FROM problem_aliases WHERE alias=?',(uid,)).fetchone()
                and not db.execute('SELECT 1 FROM problems WHERE problem_uid=?',(uid,)).fetchone(),
                '编号已占用，或原题已发生变化。')
    value = ['expert-publish',who,intent,task['snapshot'],uid,task['revision'],draft['number'],
             draft['author'],draft['base'],draft['digest'],draft['source'],[tuple(r) for r in reviews]]
    seal = hmac.digest(request.app.state.settings.session_secret.encode(),json.dumps(value).encode(),'sha256').hex()
    return draft, voters, edition, seal


def _confirmed(db, request, task, who, form):
    draft,voters,edition,seal = publication_check(db,request,task,who,form['intent'])
    require(form.get('confirm')=='yes','请在正式发布确认页核对最终稿、来源和两份意见。',422)
    require(form.get('draft')==str(draft['number']) and
            hmac.compare_digest(form.get('seal','').encode(),seal.encode()),
            '确认内容与当前送审稿或复核意见不一致，请重新核对。')
    return draft,voters,edition


def _scan(request, uid, form):
    with _db(request) as db:
        db.execute('BEGIN')
        info = _check(db, request, uid, form)
        if not info:
            return None
        user, task, _ = info
        draft, _, _ = _confirmed(db,request,task,user['forum_user_id'],form)
        _text(form,'reason',3000)
    return draft['digest'], check_formulas(draft['number'],draft['title'],draft['markdown'])


def check_formulas(version, title, markdown):
    from site_app.problem_editorial_latex import render_many
    fingerprint = renderer_sha256()
    try:
        checks = render_many([('title',version,title),('body',version,markdown)])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise ApiError(503, 'renderer_unavailable', '公式检查暂不可用，请稍后重试。') from exc
    require(set(checks)=={'title','body'} and all(not r['warning'] and not r['fallbacks'] for r in checks.values()),
            '公式校验未通过，请退回修订。', 422)
    return fingerprint


def _publish(db, request, task, form, who, reason, scan, now):
    uid = task['uid']
    item = request.app.state.expert_index[uid]
    draft, voters, edition = _confirmed(db,request,task,who,form)
    require(scan==(draft['digest'],renderer_sha256()), '公式校验与当前稿不匹配。')
    title, body = draft['title'], draft['markdown']
    if not edition:
        db.execute("""INSERT INTO problems(problem_uid,title,statement,overall_status,scope_kind,classifications)
                      VALUES(?,?,?,'pending_verification','overall',?)""",(uid,title,body,json.dumps(item['msc'])))
        db.execute("INSERT INTO research_meta(uid,review_state) VALUES(?,'reviewed')",(uid,))
        db.executemany("INSERT INTO trial_catalog_directions(uid,code) VALUES(?,?)",
                       [(uid,c) for c in sorted({s.lower() for s in item['msc']})])
    version = db.execute('SELECT COALESCE(MAX(version),0)+1 FROM trial_editions WHERE uid=?',(uid,)).fetchone()[0]
    db.execute('INSERT INTO trial_editions VALUES (?,?,?,?,?,?,?,?,?)',
               (uid,version,draft['base'] or None,title,body,edition['source_sha'] if edition else digest(body),
                draft['digest'],draft['author'],now))
    vote = db.execute('SELECT reason,created FROM expert_votes WHERE uid=? AND number=? AND actor=?',
                      (uid,task['draft'],voters[0])).fetchone()
    db.execute('INSERT INTO trial_approvals VALUES(?,?,?,?,?,?)',
               (uid,version,draft['digest'],voters[0],vote['reason'],vote['created']))
    db.execute("""INSERT INTO trial_releases(uid,version,review) VALUES(?,?,'reviewed')
                  ON CONFLICT(uid) DO UPDATE SET version=excluded.version,review='reviewed'""",(uid,version))
    db.execute('INSERT INTO trial_release_events VALUES(?,?,?,?,?)',(uid,version,who,reason,now))
    db.execute('INSERT INTO expert_admissions VALUES(?,?,?,?,?)',(uid,task['draft'],version,who,now))
    reindex_edition(db,uid,title,body)
    if not edition:
        db.execute('UPDATE search_doc SET published_at=? WHERE doc_key=?',(now,'problem:'+uid))


def change(request, uid, form):
    action = form.get('action')
    # Never hold a SQLite writer lock while invoking the renderer.
    scan = _scan(request,uid,form) if action=='publish' else None
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        write_action(db, request, uid, form, scan)


def review_draft(db, task, action):
    draft = db.execute('SELECT * FROM expert_drafts WHERE uid=? AND number=?',
                       (task['uid'],task['draft'])).fetchone()
    require(draft and draft['checked'] and draft['author']==task['owner'], '送审稿已变化，请重新打开。')
    if action=='agree':
        edition = current(db,task['uid'])
        require(draft['base']==(edition['version'] if edition else 0),'主库版本已变化，请先退回修订。')
    return draft


def write_action(db, request, uid, form, scan=None, *, peer_draft=None):
    """Caller owns the write transaction. Single and batch actions use identical checks and events."""
    info = _check(db, request, uid, form)
    if not info:
        return
    user, task, payload = info
    action = form['action']
    who, now = user['forum_user_id'], _now()
    state, owner, number = task['state'],task['owner'],task['draft']
    reason = _text(form,'reason',3000,required=action not in ('claim','save'))
    target = None
    if peer_draft is not None:
        require(state=='review' and number==peer_draft and who!=owner,'送审稿已变化，请重新打开待复核列表。')
    if peer_draft is not None or (action=='return' and PUBLISH not in roles_of(user)):
        require(not db.execute('SELECT 1 FROM expert_votes WHERE uid=? AND number=? AND actor=?',
                               (uid,number,who)).fetchone(), '已复核该版本。')
    if action in ('agree','return'):
        review_draft(db,task,action)
    if action=='claim':
        require(state=='open' and not owner, '题目已被认领。')
        owner, state = who, 'editing'
    elif action=='assign':
        person = db.execute('SELECT * FROM users WHERE handle=?',(_text(form,'target',64),)).fetchone()
        require(eligible(person), '请选择已验证的在职审校员。',422)
        target = person['forum_user_id']
        require(target!=owner,'该审校员已负责此题。')
        owner, state = target, 'editing'
    elif action=='release':
        require(who==owner and state in ('editing','returned'), '当前不能放回。')
        owner, state = None, 'open'
    elif action in ('save','submit'):
        require(who==owner and state in ('editing','returned'), '请由当前主审修订。')
        base = _number(form.get('base'))
        edition = current(db,uid)
        if base != (edition['version'] if edition else 0):
            _conflict()
        checked = action=='submit'
        require(not checked or all(form.get(k)=='yes' for k in CHECKS), '请逐项核对后送审。',422)
        source = _text(form,'source',2000,required=checked)
        title = _text(form,'title',300)
        body = _text(form,'markdown',24000).replace('\\r\\n','\\n')
        number += 1
        db.execute('INSERT INTO expert_drafts VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (uid,number,who,base,title,body,source,content_digest(title,body),int(checked),now))
        state = 'review' if checked else 'editing'
    elif action=='return':
        if 'draft' in form and peer_draft is None:
            require(PUBLISH in roles_of(user) and state=='ready' and form['draft']==str(number),
                    '待发布稿已变化，请重新核对。')
        require(state in ('review','ready') and who!=owner and
                (state=='review' or PUBLISH in roles_of(user)), '当前不能退回。')
        state = 'returned'
    elif action=='agree':
        require(state=='review' and who!=owner, '不能复核自己的稿件或重复投票。')
        vote = db.execute('INSERT INTO expert_votes VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING',
                          (uid,number,who,reason,now))
        require(vote.rowcount==1, '已复核该版本。')
        count = db.execute('SELECT count(*) FROM expert_votes WHERE uid=? AND number=?',(uid,number)).fetchone()[0]
        if count==2:
            state='ready'
    elif action=='publish':
        _publish(db, request, task, form, who, reason, scan, now)
        state='released'
    db.execute('UPDATE expert_tasks SET owner=?,state=?,draft=?,revision=revision+1,updated=? WHERE uid=?',
               (owner,state,number,now,uid))
    db.execute("""INSERT INTO expert_events(uid,actor,action,target,number,reason,created,intent,payload)
                  VALUES(?,?,?,?,?,?,?,?,?)""",(uid,who,action,target,number,reason,now,form['intent'],payload))
