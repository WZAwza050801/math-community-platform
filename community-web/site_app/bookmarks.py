"""Private bookmark groups and idempotent topic saving."""

import json
import secrets
import sqlite3
import unicodedata
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app.errors import ApiError
from site_app.problem_workspace import list_favorites, remove_favorite, save_favorite
from site_app.read_api import _page, _public_topic
from site_app.textutil import normalize_query
from site_app.writes import _body, _check_staff_csrf, _db, _html, _now, _optional_user, _require_user, _run, _safe_next

DEFAULT_ID = 'default'
DEFAULT_NAME = '默认'
MAX_GROUPS = 20


def _name(value):
    if not isinstance(value, str):
        raise ApiError(422, 'invalid_field', '请输入分组名称。')
    display = value.strip()
    key = unicodedata.normalize('NFKC', display).casefold()
    if (not display or len(display) > 32 or len(key) > 128
            or any(unicodedata.category(char) == 'Cc' for char in display)):
        raise ApiError(422, 'invalid_field', '分组名称须为 1–32 个字符。')
    if key == unicodedata.normalize('NFKC', DEFAULT_NAME).casefold():
        raise ApiError(422, 'invalid_field', '默认分组名称不能用于自建分组。')
    return display, key


def ensure_default(conn, actor):
    conn.execute('INSERT OR IGNORE INTO bookmark_groups VALUES (?,?,?,?,?)',
                 (actor, DEFAULT_ID, DEFAULT_NAME, unicodedata.normalize('NFKC', DEFAULT_NAME).casefold(), _now()))


def groups(conn, actor):
    ensure_default(conn, actor)
    return [{'id': row['id'], 'name': row['name']} for row in conn.execute(
        "SELECT id,name FROM bookmark_groups WHERE user_id=? ORDER BY (id!='default'), created_at, id", (actor,))]


def create_group(conn, actor, name):
    display, key = _name(name)
    ensure_default(conn, actor)
    if conn.execute("SELECT COUNT(*) FROM bookmark_groups WHERE user_id=? AND id!='default'", (actor,)).fetchone()[0] >= MAX_GROUPS:
        raise ApiError(422, 'invalid_field', '自建分组已达到上限。')
    group_id = 'group-' + secrets.token_urlsafe(12)
    try:
        conn.execute('INSERT INTO bookmark_groups VALUES (?,?,?,?,?)', (actor, group_id, display, key, _now()))
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, 'conflict', '分组名称已存在。') from exc
    return {'id': group_id, 'name': display}


def rename_group(conn, actor, group_id, name):
    if group_id == DEFAULT_ID:
        raise ApiError(422, 'invalid_field', '默认分组不可改名。')
    display, key = _name(name)
    try:
        changed = conn.execute('UPDATE bookmark_groups SET name=?,name_key=? WHERE user_id=? AND id=?',
                               (display, key, actor, group_id)).rowcount
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, 'conflict', '分组名称已存在。') from exc
    if not changed:
        raise ApiError(404, 'not_found', '分组不存在。')
    return {'id': group_id, 'name': display}


def delete_group(conn, actor, group_id):
    if group_id == DEFAULT_ID:
        raise ApiError(422, 'invalid_field', '默认分组不可删除。')
    if not conn.execute('SELECT 1 FROM bookmark_groups WHERE user_id=? AND id=?', (actor, group_id)).fetchone():
        raise ApiError(404, 'not_found', '分组不存在。')
    ensure_default(conn, actor)
    conn.execute('UPDATE topic_bookmarks SET group_id=? WHERE user_id=? AND group_id=?', (DEFAULT_ID, actor, group_id))
    conn.execute('DELETE FROM bookmark_groups WHERE user_id=? AND id=?', (actor, group_id))
    return {'deleted': True}


