"""Member-only tasks, proof review and inbox links. Writes run inside BEGIN IMMEDIATE."""
from collections import defaultdict
import re
from secrets import token_hex

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app import space_board
from site_app.campus_inbox import local_time
from site_app.errors import ApiError
from site_app.messages import _blocked
from site_app.writes import (_body, _check_staff_csrf, _db, _notify, _now, _private_error,
                             _require_posting_allowed, _run)

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_work (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
    panel TEXT NOT NULL CHECK(panel IN ('tasks','proof')),
    author TEXT NOT NULL REFERENCES users(forum_user_id),
    body TEXT NOT NULL, assignee TEXT REFERENCES users(forum_user_id),
    state TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS room_work_panel ON room_work(room,panel,id);
CREATE TABLE IF NOT EXISTS room_work_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item INTEGER NOT NULL REFERENCES room_work(id) ON DELETE CASCADE,
    actor TEXT NOT NULL REFERENCES users(forum_user_id),
    action TEXT NOT NULL, version INTEGER NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS room_work_item ON room_work_log(item,id);
CREATE TABLE IF NOT EXISTS room_alerts (
    event TEXT PRIMARY KEY, room TEXT NOT NULL, actor TEXT NOT NULL, recipient TEXT NOT NULL,
    panel TEXT NOT NULL, target INTEGER NOT NULL,
    FOREIGN KEY(room,actor) REFERENCES research_people(room,actor) ON DELETE CASCADE,
    FOREIGN KEY(room,recipient) REFERENCES research_people(room,actor) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS room_alert_receiver ON room_alerts(room,recipient);
CREATE INDEX IF NOT EXISTS room_alert_sender ON room_alerts(room,actor);
CREATE TRIGGER IF NOT EXISTS release_room_task AFTER DELETE ON research_people BEGIN
    UPDATE room_work SET assignee=NULL, version=version+1
      WHERE room=OLD.room AND assignee=OLD.actor;
END;
CREATE TRIGGER IF NOT EXISTS drop_room_alert AFTER DELETE ON room_alerts BEGIN
    DELETE FROM notifications WHERE event_key=OLD.event AND user_id=OLD.recipient;
END;
CREATE TRIGGER IF NOT EXISTS block_room_alert AFTER INSERT ON blocks BEGIN
    DELETE FROM room_alerts WHERE (actor=NEW.blocker_id AND recipient=NEW.blocked_id)
        OR (actor=NEW.blocked_id AND recipient=NEW.blocker_id);
END;
""" + space_board.SCHEMA

PANELS = {'tasks': '任务分配', 'proof': '证明步骤', 'board': '数学白板'}
TASK = {'todo': '待开始', 'doing': '进行中', 'done': '已完成'}
PROOF = {'pending': '待复核', 'revise': '需修改', 'approved': '已复核'}
EVENT = {'create': '创建', 'edit': '已修订', 'claim': '认领任务', 'status': '更新进度',
         'approve': '复核通过', 'revise': '建议修改', 'comment': '讨论'}
MENTION = re.compile(r'(?<![a-zA-Z0-9_@.+-])@([a-zA-Z0-9-]{3,32})(?![a-zA-Z0-9_-])')


def people(conn, rid, actor):
    rows = conn.execute("""SELECT u.handle,u.nickname,p.actor FROM research_people p JOIN users u
        ON u.forum_user_id=p.actor WHERE p.room=? AND p.joined=1 AND u.closed=0 AND u.email_verified=1
        AND NOT EXISTS (SELECT 1 FROM blocks b WHERE
          (b.blocker_id=p.actor AND b.blocked_id=?) OR (b.blocker_id=? AND b.blocked_id=p.actor))
        ORDER BY u.handle""", (rid, actor, actor))
    return {r['handle']: r for r in rows}


def alert(conn, rid, actor, peer, panel, target, reason):
    if not peer or peer == actor or _blocked(conn, actor, peer):
        return
    if not conn.execute('SELECT 1 FROM research_people WHERE room=? AND actor=? AND joined=1',
                        (rid, peer)).fetchone():
        return
    body = {'mention': '有成员在研究空间提到了你。', 'assign': '有一项研究任务指派给你。',
            'review': '你的证明步骤有新的复核意见。'}[reason]
    key = 'space-' + reason + ':' + token_hex(12)
    conn.execute('INSERT INTO room_alerts VALUES(?,?,?,?,?,?)', (key, rid, actor, peer, panel, target))
    _notify(conn, peer, body, None, None, kind='legacy', event_key=key)


def mentions(conn, rid, actor, panel, target, body, previous=''):
    handles = set(MENTION.findall(body.lower())) - set(MENTION.findall(previous.lower()))
    if not handles:
        return
    members = people(conn, rid, actor)
    recipients = [members[h]['actor'] for h in handles if h in members and members[h]['actor'] != actor]
    if len(recipients) > 12:
        raise ApiError(422, 'too_many_mentions', '每次最多提及 12 位成员。')
    for peer in recipients:
        alert(conn, rid, actor, peer, panel, target, 'mention')


def notice(conn, request, row):
    from site_app.campus_spaces import ROOT, room_for
    from site_app.research_access_l184 import may_read_candidates

    a = conn.execute('SELECT * FROM room_alerts WHERE event=? AND recipient=?',
                     (row['event_key'], row['user_id'])).fetchone()
    if not a or not may_read_candidates(conn, request):
        return {}
    try:
        room_for(conn, row['user_id'], a['room'])
    except ApiError:
        return {}
    panel = a['panel']
    url = ROOT + '/' + a['room']
    if panel == 'chat':
        return dict(pageHref=url+'/chat#message-'+str(a['target']), pageLabel='查看群聊')
    if panel == 'activity':
        return dict(pageHref=url+'/activity?entry='+str(a['target']), pageLabel='查看讨论')
    if panel == 'discussion':
        return dict(pageHref=url+'#entry-'+str(a['target']), pageLabel='查看讨论')
    if panel == 'note':
        return dict(pageHref=url+'#shared-note', pageLabel='查看共享笔记')
    if panel == 'tasks':
        return dict(pageHref=url+'/tasks/'+str(a['target']), pageLabel='查看任务')
    return dict(pageHref=url+'/proof/'+str(a['target'])+'/review', pageLabel='查看证明步骤')


def change(conn, room, actor, panel, data):
    from site_app.campus_spaces import missing, text

    rid = room['id']
    action = data.get('action')
    task = panel == 'tasks'
    now = _now()
    old = None
    if action != 'create':
        old = conn.execute('SELECT * FROM room_work WHERE room=? AND panel=? AND id=?',
                           (rid, panel, str(data.get('item', '')))).fetchone()
        if not old:
            missing()
        if task:
            linked = conn.execute('SELECT meeting FROM meeting_tasks WHERE room=? AND item=?',
                                  (rid,old['id'])).fetchone()
            if linked:
                from site_app.space_schedule import lookup
                lookup(conn,rid,actor,linked['meeting'])
        if str(old['version']) != str(data.get('version')):
            raise ApiError(409, 'work_changed', '该条目已更新，请刷新后对照最新内容。')
        manager = actor in (room['owner'], old['author'])
        item, state, assignee = old['id'], old['state'], old['assignee']
        body = old['body']
        version = old['version'] + 1
    log = ''
    if action in ('create', 'edit'):
        if old and (not manager or (not task and actor != old['author'])):
            raise ApiError(403, 'forbidden', '你不能修订此条目。')
        body = text(data, 'body', 500 if task else 6000)
        assignee = None
        if task:
            handle = str(data.get('assignee', '')).strip().lower()
            if handle:
                user = people(conn, rid, actor).get(handle)
                if not user:
                    raise ApiError(422, 'invalid_assignee', '请选择已加入空间的成员。')
                assignee = user['actor']
        state = (old['state'] if old else 'todo') if task else 'pending'
        if old:
            log = '修改前的内容\n' + old['body']
    elif action == 'claim' and task and not assignee:
        assignee = actor
    elif action == 'status' and task and data.get('state') in TASK:
        if not manager and actor != assignee:
            raise ApiError(403, 'forbidden', '只有任务创建人、负责人或空间创建人可更新进度。')
        state = data['state']
        log = TASK[state]
    elif action in ('approve', 'revise') and not task:
        if actor == old['author']:
            raise ApiError(403, 'forbidden', '请由另一位成员复核。')
        if state != 'pending':
            raise ApiError(409, 'already_checked', '这版已有复核结论。')
        if action == 'revise' or str(data.get('body', '')).strip():
            log = text(data, 'body', 2000)
        state = 'approved' if action == 'approve' else 'revise'
    elif action == 'comment':
        log = text(data, 'body', 2000)
        version = old['version']
    else:
        raise ApiError(422, 'invalid_work', '请选择可用操作。')

    if not old:
        version = 1
        item = conn.execute("""INSERT INTO room_work(room,panel,author,body,assignee,state,updated)
            VALUES(?,?,?,?,?,?,?)""", (rid, panel, actor, body, assignee, state, now)).lastrowid
    else:
        conn.execute('UPDATE room_work SET body=?,assignee=?,state=?,version=?,updated=? WHERE id=?',
                     (body, assignee, state, version, now, item))
    conn.execute('INSERT INTO room_work_log(item,actor,action,version,body,created) VALUES(?,?,?,?,?,?)',
                 (item, actor, action, version, log, now))
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (now, rid))
    if assignee and (not old or old['assignee'] != assignee):
        alert(conn, rid, actor, assignee, panel, item, 'assign')
    if action in ('approve', 'revise'):
        alert(conn, rid, actor, old['author'], panel, item, 'review')
    if action in ('create', 'edit'):
        mentions(conn, rid, actor, panel, item, body, old['body'] if old else '')
    else:
        mentions(conn, rid, actor, panel, item, log)
    return item


def work_version(conn, rid, panel):
    latest = conn.execute("""SELECT coalesce(max(l.id),0) FROM room_work w
        JOIN room_work_log l ON w.id=l.item WHERE w.room=? AND w.panel=?""", (rid, panel)).fetchone()[0]
    if panel == 'tasks':
        # Removing an assignee increments the task version without creating a log.
        versions = conn.execute("SELECT coalesce(sum(version),0) FROM room_work WHERE room=? AND panel='tasks'",
                                (rid,)).fetchone()[0]
        return f'{latest}:{versions}'
    return latest


def task_data(rows, actor, scope):
    groups = {'all': rows, 'mine': [], 'open': [], **{key: [] for key in TASK}}
    if scope not in groups:
        raise ApiError(422, 'invalid_scope', '请选择任务范围。')
    for row in rows:
        groups[row['state']].append(row)
        if row['assignee'] == actor:
            groups['mine'].append(row)
        elif not row['assignee'] and row['state'] != 'done':
            groups['open'].append(row)
    return dict(rows=groups[scope], counts={name: len(group) for name, group in groups.items()},
                outstanding=sum(row['state'] != 'done' for row in groups['mine']),
                rate=round(100 * len(groups['done']) / len(rows)) if rows else 0,
                scope=scope, filters={'all': '全部', 'mine': '我负责的', 'open': '待认领', **TASK})


def proof_review(conn, step, events):
    from site_app.space_collaboration import display_diff

    # Only compare recorded revisions visible to this member.
    edit = next((e for e in events if e['action'] == 'edit'), None)
    verdict = next((e for e in events if e['action'] in ('approve', 'revise')), None)
    comparison = None
    if edit:
        previous = edit['body'].removeprefix('修改前的内容\n')
        comparison = display_diff(previous, step['body'])
    number = conn.execute("""SELECT count(*) FROM room_work
        WHERE room=? AND panel='proof' AND id<=?""", (step['room'], step['id'])).fetchone()[0]
    return dict(number=number, comparison=comparison, verdict=verdict)


def proof_list(rows, scope):
    if scope != 'all' and scope not in PROOF:
        raise ApiError(422, 'invalid_scope', '请选择证明步骤的复核状态。')
    counts = {key: 0 for key in PROOF}
    visible = []
    for number, row in enumerate(rows, 1):
        counts[row['state']] += 1
        if scope == 'all' or row['state'] == scope:
            visible.append((number, row))
    return dict(steps=visible, scope=scope, counts=counts, total=len(rows))


def page_data(conn, room, actor, panel, item=None, scope='all', meeting_id=None):
    from site_app.campus_spaces import missing

    rid = room['id']
    members = people(conn, rid, actor) if panel == 'tasks' else {}
    from site_app.space_schedule import VISIBLE
    rows = conn.execute("""SELECT w.*,u.closed,u.nickname AS creator,a.handle,a.nickname AS assigned,
        t.meeting AS meeting_id FROM room_work w JOIN users u ON u.forum_user_id=w.author
        LEFT JOIN users a ON a.forum_user_id=w.assignee
        LEFT JOIN meeting_tasks t ON t.item=w.id AND t.room=w.room
        WHERE w.room=:room AND w.panel=:panel AND (:item IS NULL OR w.id=:item)
        AND (:meeting IS NULL OR t.meeting=:meeting)
        AND (t.meeting IS NULL OR t.meeting IN (SELECT m.id""" + VISIBLE + ")) ORDER BY w.id",
        dict(room=rid,actor=actor,panel=panel,item=item,meeting=meeting_id)).fetchall()
    base = dict(people=list(members.values()), actor=actor, event=EVENT,
                states=TASK if panel == 'tasks' else PROOF, stamp=work_version(conn, rid, panel))
    if panel == 'tasks' and item is None:
        return dict(**base, **task_data(rows, actor, scope))
    if item is not None and (not rows or str(rows[0]['id']) != item):
        missing()
    logs = defaultdict(list)
    for row in conn.execute("""SELECT l.*,u.closed,u.nickname FROM room_work_log l
        JOIN room_work w ON l.item=w.id JOIN users u ON l.actor=u.forum_user_id
        WHERE w.room=? AND w.panel=? AND (? IS NULL OR w.id=?) AND NOT EXISTS (SELECT 1 FROM blocks b WHERE
         (b.blocker_id=l.actor AND b.blocked_id=?) OR (b.blocker_id=? AND b.blocked_id=l.actor))
        ORDER BY l.id DESC""", (rid, panel, item, item, actor, actor)):
        logs[row['item']].append(row)
    if item is not None:
        step = rows[0]
        events = logs[step['id']]
        if panel == 'proof':
            base.update(proof_review(conn, step, events))
        return dict(**base, detail=step, events=events)
    return dict(**base, logs=logs, **proof_list(rows, scope))


def work_target(request):
    for key, panel in (('task_id', 'tasks'), ('step_id', 'proof')):
        if key in request.path_params:
            return panel, request.path_params[key]
    return request.url.path.rsplit('/', 1)[1], None


def install(app):
    from site_app.campus_spaces import ROOT, member, missing, render, room_for

    space_board.install(app)

    @app.get(ROOT+'/{rid}/tasks')
    @app.get(ROOT+'/{rid}/tasks/{task_id}')
    @app.get(ROOT+'/{rid}/proof')
    @app.get(ROOT+'/{rid}/proof/{step_id}/review')
    @app.get(ROOT+'/{rid}/board')
    @app.get(ROOT+'/{rid}/board/collaborate')
    def workroom(request: Request, rid: str):
        panel, item_id = work_target(request)
        collaborate = panel == 'collaborate'
        if collaborate:
            panel = 'board'
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            data = dict(collaborate=collaborate) if panel == 'board' else page_data(
                conn, room, actor, panel, item_id, request.query_params.get('scope', 'all'))
        return render(request, dict(**data, room=room, panels=PANELS, panel=panel, csrf=user['csrf'],
                                    local_time=local_time), template='space_workroom.html')

    @app.post(ROOT+'/{rid}/tasks')
    @app.post(ROOT+'/{rid}/tasks/{task_id}')
    @app.post(ROOT+'/{rid}/proof')
    @app.post(ROOT+'/{rid}/proof/{step_id}/review')
    async def write(request: Request, rid: str):
        panel, item_id = work_target(request)
        data = await _body(request)
        try:
            with _db(request) as conn:
                def work():
                    user = member(conn, request)
                    _check_staff_csrf(user, data)
                    actor = user['forum_user_id']
                    room = room_for(conn, actor, rid)
                    _require_posting_allowed(conn, user)
                    if item_id is not None and (data.get('action') == 'create' or
                                                str(data.get('item')) != item_id or
                                                not re.fullmatch(r'[1-9][0-9]*', item_id)):
                        missing()
                    return user['handle'], change(conn, room, actor, panel, data)
                handle, item = _run(conn, work)
        except ApiError as exc:
            if request.headers.get('X-Work-Form') == '1':
                return JSONResponse(dict(message=exc.message), status_code=exc.status,
                                    headers={'Cache-Control': 'private, no-store'})
            return _private_error(request, exc)
        dest = ROOT+'/'+rid+'/'+panel
        if item_id is not None:
            dest += '/'+str(item) + ('/review' if panel == 'proof' else '')
        else:
            scope = request.query_params.get('scope')
            if panel == 'tasks' and scope in ('mine', 'open', *TASK) and data.get('action') != 'create':
                dest += '?scope='+scope
            dest += '#item-'+str(item)
        if request.headers.get('X-Work-Form') == '1':
            return JSONResponse(dict(handle=handle, href=dest), headers={'Cache-Control': 'private, no-store'})
        return RedirectResponse(dest, status_code=303)
