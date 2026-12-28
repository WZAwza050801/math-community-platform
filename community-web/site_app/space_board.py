"""Shared, append-only mathematical drawing operations with per-room sequence numbers."""
import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse

from site_app.errors import ApiError
from site_app.writes import _body, _check_staff_csrf, _db, _now, _require_posting_allowed, _run

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
    actor TEXT NOT NULL REFERENCES users(forum_user_id),
    client_key TEXT NOT NULL, shape TEXT, seq INTEGER NOT NULL,
    UNIQUE(room,seq), UNIQUE(room,actor,client_key)
);
"""
HEADERS = {'Cache-Control': 'private, no-store'}


def invalid():
    raise ApiError(422, 'invalid_stroke', '请检查图形、坐标和标注长度。')


def shape(data):
    tool, color = data.get('tool'), data.get('color')
    if tool not in ('pen', 'line', 'oval', 'math', 'text') or color not in ('ink', 'green', 'blue', 'red'):
        invalid()
    points = data.get('points')
    label = tool in ('math', 'text')
    if not isinstance(points, list) or not 1 <= len(points) <= 512:
        invalid()
    if tool != 'pen' and len(points) != (1 if label else 2):
        invalid()
    for point in points:
        if (not isinstance(point, list) or len(point) != 2 or not all(type(v) is int for v in point)
                or not 0 <= point[0] <= 1200 or not 0 <= point[1] <= 750):
            invalid()
    value = data.get('text', '') if label else ''
    if label and (not isinstance(value, str) or not 1 <= len(value.strip()) <= 300):
        invalid()
    drawing = dict(tool=tool, color=color, points=points, text=value)
    width = data.get('width', 4)
    if type(width) is not int or width not in (2, 4, 7):
        invalid()
    if not label and width != 4:
        drawing['width'] = width
    return json.dumps(drawing, separators=(',', ':'))


def latest(conn, rid):
    return conn.execute('SELECT coalesce(max(seq),0) FROM room_marks WHERE room=?', (rid,)).fetchone()[0]


def modify(conn, room, actor, data):
    from site_app.campus_spaces import missing

    rid = room['id']
    seq = latest(conn, rid) + 1
    if data.get('action') == 'add':
        key = data.get('key')
        if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
            invalid()
        body = shape(data)
        prior = conn.execute('SELECT id,shape FROM room_marks WHERE room=? AND actor=? AND client_key=?',
                             (rid, actor, key)).fetchone()
        if prior:
            if prior['shape'] != body:
                raise ApiError(409, 'mark_changed', '该图形已变化，请重新绘制。')
            return prior['id']
        if conn.execute('SELECT count(*) FROM room_marks WHERE room=? AND shape IS NOT NULL',
                        (rid,)).fetchone()[0] >= 1500:
            raise ApiError(409, 'full_board', '白板已满，请先擦除一些图形。')
        ident = conn.execute('INSERT INTO room_marks(room,actor,client_key,shape,seq) VALUES(?,?,?,?,?)',
                             (rid, actor, key, body, seq)).lastrowid
    elif data.get('action') == 'erase':
        stroke = conn.execute('SELECT id,actor,shape FROM room_marks WHERE room=? AND id=?',
                              (rid, str(data.get('id', '')))).fetchone()
        if not stroke:
            missing()
        if actor not in (room['owner'], stroke['actor']):
            raise ApiError(403, 'forbidden', '仅可擦除自己的图形，空间创建人可整理全板。')
        ident = stroke['id']
        if stroke['shape'] is None:
            return ident
        # Keep a tombstone so clients that already saw this mark can remove it.
        conn.execute('UPDATE room_marks SET shape=NULL,seq=? WHERE id=?', (seq, ident))
    else:
        invalid()
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (_now(), rid))
    return ident


def install(app):
    from site_app.campus_spaces import ROOT, member, room_for

    from site_app import space_live_board

    hub = space_live_board.install(app)
    path = ROOT + '/{rid}/board/state'

    @app.get(path)
    def read_board(request: Request, rid: str, since: int = 0):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            actor = user['forum_user_id']
            room = room_for(conn, actor, rid)
            seq = latest(conn, rid)
            if since < 0 or since > seq:
                since = 0
            rows = conn.execute("""SELECT id,actor,shape FROM room_marks
                WHERE room=? AND seq>? AND (shape IS NOT NULL OR ?>0) ORDER BY seq""", (rid, since, since))
            marks = []
            for r in rows:
                if r['shape'] is None:
                    marks.append(dict(id=r['id'], gone=True))
                else:
                    own = r['actor'] == actor
                    marks.append(dict(id=r['id'], mine=own, erasable=own or actor == room['owner'],
                                      **json.loads(r['shape'])))
        return JSONResponse(dict(handle=user['handle'], seq=seq, reset=since == 0, marks=marks), headers=HEADERS)

    @app.post(path)
    async def write_board(request: Request, rid: str):
        data = await _body(request)
        with _db(request) as conn:
            def work():
                user = member(conn, request)
                _check_staff_csrf(user, data)
                actor = user['forum_user_id']
                room = room_for(conn, actor, rid)
                _require_posting_allowed(conn, user)
                return actor, modify(conn, room, actor, data)
            actor, ident = _run(conn, work)
        if data.get('action') == 'add':
            hub.drop(rid, actor, data['key'])
        hub.wake(rid)
        return JSONResponse(dict(id=ident), headers=HEADERS)
