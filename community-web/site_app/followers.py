"""W8-12 公开粉丝：默认不披露，仅本人显式开启后在资料页显示总数与名单。

披露规则（先定再开放）：
- 默认 `followers_public=0`，资料页不显示粉丝总数，也不显示任何关注名单入口。
- 本人开启后在资料页显示粉丝总数；名单只列仍公开、未被本人屏蔽、且对方未屏蔽本人的账号。
- 关闭立即生效：总数与名单同时消失，不保留「曾经公开」的痕迹。
- 名单永远不显示谁在关注谁以外的信息（不显示关注时间、不显示私信状态、不进搜索与通知）。
- 封禁/注销账号不出现在名单；对称屏蔽两个方向都过滤。
- 站务在治理页只能看到「是否开启」这一布尔，不因站务身份绕过披露规则看名单。
"""

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from site_app.errors import ApiError
from site_app.writes import _body, _db, _html, _now, _optional_user, _require_user, _user_by_handle, _check_staff_csrf

FOLLOWERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS follower_disclosure (
  user_id TEXT PRIMARY KEY REFERENCES users(forum_user_id),
  public INTEGER NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);
"""

LIST_LIMIT = 200
DEFAULT_NOTE = '关注关系默认不公开。开启后，你的公开资料页会显示粉丝总数和最近的粉丝名单。'

# 名单与总数共用同一套可见性过滤，避免「总数 10、名单 8」这种自相矛盾。
_VISIBLE_FOLLOWER = (
    "FROM user_follows f JOIN users u ON u.forum_user_id=f.user_id "
    "WHERE f.target_id=? AND u.closed=0 "
    "AND NOT EXISTS (SELECT 1 FROM blocks b WHERE "
    "  (b.blocker_id=f.user_id AND b.blocked_id=f.target_id) OR "
    "  (b.blocker_id=f.target_id AND b.blocked_id=f.user_id))"
)


def is_public(conn, user_id: str) -> bool:
    row = conn.execute('SELECT public FROM follower_disclosure WHERE user_id=?', (user_id,)).fetchone()
    return bool(row and row['public'])


def follower_total(conn, user_id: str) -> int:
    return conn.execute('SELECT COUNT(*) ' + _VISIBLE_FOLLOWER, (user_id,)).fetchone()[0]


def set_disclosure(conn, user, public: bool) -> dict:
    """只写本人的一行；关闭时保留行以便审计「最后修改时间」，但 public 置 0。"""
    conn.execute(
        'INSERT INTO follower_disclosure (user_id, public, updated_at) VALUES (?,?,?) '
        'ON CONFLICT(user_id) DO UPDATE SET public=excluded.public, updated_at=excluded.updated_at',
        (user['forum_user_id'], 1 if public else 0, _now()),
    )
    return {'public': bool(public)}


def public_followers(conn, target_user_id: str, closed: bool) -> dict:
    """只读视图。未开启或账号已注销时 available=False，调用方完全不渲染这块。"""
    if closed or not is_public(conn, target_user_id):
        return {'available': False}
    rows = conn.execute(
        'SELECT u.handle,u.nickname ' + _VISIBLE_FOLLOWER +
        ' ORDER BY f.created_at DESC, u.handle LIMIT ?',
        (target_user_id, LIST_LIMIT + 1),
    ).fetchall()
    return {
        'available': True,
        'items': [{'handle': row['handle'], 'nickname': row['nickname']} for row in rows[:LIST_LIMIT]],
        'total': follower_total(conn, target_user_id),
        'truncated': len(rows) > LIST_LIMIT,
    }


def _render(request, context, status=200):
    campus = bool(getattr(request.app.state, 'trial_release_selection', None))
    if campus:
        # A query parameter must never claim a different disclosure state.
        expected = '已开启公开粉丝名单。' if context['public'] else '已关闭公开粉丝名单。'
        if status == 200 and context['message'] != expected:
            context['message'] = ''
        view = context['view']
        if view['available']:
            value = request.query_params.get('page', '1') if status == 200 else '1'
            if not value.isascii() or not value.isdecimal() or len(value) > 2:
                raise ApiError(422, 'invalid_field', '粉丝列表页码无效。')
            page = int(value)
            pages = max(1, (len(view['items']) + 19) // 20)
            if not 1 <= page <= pages:
                raise ApiError(404, 'not_found', '这一页不存在。')
            context.update(page=page, pages=pages, rows=view['items'][(page - 1) * 20:page * 20])
    template = 'campus_followers.html' if campus else 'followers.html'
    response = _html(request, template, context, status=status)
    response.headers['Cache-Control'] = 'private, no-store' if context['owner'] or campus else 'no-store'
    return response


def install_followers(app: FastAPI) -> None:
    @app.get('/account/followers')
    def followers_page(request: Request, message: str = ''):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse('/login?next=/account/followers', status_code=303)
            public = is_public(conn, user['forum_user_id'])
            view = public_followers(conn, user['forum_user_id'], False) if public else {'available': False}
            context = {'owner': True, 'target': None, 'public': public, 'note': DEFAULT_NOTE,
                       'view': view, 'message': message, 'csrf': user['csrf']}
        return _render(request, context)

    @app.post('/account/followers')
    async def followers_form(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                public = str(payload.get('public', '')).lower() in {'1', 'on', 'true'}
                set_disclosure(conn, user, public)
        except ApiError as exc:
            with _db(request) as conn:
                user = _optional_user(conn, request)
                if user is None:
                    return RedirectResponse('/login?next=/account/followers', status_code=303)
                public = is_public(conn, user['forum_user_id'])
                view = public_followers(conn, user['forum_user_id'], False) if public else {'available': False}
                return _render(request, {
                    'owner': True, 'target': None, 'public': public, 'note': DEFAULT_NOTE,
                    'view': view, 'message': exc.message, 'csrf': user['csrf'],
                }, status=exc.status)
        response = RedirectResponse(
            '/account/followers?message=' + ('已开启公开粉丝名单。' if public else '已关闭公开粉丝名单。'),
            status_code=303,
        )
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/users/{handle}/followers')
    def public_followers_page(handle: str, request: Request):
        with _db(request) as conn:
            conn.execute('BEGIN')
            target = _user_by_handle(conn, handle)
            if target['closed'] or not is_public(conn, target['forum_user_id']):
                # 未开启时不给总数、不给名单，也不给「有 N 人」这类间接信息。
                return _render(request, {
                    'owner': False, 'target': None, 'public': False, 'note': '',
                    'view': {'available': False}, 'message': '这个用户没有公开粉丝名单。', 'csrf': '',
                    'notFound': True,
                }, status=404)
            view = public_followers(conn, target['forum_user_id'], False)
            context = {
                'owner': False,
                'target': {'handle': target['handle'], 'nickname': target['nickname']},
                'public': True, 'note': '', 'view': view, 'message': '', 'csrf': '',
            }
        return _render(request, context)
