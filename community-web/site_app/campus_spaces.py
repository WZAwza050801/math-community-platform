"""Invite-only workspaces for a visible trial question. Shared text stays outside public indexes."""
from secrets import token_hex

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app import space_collaboration, space_workroom
from site_app.campus_friends import contact, directory, friends, notify
from site_app.campus_inbox import local_time, shared_link
from site_app.campus_notes import preview
from site_app.errors import ApiError
from site_app.research_access_l184 import may_read_candidates
from site_app.trial_editions import current, installed
from site_app.writes import (_body, _check_staff_csrf, _db, _html, _now, _private_error,
                             _require_posting_allowed, _require_user, _require_verified, _run)

ROOT = '/account/spaces'
INVITATIONS = ROOT + '/invitations'
SCHEMA = """
CREATE TABLE IF NOT EXISTS research_rooms (
  id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
  uid TEXT NOT NULL, version INTEGER NOT NULL, title TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS research_people (
  room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
  actor TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
  joined INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(room,actor)
);
CREATE INDEX IF NOT EXISTS rooms_actor ON research_people(actor,room);
CREATE TABLE IF NOT EXISTS research_entries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
  author TEXT NOT NULL REFERENCES users(forum_user_id), kind TEXT NOT NULL,
  body TEXT NOT NULL, paper TEXT NOT NULL DEFAULT '', created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS entries_room ON research_entries(room,id);
CREATE TRIGGER IF NOT EXISTS room_block AFTER INSERT ON blocks BEGIN
  DELETE FROM research_people WHERE
    (actor=NEW.blocked_id AND room IN (SELECT id FROM research_rooms WHERE owner=NEW.blocker_id))
    OR (actor=NEW.blocker_id AND room IN (SELECT id FROM research_rooms WHERE owner=NEW.blocked_id));
END;
CREATE TRIGGER IF NOT EXISTS room_close AFTER UPDATE OF closed ON users WHEN NEW.closed=1 BEGIN
  DELETE FROM research_rooms WHERE owner=NEW.forum_user_id;
  DELETE FROM research_people WHERE actor=NEW.forum_user_id;
END;
CREATE TRIGGER IF NOT EXISTS room_cancel_invite AFTER DELETE ON campus_friends BEGIN
  DELETE FROM research_people WHERE joined=0 AND (
    (actor=OLD.sender AND room IN (SELECT id FROM research_rooms WHERE owner=OLD.recipient))
    OR (actor=OLD.recipient AND room IN (SELECT id FROM research_rooms WHERE owner=OLD.sender)));
END;
""" + space_collaboration.SCHEMA + space_workroom.SCHEMA
KINDS = {'discuss': '证明讨论', 'progress': '研究进展', 'paper': '分享论文', 'note': '笔记更新'}


def missing():
    raise ApiError(404, 'not_found', '研究空间或关联题目已不可用。')


def member(conn, request):
    user = _require_user(conn, request)
    _require_verified(user)
    if not may_read_candidates(conn, request):
        missing()
    return user


def room_for(conn, actor, rid, *, invitation=False):
    row = conn.execute("""SELECT r.* FROM research_rooms r JOIN research_people p ON p.room=r.id
                        WHERE r.id=? AND p.actor=? AND p.joined=?""", (rid, actor, int(not invitation))).fetchone()
    if not row or not current(conn, row['uid']):
        missing()
    return row


def text(data, field, limit):
    value = str(data.get(field, '')).strip()
    if not 1 <= len(value) <= limit:
        raise ApiError(422, 'invalid_field', f'请输入 1 至 {limit} 字。')
    return value


def create(conn, actor, data):
    uid = str(data.get('uid','')).strip()
    edition = current(conn, uid)
    if not edition:
        missing()
    rid = token_hex(12)
    conn.execute('INSERT INTO research_rooms(id,owner,uid,version,title,updated) VALUES(?,?,?,?,?,?)',
                 (rid, actor, uid, edition['version'], text(data,'title',72), _now()))
    conn.execute('INSERT INTO research_people VALUES(?,?,1)', (rid, actor))
    return ROOT + '/' + rid


