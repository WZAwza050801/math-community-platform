"""Private, idempotent follow operations shared by API and forms."""

from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app.errors import ApiError
from site_app.writes import _body, _check_staff_csrf, _db, _now, _require_user, _run


def follow(conn, user, category: str, identifier: str, enabled: bool) -> dict:
    actor = user['forum_user_id']
    if category == 'communities':
        target = conn.execute('SELECT id, visibility FROM communities WHERE slug=?', (identifier,)).fetchone()
        if enabled and (target is None or target['visibility'] != 'public'):
            raise ApiError(404, 'not_found', '这个专题不存在或尚未公开。')
        if target:
            if enabled:
                conn.execute('INSERT OR IGNORE INTO community_follows VALUES (?,?,?)', (actor, target['id'], _now()))
            else:
                conn.execute('DELETE FROM community_follows WHERE user_id=? AND community_id=?', (actor, target['id']))
    else:
        target = conn.execute('SELECT forum_user_id, closed FROM users WHERE handle=?', (identifier,)).fetchone()
        if enabled:
            if target is None or target['closed']:
                raise ApiError(404, 'not_found', '没有这个公开用户。')
            if target['forum_user_id'] == actor:
                raise ApiError(422, 'invalid_field', '不能关注自己。')
            blocked = conn.execute('SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)',
                                   (actor, target['forum_user_id'], target['forum_user_id'], actor)).fetchone()
            if blocked:
                raise ApiError(403, 'forbidden', '目前无法关注该用户。')
            conn.execute('INSERT OR IGNORE INTO user_follows VALUES (?,?,?)', (actor, target['forum_user_id'], _now()))
        elif target:
            conn.execute('DELETE FROM user_follows WHERE user_id=? AND target_id=?', (actor, target['forum_user_id']))
    return {'following': enabled}


def install_follows(app: FastAPI) -> None:
    def api(request: Request, category: str, identifier: str, enabled: bool):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: follow(conn, user, category, identifier, enabled))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.put('/api/v1/me/follows/communities/{slug}')
    def follow_community(slug: str, request: Request):
        return api(request, 'communities', slug, True)

    @app.delete('/api/v1/me/follows/communities/{slug}')
    def unfollow_community(slug: str, request: Request):
        return api(request, 'communities', slug, False)

    @app.put('/api/v1/me/follows/users/{handle}')
    def follow_user(handle: str, request: Request):
        return api(request, 'users', handle, True)

    @app.delete('/api/v1/me/follows/users/{handle}')
    def unfollow_user(handle: str, request: Request):
        return api(request, 'users', handle, False)

    async def form(request: Request, category: str, identifier: str):
        payload = await _body(request)
        if payload.get('action') not in {'follow', 'unfollow'}:
            raise ApiError(422, 'invalid_field', '关注操作无效。')
        with _db(request) as conn:
            user = _require_user(conn, request)
            _check_staff_csrf(user, payload)
            _run(conn, lambda: follow(conn, user, category, identifier, payload['action'] == 'follow'))
        path = '/communities/' if category == 'communities' else '/users/'
        response = RedirectResponse(path + quote(identifier, safe=''), status_code=303)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/communities/{slug}/follow')
    async def follow_community_form(slug: str, request: Request):
        return await form(request, 'communities', slug)

    @app.post('/users/{handle}/follow')
    async def follow_user_form(handle: str, request: Request):
        return await form(request, 'users', handle)
