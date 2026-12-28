"""Private chat, collaborative editing and board history for joined campus members."""
from hashlib import sha256
import re

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from site_app import space_board_history as history, space_document as document
from site_app.campus_inbox import local_time, question_card
from site_app.campus_live import read_image
from site_app.campus_spaces import ROOT, member, missing, render, room_for
from site_app.errors import ApiError
from site_app.space_board import HEADERS
from site_app.space_workroom import mentions, people
from site_app.writes import _body, _check_staff_csrf, _db, _now, _require_posting_allowed, _run

SCHEMA = document.SCHEMA + history.SCHEMA + """
CREATE TABLE IF NOT EXISTS room_chat (
  id INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
  actor TEXT NOT NULL REFERENCES users(forum_user_id), body TEXT NOT NULL, reply INTEGER,
  created TEXT NOT NULL, client_key TEXT NOT NULL, png BLOB, UNIQUE(room,actor,client_key)
);
CREATE INDEX IF NOT EXISTS chat_room_id ON room_chat(room,id);
CREATE TABLE IF NOT EXISTS room_chat_reads (
  room TEXT NOT NULL, actor TEXT NOT NULL, through INTEGER NOT NULL, PRIMARY KEY(room,actor),
  FOREIGN KEY(room,actor) REFERENCES research_people(room,actor) ON DELETE CASCADE
);
"""
VISIBLE = """ FROM room_chat c JOIN users u ON u.forum_user_id=c.actor WHERE c.room=?
             AND NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.blocker_id=c.actor AND b.blocked_id=?)
                OR (b.blocked_id=c.actor AND b.blocker_id=?))"""
FIELDS = """SELECT c.id,c.body,c.reply,c.created,c.png IS NOT NULL AS image, c.actor,
            CASE WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS name,
            CASE WHEN u.closed THEN '' ELSE u.handle END AS handle"""
CHAT = ROOT+'/{rid}/chat/messages'
DOC = ROOT+'/{rid}/document/state'
HISTORY = ROOT+'/{rid}/board/history/state'


def unread(conn, rid, actor):
    return conn.execute('SELECT count(*)'+VISIBLE+""" AND c.actor<>? AND c.id>coalesce(
        (SELECT through FROM room_chat_reads WHERE room=? AND actor=?),0)""",
        (rid, actor, actor, actor, rid, actor)).fetchone()[0]


def one(conn, rid, actor, number):
    return conn.execute(FIELDS+VISIBLE+' AND c.id=?', (rid, actor, actor, number)).fetchone()


def chat_page(conn, rid, actor, before, known):
    if not 0 <= before < 2**63:
        missing()
    # Do not repeatedly transfer message bodies, quoted text or images to idle tabs.
    latest = conn.execute('SELECT c.id,u.closed'+VISIBLE+' ORDER BY c.id DESC LIMIT 61', (rid,actor,actor))
    stamp = sha256(','.join(f"{r[0]}.{r[1]}" for r in latest).encode()).hexdigest()[:24]
    if not before and known == stamp:
        return dict(unchanged=True)
    rows = conn.execute(FIELDS + VISIBLE + ' AND c.id<? ORDER BY c.id DESC LIMIT 61',
                        (rid, actor, actor, before or 2**63-1)).fetchall()
    return dict(messages=messages_for(conn, rid, actor, reversed(rows[:60])), more=len(rows)>60, stamp=stamp)


def messages_for(conn, rid, actor, rows):
    messages = []
    for row in rows:
        parent = one(conn, rid, actor, row['reply']) if row['reply'] else None
        quote = (parent['name']+' · '+(parent['body'][:120] or '[图片]')) if parent else ''
        messages.append(dict(id=row['id'], name=row['name'], handle=row['handle'], body=row['body'],
                             when=local_time(row['created']), mine=row['actor']==actor,
                             image=bool(row['image']), quote=quote))
    return messages


