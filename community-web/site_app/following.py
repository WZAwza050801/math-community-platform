"""Account-scoped, revalidated following feeds."""

import json
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from site_app import campus_following
from site_app.errors import ApiError
from site_app.read_api import _page, community_index
from site_app.writes import _db, _html, _optional_user, _require_user, _run


def following_feed(conn, actor, origin, *, scope='community', community=None, sort='activity', cursor=None, limit=20):
    if scope not in {'all', 'community', 'author', 'saved'}:
        raise ApiError(422, 'invalid_field', '关注动态范围无效。')
    if sort not in {'activity', 'saved'} or (sort == 'saved' and scope != 'saved'):
        raise ApiError(422, 'invalid_field', '关注动态排序无效。')
    community = community or None
    if community and not conn.execute("SELECT 1 FROM communities WHERE slug=? AND visibility='public'", (community,)).fetchone():
        raise ApiError(404, 'not_found', '这个专题不存在或尚未公开。')
    # Anonymous topics must neither enter an account's author feed nor disappear when its real author is blocked.
    anonymous_opening = 'EXISTS (SELECT 1 FROM posts opening WHERE opening.topic_id=t.id AND opening.post_number=1 AND opening.anonymous=1)'
    relations = {
        'community': 'EXISTS (SELECT 1 FROM community_follows f WHERE f.user_id=:actor AND f.community_id=t.community_id)',
        'author': 'NOT ' + anonymous_opening + ' AND EXISTS (SELECT 1 FROM user_follows f JOIN users u ON u.forum_user_id=f.target_id '
                  'WHERE f.user_id=:actor AND f.target_id=t.author_id AND u.closed=0)',
        'saved': 'EXISTS (SELECT 1 FROM topic_bookmarks b WHERE b.user_id=:actor AND b.topic_id=t.id)',
    }
    relation = (f"({relations['community']} OR {relations['author']})" if scope == 'all' else relations[scope])
    rows = conn.execute(
        "SELECT t.id,t.title,t.published_at,t.last_public_activity_at,c.slug,c.name,"
        "b.created_at AS saved_at,g.name AS group_name "
        "FROM topics t JOIN communities c ON c.id=t.community_id "
        "LEFT JOIN topic_bookmarks b ON b.user_id=:actor AND b.topic_id=t.id "
        "LEFT JOIN bookmark_groups g ON g.user_id=b.user_id AND g.id=b.group_id "
        "WHERE t.state='published' AND t.visibility='public' AND c.visibility='public' "
        "AND (:community IS NULL OR c.slug=:community) "
        'AND (' + anonymous_opening + ' OR NOT EXISTS (SELECT 1 FROM blocks x WHERE '
        '(x.blocker_id=:actor AND x.blocked_id=t.author_id) OR (x.blocker_id=t.author_id AND x.blocked_id=:actor))) '
        'AND ' + relation,
        {'actor': actor, 'community': community}).fetchall()
    stamp = 'saved_at' if sort == 'saved' else 'last_public_activity_at'
    rows.sort(key=lambda row: row['id'])
    rows.sort(key=lambda row: row[stamp] or '', reverse=True)
    signature = 'following:' + json.dumps([actor, scope, community, sort], ensure_ascii=False, separators=(',', ':'))
    chosen, next_cursor = _page(conn, signature, [str(row['id']) for row in rows], cursor, limit)
    current = {str(row['id']): row for row in rows}
    items = []
    for key in chosen:
        row = current.get(key)
        if row is None:
            continue
        item = {'id': row['id'], 'title': row['title'], 'communitySlug': row['slug'], 'communityName': row['name'],
                'publishedAt': row['published_at'], 'lastPublicActivityAt': row['last_public_activity_at'],
                'publicUrl': f"{origin}/discussions/{row['id']}?window=1"}
        if scope == 'saved':
            item.update({'savedAt': row['saved_at'], 'groupName': row['group_name']})
        items.append(item)
    return {'items': items, 'nextCursor': next_cursor, 'scope': scope}


def install_following(app: FastAPI):
    app.state.following_enabled = True
    campus_following.install(app)

    @app.get('/api/v1/me/following-feed')
    def following_api(request: Request, scope: str = 'community', community: str | None = None,
                      sort: str = 'activity', cursor: str | None = None, limit: int = 20):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                result = _run(conn, lambda: following_feed(conn, user['forum_user_id'], request.app.state.settings.public_origin,
                              scope=scope, community=community, sort=sort, cursor=cursor, limit=limit))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/account/following')
    def following_page(request: Request, scope: str | None = None, community: str | None = None,
                       sort: str = 'activity', cursor: str | None = None):
        campus = bool(getattr(request.app.state, 'trial_release_selection', None))
        if scope is None:
            scope = 'all' if campus else 'community'
        expired = False
        extra = {}
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse('/login?next=/account/following', status_code=303, headers=campus_following.PRIVATE)

            def load_feed():
                result = following_feed(conn, user['forum_user_id'], request.app.state.settings.public_origin,
                                        scope=scope, community=community, sort=sort, cursor=cursor)
                if campus:
                    campus_following.decorate(conn, result['items'], sort)
                return result

            try:
                listing = _run(conn, load_feed)
            except ApiError as exc:
                if exc.code != 'snapshot_expired':
                    raise
                expired = True
                listing = {'items': [], 'nextCursor': None, 'scope': scope}
            communities = community_index(conn)
            if campus:
                extra = campus_following.overview(conn, user['forum_user_id'])
        params = {'scope': scope, **({'community': community} if community else {}), **({'sort': sort} if sort != 'activity' else {})}
        next_href = '/account/following?' + urlencode({**params, 'cursor': listing['nextCursor']}) if listing['nextCursor'] else None
        template = 'campus_following.html' if campus else 'following.html'
        response = _html(request, template, {**extra, 'listing': listing, 'scope': scope, 'community': community,
                         'sort': sort, 'communities': communities, 'nextHref': next_href, 'expired': expired,
                         'refreshHref': '/account/following?' + urlencode(params)}, status=409 if expired else 200)
        response.headers['Cache-Control'] = 'private, no-store'
        return response