def update(conn, request, user, rid, data, *, publishing=False):
    actor = user['forum_user_id']
    action = data.get('action')
    inviting = action in ('join', 'decline')
    room = room_for(conn, actor, rid, invitation=inviting)
    owner = room['owner']
    dest = ROOT + '/' + rid
    panel = data.get('panel')
    if action in ('invite', 'withdraw', 'remove', 'dissolve') and actor != owner:
        raise ApiError(403, 'forbidden', '仅创建人可管理成员和空间。')
    if inviting:
        if action == 'decline':
            conn.execute('DELETE FROM research_people WHERE room=? AND actor=?', (rid, actor))
            return INVITATIONS if panel == 'received' else ROOT
        if not friends(conn, owner, actor):
            missing()
        conn.execute('UPDATE research_people SET joined=1 WHERE room=? AND actor=?', (rid, actor))
    elif action == 'leave' and actor != owner:
        conn.execute('DELETE FROM research_people WHERE room=? AND actor=?', (rid, actor))
        return ROOT
    elif action == 'dissolve':
        conn.execute('DELETE FROM research_rooms WHERE id=?', (rid,))
        return ROOT
    elif action in ('invite', 'withdraw', 'remove'):
        peer = contact(conn, actor, data.get('handle', ''))
        if action == 'invite':
            if not friends(conn, actor, peer):
                raise ApiError(403, 'forbidden', '只能邀请已确认的好友。')
            if conn.execute('INSERT OR IGNORE INTO research_people VALUES(?,?,0)', (rid, peer)).rowcount:
                notify(conn, peer, 'room', '你收到了一份研究空间邀请。')
        else:
            # An invitation may have been accepted since the owner loaded the form.
            changed = conn.execute('DELETE FROM research_people WHERE room=? AND actor=? AND joined=?',
                                   (rid, peer, int(action == 'remove')))
            if not changed.rowcount:
                raise ApiError(409, 'membership_changed', '成员状态已变化，请刷新后确认。')
        if panel == 'sent':
            return INVITATIONS + '?scope=sent'
        if panel == 'members':
            return dest + '/members'
        if panel == 'pending':
            return dest + '/members?scope=pending'
        if panel == 'invite':
            return dest + '/invite'
    elif action in KINDS or action == 'restore':
        _require_posting_allowed(conn, user)
        paper = ''
        if action in ('note', 'restore'):
            body = space_collaboration.save_note(conn, room, actor, data)
            action = 'note'
        else:
            body = text(data, 'body', 3000)
        if action == 'paper':
            archive = getattr(request.app.state,'trial_research_archive',None)
            paper = str(data.get('paper',''))
            if not archive or not any(p['ref'] == paper for p in archive.papers(request)):
                missing()
        entry = conn.execute('INSERT INTO research_entries(room,author,kind,body,paper,created) VALUES(?,?,?,?,?,?)',
                             (rid,actor,action,body,paper,_now())).lastrowid
        if action != 'note':
            space_workroom.mentions(conn, rid, actor, 'activity' if publishing else 'discussion', entry, body)
        elif data.get('action') == 'note':
            space_workroom.mentions(conn, rid, actor, 'note', entry, data['body'], room['note'])
        conn.execute('UPDATE research_rooms SET updated=? WHERE id=?',(_now(),rid))
        if publishing:
            return dest + '/activity#entry-' + str(entry)
    else:
        raise ApiError(422,'invalid_field','请选择有效的操作。')
    return dest


# The timeline and its refresh indicator must use the same visibility rules.
VISIBLE = """ FROM research_entries e JOIN users u ON u.forum_user_id=e.author
              WHERE e.room=? AND NOT EXISTS (SELECT 1 FROM blocks b WHERE
              (b.blocker_id=? AND b.blocked_id=e.author) OR (b.blocker_id=e.author AND b.blocked_id=?))"""


def latest_visible(conn, rid, actor):
    return conn.execute('SELECT max(e.id)' + VISIBLE, (rid, actor, actor)).fetchone()[0] or 0


