"""Revision snapshots and per-membership private drafts for campus notebooks."""
import re
from difflib import SequenceMatcher
from os.path import commonprefix
from secrets import token_hex

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from site_app.campus_inbox import local_time
from site_app.campus_notes import preview
from site_app.errors import ApiError
from site_app.textutil import parse_blocks
from site_app.trial_editions import current
from site_app.writes import _body, _check_staff_csrf, _db, _now, _run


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


def versions(conn, room, actor, before=0, *, limit=21):
    rows = conn.execute("""SELECT v.revision,v.created,CASE WHEN u.closed=0 AND NOT EXISTS (
            SELECT 1 FROM blocks b WHERE (b.blocker_id=? AND b.blocked_id=v.author)
              OR (b.blocker_id=v.author AND b.blocked_id=?)) THEN u.nickname END AS name
        FROM room_note_versions v LEFT JOIN users u ON u.forum_user_id=v.author
        WHERE v.room=? AND v.revision<? ORDER BY v.revision DESC LIMIT ?""",
        (actor, actor, room['id'], before or 2**63-1, limit)).fetchall()
    if not rows and room['revision'] and not before:
        rows = [dict(revision=room['revision'],created=None,name=None)]
    return rows


def revision_body(conn, room, number):
    from site_app.campus_spaces import missing

    if number == room['revision']:
        return room['note']
    row = conn.execute('SELECT body FROM room_note_versions WHERE room=? AND revision=?',
                       (room['id'], number)).fetchone()
    if not row:
        missing()
    return row[0]


def differences(left, right):
    """Keep each source intact. Only refine small changed regions character by character."""
    old, new = [], []
    removed = added = 0

    def append(tag, a, b):
        nonlocal removed, added
        changed = tag != 'equal'
        if a:
            old.append((changed, a))
            if changed:
                removed += len(a)
        if b:
            new.append((changed, b))
            if changed:
                added += len(b)

    a, b = left.splitlines(True), right.splitlines(True)
    for tag, i, j, k, end in SequenceMatcher(None, a, b).get_opcodes():
        x, y = ''.join(a[i:j]), ''.join(b[k:end])
        if tag != 'replace':
            append(tag, x, y)
        elif max(len(x), len(y)) <= 1024:
            for kind, p, q, r, s in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
                append(kind, x[p:q], y[r:s])
        else:
            # Bound the work on long repetitive lines while preserving unchanged ends.
            prefix = commonprefix((x, y))
            x, y = x[len(prefix):], y[len(prefix):]
            suffix = commonprefix((x[::-1], y[::-1]))[::-1]
            append('equal', prefix, prefix)
            append(tag, x.removesuffix(suffix), y.removesuffix(suffix))
            append('equal', suffix, suffix)
    return dict(old=old, new=new, removed=removed, added=added)


def display_diff(left, right):
    result = differences(left, right)
    if '$$' not in left or '$$' not in right:
        return result

    # A literal delimiter in code or prose makes the mapping ambiguous. Keep the source then.
    def formulas(body):
        values = [item['text'] for item in parse_blocks(body) if item['type'] == 'formula']
        return set(values) if body.count('$$') == 2 * len(values) else set()

    shared = formulas(left) & formulas(right)
    if not shared:
        return result
    numbers = {}

    def compact(spans):
        for changed, part in spans:
            if changed or '$$' not in part:
                yield changed, part
                continue
            for i, piece in enumerate(re.split(r'(\$\$[^$]+\$\$)', part)):
                if i % 2 and piece[2:-2].strip() in shared:
                    value = piece[2:-2].strip()
                    yield False, numbers.setdefault(value, len(numbers) + 1)
                elif piece:
                    yield False, piece

    for side in ('old', 'new'):
        result[side] = list(compact(result[side]))
    result['common'] = list(numbers)
    return result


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
    from site_app.campus_spaces import ROOT, member, missing, render, room_for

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
            body = revision_body(conn, room, selected)
            rows = versions(conn, room, actor, before)
            if version and not before and rows and version < rows[min(len(rows), 20)-1]['revision']:
                rows = versions(conn, room, actor, version + 1)
        context = dict(room=room, selected=selected, snapshots=rows[:20],
                       cursor=rows[19]['revision'] if len(rows) > 20 else None,
                       historical=preview(body), present=preview(room['note']) if selected != room['revision'] else None,
                       local_time=local_time, csrf=user['csrf'])
        return render(request, context, template='space_history.html')

    @app.get(ROOT+'/{rid}/compare')
    def compare(request: Request, rid: str, left: int | None = None, right: int | None = None):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            rows = versions(conn, room, actor, limit=-1)
            options = {row['revision']: row for row in rows}
            if any(n is not None and n not in options for n in (left, right)):
                missing()
            context = dict(room=room, snapshots=rows, csrf=user['csrf'], local_time=local_time)
            if len(rows) > 1:
                right = right or room['revision']
                left = left or next((n for n in options if n < right), room['revision'])
                a = revision_body(conn, room, left)
                b = revision_body(conn, room, right)
                context.update(left=options[left], right=options[right])
        if len(rows) > 1:
            context.update(display_diff(a, b))
        return render(request, context, template='space_compare.html')