def chat_history(conn, rid, actor, query, scope, sender, before, after):
    if (scope not in ('all', 'mine', 'images') or len(query) > 100 or len(sender) > 32
            or not 0 <= before < 2**63 or not 0 <= after < 2**63 or (before and after)):
        raise ApiError(422, 'invalid', '请检查聊天记录的搜索条件。')
    sql = FIELDS + VISIBLE
    params = [rid, actor, actor]
    if query:
        sql += """ AND (instr(lower(c.body),lower(?)) OR (u.closed=0 AND
                  (instr(lower(u.nickname),lower(?)) OR instr('@'||lower(u.handle),lower(?)))))"""
        params.extend([query] * 3)
    if sender:
        sql += ' AND u.closed=0 AND u.handle=?'
        params.append(sender)
    if scope == 'mine':
        sql += ' AND c.actor=?'
        params.append(actor)
    if scope == 'images':
        sql += ' AND c.png IS NOT NULL'
    if before or after:
        sql += ' AND c.id<?' if before else ' AND c.id>?'
        params.append(before or after)
    order = 'ASC' if after else 'DESC'
    rows = conn.execute(sql+' ORDER BY c.id '+order+' LIMIT 26', params).fetchall()
    batch = rows[:25]
    if after:
        batch.reverse()
    older = batch[-1]['id'] if batch and (after or len(rows)>25) else None
    newer = batch[0]['id'] if batch and (before or (after and len(rows)>25)) else None
    return dict(records=messages_for(conn, rid, actor, batch), older=older, newer=newer,
                filters=dict(q=query, scope=scope, sender=sender))


def number(value):
    if not re.fullmatch('[1-9][0-9]{0,17}', str(value)):
        missing()
    return int(value)


def chat_write(conn, user, rid, data, image):
    actor = user['forum_user_id']
    if data.get('action') == 'read':
        through = number(data.get('through'))
        if not one(conn, rid, actor, through):
            missing()
        conn.execute("""INSERT INTO room_chat_reads VALUES(?,?,?) ON CONFLICT(room,actor) DO UPDATE
                        SET through=max(through,excluded.through)""", (rid, actor, through))
        return {}
    _require_posting_allowed(conn, user)
    key = str(data.get('key', ''))
    body = data.get('body', '')
    if (not isinstance(body, str) or (not body.strip() and not image) or len(body)>2000
            or not re.fullmatch('[a-f0-9]{32}', key)):
        raise ApiError(422, 'invalid', '请发送图片或输入不超过 2000 字的消息。')
    reply = number(data['reply']) if data.get('reply') else None
    if reply and not one(conn, rid, actor, reply):
        missing()
    old = conn.execute('SELECT * FROM room_chat WHERE room=? AND actor=? AND client_key=?',
                       (rid, actor, key)).fetchone()
    if old:
        if (old['body'],old['reply'],old['png']) != (body.strip(), reply, image):
            raise ApiError(409, 'conflict', '消息已发出，请核对群聊记录。')
        return dict(id=old['id'])
    mid = conn.execute('INSERT INTO room_chat(room,actor,body,reply,created,client_key,png) VALUES(?,?,?,?,?,?,?)',
                       (rid, actor, body.strip(), reply, _now(), key, image)).lastrowid
    mentions(conn, rid, actor, 'chat', mid, body)
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (_now(), rid))
    return dict(id=mid)


def access(conn, request, rid):
    user = member(conn, request)
    return user, room_for(conn, user['forum_user_id'], rid)