def roster(conn, room, actor):
    owner = room['owner'] == actor
    members = conn.execute("""SELECT u.handle,u.nickname,p.joined,p.actor FROM research_people p JOIN users u
        ON p.actor=u.forum_user_id WHERE p.room=? AND (p.joined=1 OR ?)
        ORDER BY p.actor=? DESC,p.joined DESC,u.nickname,u.handle""",
        (room['id'], owner, room['owner'])).fetchall()
    included = {m['handle'] for m in members}
    choices = [r for r in directory(conn, actor) if r['accepted'] and r['handle'] not in included] if owner else []
    return dict(room=room, owner=owner, members=members, choices=choices, edition=current(conn, room['uid']))


def invitations(conn, actor, scope):
    if scope not in ('received', 'sent'):
        raise ApiError(422, 'invalid_field', '请选择邀请方向。')
    # Before acceptance, expose only the invitation and the released question.
    pending = conn.execute("""SELECT r.id,r.title,r.uid,r.owner=? AS sent,u.handle,u.nickname
        FROM research_people p JOIN research_rooms r ON r.id=p.room
        JOIN users u ON u.forum_user_id=CASE WHEN r.owner=? THEN p.actor ELSE r.owner END
        WHERE p.joined=0 AND (p.actor=? OR r.owner=?) ORDER BY r.title,r.id,u.handle""", (actor,) * 4)
    groups = {'received': [], 'sent': []}
    titles = {}
    for row in pending:
        uid = row['uid']
        if uid not in titles:
            edition = current(conn, uid)
            titles[uid] = edition['title'] if edition else None
        if titles[uid] is not None:
            key = 'sent' if row['sent'] else 'received'
            groups[key].append(dict(row, question=titles[uid]))
    return dict(rows=groups[scope], received=len(groups['received']), sent=len(groups['sent']), panel=scope)


def paper_titles(request):
    archive = getattr(request.app.state, 'trial_research_archive', None)
    return {p['ref']: p['title'] for p in archive.papers(request)} if archive else {}


def timeline(conn, rid, actor, before, kind, entry=None):
    if (kind != 'all' and kind not in KINDS) or before < 0:
        raise ApiError(422, 'invalid_field', '请检查空间记录筛选条件。')
    sql = """SELECT e.*, CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS author_name""" + VISIBLE
    args = (rid, actor, actor)
    if entry is not None:
        if before or kind != 'all' or not 0 < entry < 2**63:
            missing()
        events = conn.execute(sql + ' AND e.id=?', (*args, entry)).fetchall()
        if not events:
            missing()
    else:
        events = conn.execute(sql + " AND e.id<? AND (?='all' OR e.kind=?) ORDER BY e.id DESC LIMIT 51",
                              (*args, min(before or 2**63-1, 2**63-1), kind, kind)).fetchall()
    return dict(events=[dict(e, share=shared_link(e['body'])) for e in events[:50]],
                older=events[49]['id'] if len(events)>50 else None,
                latest=latest_visible(conn, rid, actor), kind=kind, before=before,
                kinds=KINDS, local_time=local_time)


def detail(conn, request, user, rid, before, kind='all'):
    from site_app.space_realtime import unread
    actor = user['forum_user_id']
    room = room_for(conn, actor, rid)
    return dict(**roster(conn, room, actor), privateDraft=space_collaboration.personal(conn, rid, actor),
                **timeline(conn, rid, actor, before, kind), chatUnread=unread(conn, rid, actor),
                rendered=preview(room['note']),
                papers=paper_titles(request), csrf=user['csrf'])


