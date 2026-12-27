"""Ephemeral room strokes for the campus service's single ASGI worker."""
import asyncio
from collections import defaultdict
import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from site_app.errors import ApiError
from site_app.writes import _body, _check_staff_csrf, _db, _require_posting_allowed

LIFETIME = 3.5
HEADERS = {'Cache-Control': 'private, no-store, no-transform', 'X-Accel-Buffering': 'no'}


class Strokes:
    """One replaceable preview per writer. Slow readers take the latest snapshot."""
    def __init__(self):
        self.rooms = defaultdict(dict)
        self.listeners = defaultdict(set)

    def wake(self, rid):
        for signal in self.listeners.get(rid, ()):
            signal.set()

    def drop(self, rid, actor, key):
        active = self.rooms.get(rid)
        if active and actor in active and active[actor][0] == key:
            active.pop(actor)[2].cancel()
            if not active:
                del self.rooms[rid]
            self.wake(rid)

    def show(self, rid, actor, key, drawing):
        room = self.rooms[rid]
        if actor in room:
            room[actor][2].cancel()
        timer = asyncio.get_running_loop().call_later(LIFETIME, self.drop, rid, actor, key)
        room[actor] = (key, drawing, timer)
        self.wake(rid)


def snapshot(request, rid, pending):
    from site_app.campus_spaces import member, room_for
    from site_app.space_board import latest

    with _db(request) as conn:
        conn.execute('BEGIN')
        user = member(conn, request)
        actor = user['forum_user_id']
        room_for(conn, actor, rid)
        seq = latest(conn, rid)
        strokes = []
        if pending:
            for row in conn.execute("""SELECT p.actor,u.handle FROM research_people p
                JOIN users u ON u.forum_user_id=p.actor
                WHERE p.room=? AND p.joined=1 AND p.actor<>? AND u.closed=0
                AND NOT EXISTS (SELECT 1 FROM blocks b WHERE
                (b.blocker_id=p.actor AND b.blocked_id=?) OR (b.blocker_id=? AND b.blocked_id=p.actor))""",
                (rid, actor, actor, actor)):
                drawing = pending.get(row['actor'])
                if drawing:
                    strokes.append(dict(handle=row['handle'], **drawing))
    return dict(handle=user['handle'], seq=seq, strokes=strokes)


def install(app):
    from site_app.campus_spaces import ROOT, member, room_for
    from site_app.space_board import invalid, shape

    path = ROOT + '/{rid}/board/live'
    hub = Strokes()

    @app.post(path)
    async def preview(request: Request, rid: str):
        data = await _body(request)
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            _check_staff_csrf(user, data)
            actor = user['forum_user_id']
            room_for(conn, actor, rid)
            key = data.get('key')
            if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
                invalid()
            if data.get('action') == 'cancel':
                hub.drop(rid, actor, key)
            else:
                _require_posting_allowed(conn, user)
                if data.get('action') != 'preview' or data.get('tool') not in ('pen', 'line', 'oval'):
                    invalid()
                drawing = json.loads(shape(data))
                # An older, delayed preview must not revive an already committed or erased mark.
                if not conn.execute('SELECT 1 FROM room_marks WHERE room=? AND actor=? AND client_key=?',
                                    (rid, actor, key)).fetchone():
                    hub.show(rid, actor, key, drawing)
        return JSONResponse({'ok': True}, headers=HEADERS)

    @app.get(path)
    async def live(request: Request, rid: str, once: bool = False):
        async def packet():
            pending = {actor: row[1] for actor, row in hub.rooms.get(rid, {}).items()}
            return await run_in_threadpool(snapshot, request, rid, pending)

        first = await packet()
        if once:
            return JSONResponse(first, headers=HEADERS)

        async def events():
            signal = asyncio.Event()
            hub.listeners[rid].add(signal)
            clock = asyncio.get_running_loop()
            end = clock.time() + 24
            try:
                yield 'retry: 400\n\n'
                while clock.time() < end:
                    signal.clear()
                    try:
                        data = await packet()
                    except ApiError:
                        yield 'event: revoked\ndata: {}\n\n'
                        return
                    if data['handle'] != first['handle']:
                        yield 'event: revoked\ndata: {}\n\n'
                        return
                    yield 'data: ' + json.dumps(data, separators=(',', ':')) + '\n\n'
                    try:
                        await asyncio.wait_for(signal.wait(), timeout=1.5)
                    except TimeoutError:
                        pass
            finally:
                hub.listeners[rid].discard(signal)
                if not hub.listeners[rid]:
                    del hub.listeners[rid]

        return StreamingResponse(events(), media_type='text/event-stream', headers=HEADERS)

    return hub
