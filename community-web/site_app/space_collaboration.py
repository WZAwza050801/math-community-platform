"""Revision snapshots and per-membership private drafts for campus notebooks."""
from secrets import token_hex

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from site_app.campus_inbox import local_time
from site_app.campus_notes import preview
from site_app.errors import ApiError
from site_app.trial_editions import current
from site_app.writes import _body, _check_staff_csrf, _db, _html, _now, _run


SCHEMA = """
CREATE TABLE IF NOT EXISTS room_note_versions (
    room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL, body TEXT NOT NULL,
    author TEXT REFERENCES users(forum_user_id) ON DELETE SET NULL, created TEXT,
    PRIMARY KEY(room,revision)
);
CREATE TABLE IF NOT EXISTS room_private_drafts (
    room TEXT NOT NULL, actor TEXT NOT NULL, token TEXT NOT NULL,
    base INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY(room,actor),
    FOREIGN KEY(room,actor) REFERENCES research_people(room,actor) ON DELETE CASCADE
);
"""


def personal(conn, rid, actor):
    return conn.execute('SELECT token,base,body FROM room_private_drafts WHERE room=? AND actor=?',
                        (rid, actor)).fetchone()


def save_note(conn, room, actor, data):
    """Part of the same immediate transaction as the shared note and activity entry."""
    from site_app.campus_spaces import missing, text

    rid, revision = room['id'], room['revision']
    restore = data.get('action') == 'restore'
    if not restore:
        body = text(data, 'body', 16000)
    if str(data.get('revision')) != str(revision):
        code = 'restore_changed' if restore else 'note_changed'
        raise ApiError(409, code, '笔记已经更新，请对照最新内容后再保存。')
    if restore:
        row = conn.execute('SELECT revision,body FROM room_note_versions WHERE room=? AND revision=? AND revision<?',
                           (rid, str(data.get('version', '')), revision)).fetchone()
        if not row:
            missing()
        body = row['body']
        event = f"已将第 {row['revision']} 版恢复为第 {revision+1} 版"
    else:
        event = f'已保存第 {revision+1} 版共享笔记'
        # Never clear a draft updated by another tab or belonging to a different member.
        conn.execute('DELETE FROM room_private_drafts WHERE room=? AND actor=? AND token=?',
                     (rid, actor, str(data.get('draftKey', ''))))
    if revision:
        # An existing workspace may have a current note but no snapshots yet.
        conn.execute('INSERT OR IGNORE INTO room_note_versions(room,revision,body) VALUES(?,?,?)',
                     (rid, revision, room['note']))
    conn.execute('INSERT INTO room_note_versions VALUES(?,?,?,?,?)', (rid, revision+1, body, actor, _now()))
    conn.execute('UPDATE research_rooms SET note=?,revision=revision+1 WHERE id=?', (body, rid))
    return event


def draft_change(conn, request, rid, data):
    from site_app.campus_spaces import member, room_for

    user = member(conn, request)
    _check_staff_csrf(user, data)
    actor = user['forum_user_id']
    room = room_for(conn, actor, rid)
    current = personal(conn, rid, actor)
    if data.get('draftKey', '') != (current['token'] if current else ''):
        raise ApiError(409, 'draft_changed', '另一窗口已更新草稿，请先复制当前文字。')
    if data.get('action') == 'discard':
        conn.execute('DELETE FROM room_private_drafts WHERE room=? AND actor=?', (rid, actor))
        return ''
    base, body = str(data.get('base', '')), data.get('body')
    if (data.get('action') != 'draft' or not isinstance(body, str) or len(body) > 16000
            or not base.isascii() or not base.isdecimal() or len(base) > 18 or int(base) > room['revision']):
        raise ApiError(422, 'invalid_field', '请检查草稿内容与版本。')
    key = token_hex(12)
    conn.execute('INSERT OR REPLACE INTO room_private_drafts VALUES(?,?,?,?,?)',
                 (rid, actor, key, int(base), body))
    return key