def overview(conn, actor, uid, scope):
    if scope not in ('all', 'owned', 'joined', 'invited'):
        raise ApiError(422, 'invalid_field', '请选择有效的空间范围。')
    # Only offer editions that pass the same release checks as the question page.
    questions = {}
    releases = conn.execute('SELECT uid FROM trial_releases ORDER BY uid') if installed(conn) else ()
    for row in releases:
        edition = current(conn, row['uid'])
        if edition:
            questions[row['uid']] = edition['title']
    counts = dict(all=0, owned=0, joined=0, invited=0)
    rooms = []
    rows = conn.execute("""SELECT r.id,r.uid,r.title,u.nickname,p.joined,r.owner=p.actor AS owned,
                       CASE WHEN p.joined THEN r.updated END AS updated,
                       CASE WHEN p.joined THEN (SELECT count(*) FROM research_people m
                            WHERE m.room=r.id AND m.joined=1) END AS size
                       FROM research_people p JOIN research_rooms r ON r.id=p.room
                       JOIN users u ON u.forum_user_id=r.owner WHERE p.actor=?
                       ORDER BY p.joined, updated DESC,r.id""", (actor,))
    for row in rows:
        if row['uid'] not in questions:
            continue
        role = 'invited' if not row['joined'] else 'owned' if row['owned'] else 'joined'
        counts['all'] += 1
        counts[role] += 1
        if scope in ('all', role):
            rooms.append(dict(row, question=questions[row['uid']], when=local_time(row['updated'], True)))
    return dict(rooms=rooms, counts=counts, scope=scope, questions=questions,
                selected=uid if uid in questions else '', unavailable=bool(uid and uid not in questions))


def people_page(request, rid, panel):
    with _db(request) as conn:
        conn.execute('BEGIN')
        user = member(conn, request)
        actor = user['forum_user_id']
        room = room_for(conn, actor, rid)
        if panel != 'members' and room['owner'] != actor:
            raise ApiError(403, 'forbidden', '仅创建人可管理空间邀请。')
        data = roster(conn, room, actor)
    rows = data['choices'] if panel == 'invite' else [
        r for r in data['members'] if bool(r['joined']) == (panel == 'members')]
    return render(request, dict(**data, panel=panel, rows=rows, csrf=user['csrf']),
                  template='campus_space_people.html')


