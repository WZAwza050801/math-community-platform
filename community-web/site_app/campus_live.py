"""Private inbox long polling; no text, participant identifiers or global cursors on the wire."""
import asyncio
from hashlib import sha256

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from site_app.errors import ApiError
from site_app.image_uploads import MAX_UPLOAD_BYTES, normalize_png
from site_app.messages import _membership, purge_expired
from site_app.writes import _db, _require_user, _require_verified

SCHEMA = """
CREATE TABLE IF NOT EXISTS dm_images (
    message_id INTEGER PRIMARY KEY REFERENCES dm_messages(id) ON DELETE CASCADE,
    png BLOB NOT NULL
);
"""


async def read_image(upload):
    if not getattr(upload, 'filename', ''):
        return None
    try:
        raw = await upload.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ApiError(413, 'too_large', '图片大小不能超过 2 MB。')
        return await run_in_threadpool(normalize_png, raw)
    finally:
        await upload.close()


def revision(request):
    with _db(request) as conn:
        user = _require_user(conn, request)
        _require_verified(user)
        if request.headers.get('x-mathesis-owner') != user['handle']:
            raise ApiError(403, 'changed', '请重新打开站内信。')
        actor = user['forum_user_id']
        # Scope to the participant's visible threads and both read cursors. No message bodies.
        rows = conn.execute("""
          SELECT p.conversation_id,c.state,p.last_read_message_id,q.last_read_message_id,
                 u.closed,u.nickname,d.receive_policy,f.accepted,
                 (SELECT max(m.id) FROM dm_messages m WHERE m.conversation_id=c.id),
                 EXISTS(SELECT 1 FROM blocks b WHERE (b.blocker_id=p.user_id AND b.blocked_id=q.user_id)
                            OR (b.blocker_id=q.user_id AND b.blocked_id=p.user_id))
          FROM dm_participants p JOIN dm_conversations c ON c.id=p.conversation_id
          JOIN dm_participants q ON q.conversation_id=p.conversation_id AND q.user_id<>p.user_id
          JOIN users u ON u.forum_user_id=q.user_id
          LEFT JOIN dm_preferences d ON d.user_id=q.user_id
          LEFT JOIN campus_friends f ON min(f.sender,f.recipient)=min(p.user_id,q.user_id)
              AND max(f.sender,f.recipient)=max(p.user_id,q.user_id)
          WHERE p.user_id=? AND p.state='active' ORDER BY c.id""", (actor,))
        return sha256(repr([tuple(row) for row in rows]).encode()).hexdigest()


def install(app):
    @app.get('/api/v1/me/messages/live')
    async def inbox_changes(request: Request, since: str = '', wait: int = 18):
        deadline = asyncio.get_running_loop().time() + max(0, min(wait, 20))
        while True:
            stamp = await run_in_threadpool(revision, request)
            if stamp != since or asyncio.get_running_loop().time() >= deadline or await request.is_disconnected():
                return JSONResponse(dict(revision=stamp, changed=stamp != since),
                                    headers={'Cache-Control': 'private, no-store'})
            await asyncio.sleep(1)

    @app.get('/account/messages/{conversation_id}/images/{message_id}')
    def image(request: Request, conversation_id: str, message_id: int):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _membership(conn, user, conversation_id)
            purge_expired(conn)
            row = conn.execute("""SELECT i.png FROM dm_images i JOIN dm_messages m ON m.id=i.message_id
                                  WHERE m.conversation_id=? AND m.id=?""", (conversation_id, message_id)).fetchone()
            if not row:
                return Response(status_code=404)
            return Response(row['png'], media_type='image/png',
                            headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})
