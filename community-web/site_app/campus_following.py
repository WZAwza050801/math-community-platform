"""Private campus subscriptions and presentation fields for the existing activity feed."""
import json
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from site_app.anonymity import ANONYMOUS_NICKNAME
from site_app.campus_inbox import local_time
from site_app.errors import ApiError
from site_app.read_api import _page
from site_app.social_follows import follow
from site_app.textutil import normalize_query
from site_app.writes import _body, _check_staff_csrf, _db, _html, _private_error, _require_user, _run

ROOT = '/account/following/list'
PRIVATE = {'Cache-Control': 'private, no-store'}


def decorate(conn, items, sort):
    """Resolve only public first-floor attribution from the same snapshot as the feed."""
    if not items:
        return
    ids = [row['id'] for row in items]
    rows = conn.execute(f"""
        SELECT t.id, p.anonymous, u.handle, u.nickname, t.reply_count
        FROM topics t LEFT JOIN posts p ON p.topic_id=t.id AND p.post_number=1
            AND p.state='published' AND p.author_id=t.author_id
        LEFT JOIN users u ON u.forum_user_id=p.author_id AND u.closed=0 AND p.anonymous=0
        WHERE t.id IN ({','.join('?' for _ in ids)})
    """, ids)
    info = {row['id']: row for row in rows}
    for item in items:
        row = info[item['id']]
        stamp = item['savedAt'] if sort == 'saved' else item['lastPublicActivityAt'] or item['publishedAt']
        item.update(author=ANONYMOUS_NICKNAME if row['anonymous'] else row['nickname'],
                    handle=row['handle'], replies=row['reply_count'], when=local_time(stamp, True))


def overview(conn, owner):
    # The same filtered rows drive counts, the sidebar and private management.
    rows = conn.execute("""
        SELECT 'author' AS kind,u.handle AS key,u.nickname AS name,u.research_areas AS details,f.created_at
        FROM user_follows f JOIN users u ON u.forum_user_id=f.target_id
        WHERE f.user_id=:owner AND u.closed=0 AND NOT EXISTS (
            SELECT 1 FROM blocks b WHERE (b.blocker_id=:owner AND b.blocked_id=f.target_id)
                OR (b.blocker_id=f.target_id AND b.blocked_id=:owner))
        UNION ALL
        SELECT 'community',c.slug,c.name,c.group_name,f.created_at
        FROM community_follows f JOIN communities c ON c.id=f.community_id
        WHERE f.user_id=:owner AND c.visibility='public'
        ORDER BY created_at DESC, kind, key
    """, {'owner': owner})
    subscriptions = []
    counts = {'author': 0, 'community': 0}
    for row in rows:
        kind, key = row['kind'], row['key']
        counts[kind] += 1
        person = kind == 'author'
        details = '、'.join(json.loads(row['details'])) if person else row['details']
        href = ('/users/' if person else '/communities/') + quote(key, safe='')
        subscriptions.append(dict(kind=kind, key=key, name=row['name'], details=details, href=href,
                                  when=local_time(row['created_at'], True)))
    return dict(counts=counts, subscriptions=subscriptions)


def list_page(conn, user, scope, q, cursor):
    if scope not in ('all', 'author', 'community') or len(q) > 100:
        raise ApiError(422, 'invalid_field', '请检查关注列表筛选条件。')
    owner = user['forum_user_id']
    context = overview(conn, owner)
    query = normalize_query(q)
    matches = {}
    for entry in context['subscriptions']:
        if scope != 'all' and scope != entry['kind']:
            continue
        if query and query not in normalize_query(f"{entry['name']} @{entry['key']} {entry['details']}"):
            continue
        matches[entry['kind'] + ':' + entry['key']] = entry
    signature = 'campus-following:' + json.dumps([owner, scope, query])
    expired = False
    try:
        keys, more = _page(conn, signature, list(matches), cursor, 20)
    except ApiError as exc:
        if exc.code != 'snapshot_expired':
            raise
        expired, keys, more = True, [], None
    params = {'scope': scope, **({'q': q} if q else {})}
    context.update(manage=True, csrf=user['csrf'], scope=scope, search=q, expired=expired,
                   rows=[matches[k] for k in keys if k in matches],
                   nextHref=ROOT + '?' + urlencode({**params, 'cursor': more}) if more else None,
                   refreshHref=ROOT + '?' + urlencode(params))
    return context


def _campus(request):
    if not getattr(request.app.state, 'trial_release_selection', None):
        raise ApiError(404, 'not_found', '页面不存在。')


def install(app):
    @app.get(ROOT)
    def subscriptions(request: Request, scope: str = 'all', q: str = '', cursor: str | None = None):
        _campus(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            context = _run(conn, lambda: list_page(conn, user, scope, q.strip(), cursor))
        response = _html(request, 'campus_following.html', context, status=409 if context['expired'] else 200)
        response.headers.update(PRIVATE)
        return response

    @app.post(ROOT)
    async def manage(request: Request):
        _campus(request)
        data = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, data)
                action, kind = data.get('action'), data.get('kind')
                if (action, kind) not in (('follow', 'author'), ('unfollow', 'author'), ('unfollow', 'community')):
                    raise ApiError(422, 'invalid_field', '关注操作无效。')
                key = str(data.get('key', '')).strip()
                if kind == 'author':
                    key = key.removeprefix('@').lower()
                category = 'users' if kind == 'author' else 'communities'
                _run(conn, lambda: follow(conn, user, category, key, action == 'follow'))
        except ApiError as exc:
            return _private_error(request, exc)
        params = {}
        if action == 'unfollow':
            if data.get('scope') in ('author', 'community'):
                params['scope'] = data['scope']
            if data.get('q'):
                params['q'] = str(data['q'])[:100]
        return RedirectResponse(ROOT + ('?' + urlencode(params) if params else ''), status_code=303, headers=PRIVATE)