def versions(conn, room, actor, before=0):
    rows = conn.execute("""SELECT v.revision,v.created,CASE WHEN u.closed=0 AND NOT EXISTS (
            SELECT 1 FROM blocks b WHERE (b.blocker_id=? AND b.blocked_id=v.author)
              OR (b.blocker_id=v.author AND b.blocked_id=?)) THEN u.nickname END AS name
        FROM room_note_versions v LEFT JOIN users u ON u.forum_user_id=v.author
        WHERE v.room=? AND v.revision<? ORDER BY v.revision DESC LIMIT 21""",
        (actor, actor, room['id'], before or 2**63-1)).fetchall()
    if not rows and room['revision'] and not before:
        rows = [dict(revision=room['revision'],created=None,name=None)]
    return rows


def notebook(request, rid, *, editing=False, conflict=None, message=None):
    from site_app.campus_spaces import member, render, room_for

    with _db(request) as conn:
        conn.execute('BEGIN')
        user = member(conn, request)
        actor = user['forum_user_id']
        room = room_for(conn, actor, rid)
        edition = current(conn, room['uid'])
        recent = versions(conn, room, actor)[:6]
        draft = personal(conn, rid, actor) if editing else None
    source = draft['body'] if draft else room['note']
    # Preserve a concurrent tab's draft separately from a rejected submission.
    rejected = None
    if conflict:
        if draft and conflict.get('draftKey', '') != draft['token']:
            rejected = conflict['body']
        else:
            source = conflict['body']
    data = dict(room=room, edition=edition, snapshots=recent, local_time=local_time,
                editing=editing, rendered=preview(room['note']), message=message,
                privateDraft=draft, rejected=rejected, conflict=bool(conflict))
    if editing:
        data.update(csrf=user['csrf'], source=source,
                    initial_preview=preview(source) if source != room['note'] else data['rendered'])
    return render(request, data, 409 if conflict else 200, template='space_notebook.html')


def install(app):
    from site_app.campus_spaces import ROOT, member, missing, room_for

    @app.get(ROOT+'/{rid}/note')
    def shared_note(request: Request, rid: str):
        return notebook(request, rid)

    @app.get(ROOT+'/{rid}/note/edit')
    def edit_note(request: Request, rid: str):
        return notebook(request, rid, editing=True)

    @app.post(ROOT+'/{rid}/note/preview')
    async def preview_note(request: Request, rid: str):
        data = await _body(request)
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            _check_staff_csrf(user, data)
            room_for(conn, user['forum_user_id'], rid)
        body = data.get('body')
        if not isinstance(body, str) or len(body) > 16000:
            raise ApiError(422, 'invalid_field', '笔记不能超过 16000 字。')
        return JSONResponse({'html': preview(body)}, headers={'Cache-Control': 'private, no-store'})

    @app.get(ROOT+'/{rid}/note/export')
    def export_note(request: Request, rid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            room = room_for(conn, user['forum_user_id'], rid)
            if not room['note']:
                missing()
        return Response(room['note'], media_type='text/markdown; charset=utf-8', headers={
            'Content-Disposition': f'attachment; filename="shared-note-v{room["revision"]}.md"',
            'Cache-Control': 'private, no-store',
        })

    @app.post(ROOT+'/{rid}/draft')
    async def draft(request: Request, rid: str):
        data = await _body(request)
        with _db(request) as conn:
            key = _run(conn, lambda: draft_change(conn, request, rid, data))
        return JSONResponse({'key': key}, headers={'Cache-Control': 'private, no-store'})

    @app.get(ROOT+'/{rid}/history')
    def history(request: Request, rid: str, version: int = 0, before: int = 0):
        if not (0 <= version < 2**63 and 0 <= before < 2**63):
            missing()
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            selected = version or room['revision']
            body = room['note']
            if selected != room['revision']:
                old = conn.execute('SELECT body FROM room_note_versions WHERE room=? AND revision=?',
                                   (rid,selected)).fetchone()
                if not old:
                    missing()
                body = old[0]
            rows = versions(conn, room, actor, before)
        context = dict(room=room, selected=selected, snapshots=rows[:20],
                       cursor=rows[19]['revision'] if len(rows)>20 else None,
                       historical=preview(body), present=preview(room['note']),
                       local_time=local_time, csrf=user['csrf'])
        return _html(request, 'space_history.html', context)