def save_topic(conn, actor, topic_id, group_id=None):
    if _public_topic(conn, topic_id) is None:
        raise ApiError(404, 'not_found', '讨论不存在或尚未公开。')
    ensure_default(conn, actor)
    old = conn.execute('SELECT group_id FROM topic_bookmarks WHERE user_id=? AND topic_id=?', (actor, topic_id)).fetchone()
    selected = group_id if group_id is not None else (old['group_id'] if old else DEFAULT_ID)
    if not isinstance(selected, str) or not conn.execute('SELECT 1 FROM bookmark_groups WHERE user_id=? AND id=?', (actor, selected)).fetchone():
        raise ApiError(409, 'conflict', '分组不存在或已删除，请刷新。')
    if old is None:
        conn.execute('INSERT INTO topic_bookmarks VALUES (?,?,?,?)', (actor, topic_id, selected, _now()))
    elif group_id is not None:
        conn.execute('UPDATE topic_bookmarks SET group_id=? WHERE user_id=? AND topic_id=?', (selected, actor, topic_id))
    return {'saved': True, 'groupId': selected}


def remove_topic(conn, actor, topic_id):
    conn.execute('DELETE FROM topic_bookmarks WHERE user_id=? AND topic_id=?', (actor, topic_id))
    return {'saved': False}


def _topics(conn, actor, group=None):
    return conn.execute(
        "SELECT t.id,t.title,c.name AS community_name,t.reply_count,t.published_at,t.last_public_activity_at,b.created_at,b.group_id,g.name AS group_name "
        "FROM topic_bookmarks b JOIN bookmark_groups g ON g.user_id=b.user_id AND g.id=b.group_id "
        "JOIN topics t ON t.id=b.topic_id JOIN communities c ON c.id=t.community_id "
        "WHERE b.user_id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public' "
        "AND (? IS NULL OR b.group_id=?)", (actor, group, group)).fetchall()


def list_saved(conn, actor, origin, *, group=None, q='', sort='saved', cursor=None, limit=20):
    if sort not in {'saved', 'new', 'activity'}:
        raise ApiError(422, 'invalid_field', '收藏排序无效。')
    if len(q) > 100:
        raise ApiError(422, 'invalid_field', '搜索词不能超过 100 个字符。')
    ensure_default(conn, actor)
    group = group or None
    if group and not conn.execute('SELECT 1 FROM bookmark_groups WHERE user_id=? AND id=?', (actor, group)).fetchone():
        if cursor:
            raise ApiError(409, 'snapshot_expired', '分组已更改，请刷新列表。')
        raise ApiError(404, 'not_found', '分组不存在。')
    normalized = normalize_query(q)
    rows = _topics(conn, actor, group)
    rows = [row for row in rows if not normalized or normalized in normalize_query(row['title'])]
    stamp = {'saved': 'created_at', 'new': 'published_at', 'activity': 'last_public_activity_at'}[sort]
    rows.sort(key=lambda row: row['id'])
    rows.sort(key=lambda row: row[stamp] or '', reverse=True)
    signature = 'bookmarks:' + json.dumps([actor, group, normalized, sort], ensure_ascii=False, separators=(',', ':'))
    chosen, next_cursor = _page(conn, signature, [str(row['id']) for row in rows], cursor, limit)
    by_id = {str(row['id']): row for row in rows}
    items = []
    for key in chosen:
        row = by_id.get(key)
        if row is None:
            continue
        items.append({'id': row['id'], 'title': row['title'], 'groupId': row['group_id'], 'groupName': row['group_name'],
                      'savedAt': row['created_at'], 'publishedAt': row['published_at'],
                      'lastPublicActivityAt': row['last_public_activity_at'],
                      'publicUrl': f"{origin}/discussions/{row['id']}?window=1"})
    return {'items': items, 'nextCursor': next_cursor}


