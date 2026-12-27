"""Revisioned meeting minutes and a meeting-specific view of room tasks."""
from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from site_app import space_workroom as work
from site_app.campus_inbox import local_time, question_card
from site_app.campus_notes import preview
from site_app.campus_spaces import ROOT, member, missing, render, room_for
from site_app.errors import ApiError
from site_app.space_board import HEADERS
from site_app.space_schedule import DETAIL, describe, lookup, now
from site_app.writes import (_body, _check_staff_csrf, _db, _now, _private_error,
                             _require_posting_allowed, _run)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meeting_minutes (
    room TEXT NOT NULL, meeting TEXT NOT NULL, revision INTEGER NOT NULL,
    actor TEXT NOT NULL REFERENCES users(forum_user_id), body TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(meeting,revision),
    FOREIGN KEY(room,meeting) REFERENCES room_meetings(room,id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS meeting_tasks (
    item INTEGER PRIMARY KEY REFERENCES room_work(id) ON DELETE CASCADE,
    room TEXT NOT NULL, meeting TEXT NOT NULL,
    FOREIGN KEY(room,meeting) REFERENCES room_meetings(room,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS meeting_tasks_by_meeting ON meeting_tasks(room,meeting);
"""
MINUTES = DETAIL+'/minutes'
TODOS = DETAIL+'/todos'


def access(conn, request, rid, mid):
    user = member(conn,request)
    actor = user['forum_user_id']
    room = room_for(conn,actor,rid)
    meeting = describe(lookup(conn,rid,actor,mid),now())
    return user, room, meeting


def latest(conn, mid):
    return conn.execute('SELECT coalesce(max(revision),0) FROM meeting_minutes WHERE meeting=?',
                        (mid,)).fetchone()[0]


def content(conn, mid, revision):
    if not 1 <= revision < 2**63:
        missing()
    row = conn.execute("""SELECT v.body,v.created,v.revision,
        CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS editor
        FROM meeting_minutes v JOIN users u ON u.forum_user_id=v.actor
        WHERE v.meeting=? AND v.revision=?""",(mid,revision)).fetchone()
    if not row:
        missing()
    return row


def save(conn, room, meeting, actor, data):
    mid = meeting['id']
    version = latest(conn,mid)
    if meeting['cancelled']:
        raise ApiError(409,'cancelled','会议已取消，纪要仅供查阅。')
    if str(data.get('revision')) != str(version):
        raise ApiError(409,'stale','纪要已有新版本。当前文字已保留，请打开最新版对照后再编辑。')
    body = data.get('body')
    if not isinstance(body,str) or not body.strip() or len(body)>16000:
        raise ApiError(422,'body','请填写 1 至 16000 字的会议纪要。')
    body = body.replace('\r\n','\n')
    if version and content(conn,mid,version)['body'] == body:
        return
    stamp = _now()
    conn.execute("""INSERT INTO meeting_minutes(room,meeting,revision,actor,body,created)
                    VALUES(?,?,?,?,?,?)""",(room['id'],mid,version+1,actor,body,stamp))
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?',(stamp,room['id']))


def change_task(conn, room, meeting, actor, data):
    rid,mid = room['id'],meeting['id']
    creating = data.get('action') == 'create'
    if creating:
        if meeting['cancelled']:
            raise ApiError(409,'cancelled','会议已取消，不能新增会议待办。')
        if conn.execute("""SELECT 1 FROM meeting_tasks t JOIN room_work w ON w.id=t.item
                WHERE t.room=? AND t.meeting=? AND w.state<>'done' AND w.body=?""",
                (rid,mid,str(data.get('body','')).strip())).fetchone():
            raise ApiError(409,'duplicate','本次会议已有相同的未完成待办。')
    elif data.get('action') not in ('claim','status') or not conn.execute(
            'SELECT 1 FROM meeting_tasks WHERE room=? AND meeting=? AND item=?',
            (rid,mid,str(data.get('item','')))).fetchone():
        missing()
    item = work.change(conn,room,actor,'tasks',data)
    if creating:
        conn.execute('INSERT INTO meeting_tasks(item,room,meeting) VALUES(?,?,?)',(item,rid,mid))
    return item


def install(app):
    @app.get(MINUTES)
    def minutes(request: Request, rid: str, mid: str, version: int = 0, edit: int = 0):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user,room,meeting = access(conn,request,rid,mid)
            head = latest(conn,mid)
            if edit not in (0,1) or edit and (meeting['cancelled'] or version):
                missing()
            selected = content(conn,mid,version or head) if version or head else None
            history = conn.execute("""SELECT v.revision,v.created,
                CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS editor
                FROM meeting_minutes v JOIN users u ON u.forum_user_id=v.actor
                WHERE v.meeting=? ORDER BY v.revision DESC""",(mid,)).fetchall()
            question = question_card(conn,room['uid'])
        data = dict(room=room,meeting=meeting,csrf=user['csrf'],head=head,selected=selected,
                    editing=edit,history=history,local_time=local_time,question_info=question,
                    rendered=preview(selected['body']) if selected and not edit else '')
        return render(request,data,template='space_minutes.html')

    @app.get(MINUTES+'/export')
    def export(request: Request, rid: str, mid: str, version: int = 0):
        with _db(request) as conn:
            conn.execute('BEGIN')
            access(conn,request,rid,mid)
            row = content(conn,mid,version or latest(conn,mid))
        name = f"minutes-{mid}-v{row['revision']}.md"
        return Response(row['body'],media_type='text/markdown; charset=utf-8',headers={
            **HEADERS,'Content-Disposition':f'attachment; filename="{name}"',
            'Content-Security-Policy':'sandbox','X-Content-Type-Options':'nosniff'})

    @app.get(TODOS)
    def todos(request: Request, rid: str, mid: str, scope: str = 'all'):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user,room,meeting = access(conn,request,rid,mid)
            data = work.page_data(conn,room,user['forum_user_id'],'tasks',scope=scope,meeting_id=mid)
            data['stamp'] += ':'+str(meeting['revision'])
        data.update(room=room,meeting_scope=meeting,panel='tasks',panels=work.PANELS,
                    csrf=user['csrf'],local_time=local_time)
        return render(request,data,template='space_workroom.html')

    @app.post(MINUTES)
    @app.post(TODOS)
    async def write(request: Request, rid: str, mid: str):
        tasks = request.url.path.endswith('/todos')
        ajax = request.headers.get('X-Work-Form' if tasks else 'X-Space-Entry')=='1'
        try:
            data = await _body(request)
            with _db(request) as conn:
                def apply():
                    user,room,meeting = access(conn,request,rid,mid)
                    _check_staff_csrf(user,data)
                    _require_posting_allowed(conn,user)
                    actor = user['forum_user_id']
                    key = (change_task if tasks else save)(conn,room,meeting,actor,data)
                    return user['handle'],key
                handle,item = _run(conn,apply)
        except ApiError as exc:
            if ajax:
                return JSONResponse(dict(message=exc.message),status_code=exc.status,headers=HEADERS)
            return _private_error(request,exc)
        dest = f'{ROOT}/{rid}/schedule/{mid}'
        if tasks:
            scope = request.query_params.get('scope')
            dest += '/todos'
            if scope in ('mine','open',*work.TASK) and data.get('action')!='create':
                dest += '?scope='+scope
            dest += '#item-'+str(item)
        else:
            dest += '/minutes'
        if ajax:
            return JSONResponse(dict(handle=handle,href=dest),headers=HEADERS)
        return RedirectResponse(dest,status_code=303,headers=HEADERS)