def install(app):
    app.state.room_cursors = {}

    @app.get(ROOT+'/{rid}/chat')
    @app.get(ROOT+'/{rid}/chat/history')
    def chat(request: Request, rid: str, q: str = '', scope: str = 'all', sender: str = '',
             before: int = 0, after: int = 0):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            actor = user['forum_user_id']
            archive = request.url.path.endswith('/history')
            data = dict(room=room, archive=archive, csrf=user['csrf'],
                        participants=people(conn, rid, actor), question_info=question_card(conn, room['uid']))
            if archive:
                data.update(chat_history(conn, rid, actor, q.strip(), scope, sender, before, after))
        return render(request, data, template='space_chat.html')

    @app.get(ROOT+'/{rid}/document')
    @app.get(ROOT+'/{rid}/document/read')
    def live_document(request: Request, rid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            reading = request.url.path.endswith('/read')
            data = dict(room=room, reading=reading, csrf=user['csrf'], question_info=question_card(conn, room['uid']))
            if reading:
                data.update(document.reader(conn, request, room, user['forum_user_id']))
        return render(request, data, template='space_document.html')

    @app.get(ROOT+'/{rid}/document/read/state')
    def read_document(request: Request, rid: str, known: str = ''):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            packet = document.reader(conn, request, room, user['forum_user_id'], known)
        return JSONResponse(dict(handle=user['handle'], **packet), headers=HEADERS)

    @app.get(ROOT+'/{rid}/document/export')
    def export_document(request: Request, rid: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            _, room = access(conn, request, rid)
            doc = document.state(conn, room)
            if not doc['body'].strip():
                missing()
        return Response(doc['body'], media_type='text/markdown', headers={
            **HEADERS, 'Content-Disposition': 'attachment; filename="Mathesis-document.md"'})

    @app.get(ROOT+'/{rid}/board/history')
    @app.get(ROOT+'/{rid}/board/replay')
    def board_history(request: Request, rid: str, at: int = 0):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            if at:
                history.check(conn, rid, at)
            data = dict(room=room, owner=room['owner']==user['forum_user_id'], csrf=user['csrf'],
                        replay=request.url.path.endswith('/replay'), at=at)
        return render(request, data, template='space_realtime.html')

    @app.get(CHAT+'/{mid}/image')
    def photo(request: Request, rid: str, mid: int):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, _ = access(conn, request, rid)
            row = one(conn, rid, user['forum_user_id'], number(mid))
            if not row or not row['image']:
                missing()
            blob = conn.execute('SELECT png FROM room_chat WHERE id=?', (mid,)).fetchone()[0]
        return Response(blob, media_type='image/png', headers=HEADERS)

    @app.get(CHAT)
    @app.get(DOC)
    @app.get(HISTORY)
    def read(request: Request, rid: str, before: int = 0, at: int = 0, known: str = '', after: int | None = None):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user, room = access(conn, request, rid)
            if request.url.path.endswith('/messages'):
                packet = chat_page(conn, rid, user['forum_user_id'], before, known)
            elif request.url.path.endswith('/document/state'):
                doc = document.state(conn, room)
                packet = dict(body=doc['body'], **document.summary(room, doc))
            else:
                packet = history.page(conn, room, at, after)
        return JSONResponse(dict(handle=user['handle'], **packet), headers=HEADERS)

    @app.post(CHAT)
    @app.post(DOC)
    @app.post(HISTORY)
    async def write(request: Request, rid: str):
        try:
            return await submit(request, rid)
        except ApiError as exc:
            return JSONResponse({'message': exc.message, 'code': exc.code}, status_code=exc.status, headers=HEADERS)

    async def submit(request, rid):
        data = await _body(request)
        image = None
        if request.url.path.endswith('/messages') and data.get('image'):
            with _db(request) as conn:
                user, _ = access(conn, request, rid)
                _check_staff_csrf(user, data)
            image = await read_image(data['image'])
        with _db(request) as conn:
            def work():
                user, room = access(conn, request, rid)
                _check_staff_csrf(user, data)
                if request.url.path.endswith('/messages'):
                    packet = chat_write(conn, user, rid, data, image)
                elif request.url.path.endswith('/document/state'):
                    packet = document.sync(conn, request, user, room, data)
                else:
                    _require_posting_allowed(conn, user)
                    packet = history.edit(conn, room, user, data)
                return dict(handle=user['handle'], **packet)

            if request.url.path.endswith('/document/state') and not data.get('changes') and not data.get('action'):
                conn.execute('BEGIN')
                result = work()
            else:
                result = _run(conn, work)
        return JSONResponse(result, headers=HEADERS)