def install_bookmarks(app: FastAPI) -> None:
    from site_app import campus_bookmarks as campus

    def trial(request):
        return bool(getattr(request.app.state, 'trial_release_selection', None))

    def execute(request, operation, *, write=True):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if write and not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: operation(conn, user['forum_user_id']))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/bookmark-groups')
    def list_groups(request: Request):
        return execute(request, lambda conn, actor: {'items': groups(conn, actor)}, write=False)

    @app.post('/api/v1/me/bookmark-groups')
    async def add_group(request: Request):
        payload = await _body(request)
        return execute(request, lambda conn, actor: create_group(conn, actor, payload.get('name')))

    @app.patch('/api/v1/me/bookmark-groups/{group_id}')
    async def change_group(group_id: str, request: Request):
        payload = await _body(request)
        return execute(request, lambda conn, actor: rename_group(conn, actor, group_id, payload.get('name')))

    @app.delete('/api/v1/me/bookmark-groups/{group_id}')
    def remove_group(group_id: str, request: Request):
        return execute(request, lambda conn, actor: delete_group(conn, actor, group_id))

    @app.put('/api/v1/me/bookmarks/{topic_id}')
    async def add_bookmark(topic_id: int, request: Request):
        payload = await _body(request)
        return execute(request, lambda conn, actor: save_topic(conn, actor, topic_id, payload.get('groupId')))

    @app.delete('/api/v1/me/bookmarks/{topic_id}')
    def delete_bookmark(topic_id: int, request: Request):
        return execute(request, lambda conn, actor: remove_topic(conn, actor, topic_id))

    @app.get('/api/v1/me/bookmarks')
    def bookmarks_list(request: Request, group: str | None = None, q: str = '', sort: str = 'saved',
                       cursor: str | None = None, limit: int = 20):
        return execute(request, lambda conn, actor: list_saved(conn, actor, request.app.state.settings.public_origin,
                       group=group, q=q, sort=sort, cursor=cursor, limit=limit), write=False)

    def group_page(request, message='', status=200, draft='', group=None, q='', sort='saved', cursor=None,
                   problem_uid=''):
        expired = False
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                response = RedirectResponse('/login?next=/account/bookmarks', status_code=303)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            actor, csrf = user['forum_user_id'], user['csrf']
            if trial(request):
                def listing_context():
                    return campus.collection(conn, request, actor, groups(conn, actor), _topics(conn, actor),
                                             group, q, sort, cursor)
                context = _run(conn, listing_context)
                context.update(csrf=csrf, message=message, draft=draft, problemUid=problem_uid)
                response = _html(request, 'campus_bookmarks.html', context, status=409 if context['expired'] else status)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            group_items = _run(conn, lambda: groups(conn, actor))
            problem_items = _run(conn, lambda: list_favorites(conn, actor))
            for item in problem_items:
                problem = conn.execute(
                    'SELECT title FROM problems WHERE problem_uid=?', (item['problemUid'],),
                ).fetchone()
                item['title'] = problem['title'] if problem is not None else item['problemUid']
            try:
                listing = _run(conn, lambda: list_saved(conn, actor, request.app.state.settings.public_origin,
                               group=group, q=q, sort=sort, cursor=cursor))
            except ApiError as exc:
                if exc.code != 'snapshot_expired':
                    raise
                expired = True
                status = 409
                listing = {'items': [], 'nextCursor': None}
                message = '收藏列表已更新，请重新查询。'
                if group and not any(item['id'] == group for item in group_items):
                    group = None
        params = {'sort': sort, **({'group': group} if group else {}), **({'q': q} if q else {})}
        next_href = '/account/bookmarks?' + urlencode({**params, 'cursor': listing['nextCursor']}) if listing['nextCursor'] else None
        refresh_href = '/account/bookmarks?' + urlencode(params)
        response = _html(request, 'bookmarks.html', {'groups': group_items, 'saved': listing['items'], 'csrf': csrf,
                          'message': message, 'draft': draft, 'selectedGroup': group, 'searchQuery': q, 'sort': sort,
                          'nextHref': next_href, 'refreshHref': refresh_href, 'expired': expired,
                          'problemFavorites': problem_items, 'problemUid': problem_uid}, status=status)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/account/bookmarks')
    def bookmarks_page(request: Request, group: str | None = None, q: str = '', sort: str = 'saved', cursor: str | None = None):
        return group_page(request, group=group, q=q, sort=sort, cursor=cursor)

    @app.get('/api/v1/me/bookmarks/recent-paper')
    def recent_paper(request: Request, uid: str, ref: str):
        archive = getattr(request.app.state, 'trial_research_archive', None)
        if not archive or not trial(request):
            raise ApiError(404, 'not_found', '论文库当前不可读。')
        with _db(request) as conn:
            owner = _require_user(conn, request)['handle']
        from site_app.campus_papers import reader
        data = reader(archive, request, archive.paper(request, ref), uid)
        primary = data['primary'] or {}
        where = ''
        if primary.get('page'):
            where = f"PDF 第 {primary['page']} 页"
        elif primary.get('line_start'):
            where = f"TeX 第 {primary['line_start']} 行"
        return JSONResponse({'owner': owner, 'topic': data['question']['topic'], 'locator': where},
                            headers={'Cache-Control': 'private, no-store'})

    @app.get('/account/bookmarks/groups/{group}')
    def folder_page(request: Request, group: str, q: str = '', sort: str = 'saved', cursor: str | None = None):
        if not trial(request):
            raise ApiError(404, 'not_found', '页面不存在。')
        return group_page(request, group=group, q=q, sort=sort, cursor=cursor)

    @app.post('/account/bookmarks/papers/save')
    @app.post('/account/bookmarks/problems/save')
    async def problem_favorite_form(request: Request):
        payload = await _body(request)
        verified = False
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                verified = True
                actor = user['forum_user_id']
                uid = str(payload.get('problemUid', ''))
                paper = request.url.path.endswith('/papers/save')
                if trial(request):
                    _run(conn, lambda: campus.change(conn, request, actor, payload, paper))
                elif paper:
                    raise ApiError(404, 'not_found', '论文库当前不可读。')
                elif payload.get('action') == 'save':
                    _run(conn, lambda: save_favorite(conn, actor, uid))
                elif payload.get('action') == 'remove':
                    _run(conn, lambda: remove_favorite(conn, actor, uid))
                else:
                    raise ApiError(422, 'invalid_field', '题目收藏操作无效。')
        except ApiError as exc:
            return group_page(
                request, message=exc.message, status=exc.status,
                problem_uid=str(payload.get('problemUid', ''))[:80] if verified else '',
            )
        to = campus.address(payload.get('groupId') if payload.get('action') == 'move' else '')
        response = RedirectResponse(to if trial(request) else '/account/bookmarks#problem-favorites-title', status_code=303)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/account/bookmarks/groups')
    async def group_form(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                actor = user['forum_user_id']
                action = payload.get('action')
                if action == 'create':
                    result = _run(conn, lambda: create_group(conn, actor, payload.get('name')))
                elif action == 'rename':
                    result = _run(conn, lambda: rename_group(conn, actor, str(payload.get('groupId', '')), payload.get('name')))
                elif action == 'delete':
                    _run(conn, lambda: delete_group(conn, actor, str(payload.get('groupId', ''))))
                else:
                    raise ApiError(422, 'invalid_field', '分组操作无效。')
        except ApiError as exc:
            return group_page(request, message=exc.message, status=exc.status, draft=str(payload.get('name', ''))[:32])
        to = campus.address(result['id']) if trial(request) and action != 'delete' else campus.ROOT
        response = RedirectResponse(to, status_code=303)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/account/bookmarks/topics/{topic_id}')
    async def bookmark_move_form(topic_id: int, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                actor = user['forum_user_id']
                def change():
                    if payload.get('action') == 'remove':
                        return remove_topic(conn, actor, topic_id)
                    if payload.get('action') == 'move':
                        if not conn.execute('SELECT 1 FROM topic_bookmarks WHERE user_id=? AND topic_id=?', (actor, topic_id)).fetchone():
                            raise ApiError(404, 'not_found', '收藏不存在。')
                        return save_topic(conn, actor, topic_id, payload.get('groupId'))
                    raise ApiError(422, 'invalid_field', '收藏操作无效。')
                _run(conn, change)
        except ApiError as exc:
            return group_page(request, message=exc.message, status=exc.status)
        to = campus.address(payload.get('groupId')) if trial(request) and payload.get('action') == 'move' else campus.ROOT
        response = RedirectResponse(to, status_code=303)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/discussions/{topic_id}/bookmark')
    async def bookmark_form(topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _check_staff_csrf(user, payload)
            actor = user['forum_user_id']
            if payload.get('action') == 'save':
                _run(conn, lambda: save_topic(conn, actor, topic_id))
            elif payload.get('action') == 'remove':
                _run(conn, lambda: remove_topic(conn, actor, topic_id))
            else:
                raise ApiError(422, 'invalid_field', '收藏操作无效。')
        destination = _safe_next(str(payload.get('returnTo', '')))
        path = destination.split('?', 1)[0].split('#', 1)[0]
        if path != f'/discussions/{topic_id}':
            destination = f'/discussions/{topic_id}?window=1'
        response = RedirectResponse(destination, status_code=303)
        response.headers['Cache-Control'] = 'private, no-store'
        return response