def render(request, data, status=200, template='campus_spaces.html'):
    response = _html(request, template, data, status)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def install(app):
    from site_app import space_files, space_realtime, space_schedule
    space_schedule.install(app)
    space_files.install(app)
    space_realtime.install(app)
    space_collaboration.install(app)
    space_workroom.install(app)
    @app.get(ROOT)
    def rooms(request: Request, uid: str = '', scope: str = 'all'):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            data = overview(conn, user['forum_user_id'], uid, scope)
        return render(request, dict(**data, csrf=user['csrf']))

    @app.get(INVITATIONS)
    def invitation_list(request: Request, scope: str = 'received'):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            data = invitations(conn, user['forum_user_id'], scope)
        return render(request, dict(**data, csrf=user['csrf']), template='campus_space_people.html')

    @app.get(ROOT+'/{rid}/members')
    def members(request: Request, rid: str, scope: str = 'members'):
        if scope not in ('members', 'pending'):
            raise ApiError(422, 'invalid_field', '请选择成员范围。')
        return people_page(request, rid, scope)

    @app.get(ROOT+'/{rid}/invite')
    def invite(request: Request, rid: str):
        return people_page(request, rid, 'invite')

    @app.get(ROOT+'/{rid}')
    def inside(request: Request, rid: str, before: int = 0, kind: str = 'all'):
        with _db(request) as conn:
            conn.execute('BEGIN')
            data = detail(conn, request, member(conn, request), rid, before, kind)
        return render(request, data)

    @app.get(ROOT+'/{rid}/activity')
    def activity(request: Request, rid: str, before: int = 0, kind: str = 'all', entry: int | None = None):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            data = timeline(conn, rid, actor, before, kind, entry)
            totals = dict(conn.execute('SELECT e.kind, count(*)' + VISIBLE + ' GROUP BY e.kind',
                                       (rid, actor, actor)))
            totals['all'] = sum(totals.values())
            authors = {p['actor'] for p in space_workroom.people(conn, rid, actor).values()}
            for event in data['events']:
                event['rendered'] = preview(event['body'])
                event['can_reply'] = event['author'] != actor and event['author'] in authors
            data.update(room=room, edition=current(conn, room['uid']), totals=totals,
                        entry=entry, papers=paper_titles(request))
        return render(request, data, template='space_activity.html')

    @app.get(ROOT+'/{rid}/compose')
    def compose(request: Request, rid: str, kind: str = 'discuss', reply: int | None = None):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            papers = paper_titles(request)
            if kind not in ('discuss', 'progress', 'paper') or (kind == 'paper' and not papers):
                raise ApiError(422, 'invalid_field', '请选择可用的记录类型。')
            members = [p for p in space_workroom.people(conn, rid, actor).values() if p['actor'] != actor]
            source = ''
            if reply is not None:
                origin = timeline(conn, rid, actor, 0, 'all', reply)['events'][0]
                author = next((p for p in members if p['actor'] == origin['author']), None)
                if not author:
                    missing()
                source = '@' + author['handle'] + ' '
            data = dict(room=room, edition=current(conn, room['uid']), csrf=user['csrf'], kind=kind,
                        papers=papers, members=members, source=source, reply=reply)
        return render(request, data, template='space_compose.html')

    @app.get(ROOT+'/{rid}/check')
    def check(request: Request, rid: str, panel: str = ''):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn,request)
            room = room_for(conn, user['forum_user_id'], rid)
            latest = latest_visible(conn, rid, user['forum_user_id'])
            result = dict(handle=user['handle'], revision=room['revision'], latest=latest)
            if panel == 'activity':
                result['total'] = conn.execute('SELECT count(*)' + VISIBLE,
                                               (rid, user['forum_user_id'], user['forum_user_id'])).fetchone()[0]
            if panel in ('tasks', 'proof'):
                result['stamp'] = space_workroom.work_version(conn, rid, panel)
        return JSONResponse(result,
                            headers={'Cache-Control':'private, no-store'})

    @app.post(ROOT)
    @app.post(ROOT+'/{rid}')
    @app.post(ROOT+'/{rid}/note/edit')
    @app.post(ROOT+'/{rid}/compose')
    async def edit(request: Request):
        data = await _body(request)
        rid = request.path_params.get('rid')
        editing = request.url.path.endswith('/note/edit')
        publishing = request.scope['route'].path.endswith('/compose')
        ajax = publishing and request.headers.get('X-Space-Entry') == '1'
        try:
            with _db(request) as conn:
                def work():
                    user = member(conn,request)
                    _check_staff_csrf(user,data)
                    if editing and data.get('action') != 'note':
                        raise ApiError(422, 'invalid_field', '请选择保存笔记。')
                    if publishing:
                        if data.get('action') not in ('discuss', 'progress', 'paper'):
                            raise ApiError(422, 'invalid_field', '请选择证明讨论、研究进展或分享论文。')
                        if not isinstance(data.get('body'), str):
                            raise ApiError(422, 'invalid_field', '请填写记录正文。')
                        if data['action'] == 'paper' and not data.get('paper'):
                            raise ApiError(422, 'invalid_field', '请选择要分享的论文。')
                    if rid:
                        return update(conn,request,user,rid,data,publishing=publishing)
                    _require_posting_allowed(conn,user)
                    return create(conn,user['forum_user_id'],data)
                target = _run(conn,work)
        except ApiError as exc:
            if ajax:
                return JSONResponse(dict(message=exc.message), status_code=exc.status,
                                    headers={'Cache-Control': 'private, no-store'})
            if exc.code != 'note_changed':
                return _private_error(request,exc)
            if editing:
                return space_collaboration.notebook(request, rid, editing=True, conflict=data, message=exc.message)
            with _db(request) as conn:
                conn.execute('BEGIN')
                context = detail(conn,request,member(conn,request),rid,0)
            return render(request, dict(**context, conflict=data['body'], message=exc.message), 409)
        if ajax:
            return JSONResponse(dict(href=target), headers={'Cache-Control': 'private, no-store'})
        if editing:
            target += '/note'
        return RedirectResponse(target,status_code=303)
