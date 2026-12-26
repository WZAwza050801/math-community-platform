"""Personal pages in the selected campus trial, using the existing account stores."""
from fastapi import Request
from fastapi.responses import RedirectResponse

from site_app.avatar import avatar_state
from site_app.errors import ApiError
from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL
from site_app.writes import (
    CLOSURE_NOTICE, _body, _check_staff_csrf, _db, _html, _net, _now, _private_error, _recovery_available,
    _require_user, _run,
)

SECTIONS = {
    'profile.html': 'profile',
    'avatar.html': 'profile',
    'posts.html': 'posts',
    'my_corrections.html': 'corrections',
    'trial_correction_receipts.html': 'corrections',
    'reports.html': 'reports',
    'report_receipt.html': 'reports',
    'reputation.html': 'reputation',
    'notifications.html': 'notifications',
    'messages.html': 'notifications',
    'blocks.html': 'security',
    'closure.html': 'security',
}


def install(app):
    @app.get('/account/security')
    @app.get('/account/appearance')
    def account_settings(request: Request):
        return _html(request, 'campus_account.html', {})

    @app.post('/account/notifications/read-all')
    async def read_all(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                _run(conn, lambda: conn.execute(
                    'UPDATE notifications AS n SET read_at=? WHERE n.user_id=? AND n.read_at IS NULL AND '
                    + VISIBLE_NOTIFICATION_SQL, (_now(), user['forum_user_id'], LEGACY_QUOTE_BODY)))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/account/notifications', status_code=303, headers={'Cache-Control': 'private, no-store'})


def filter_records(request, section, context):
    is_posts = section == 'posts'
    choices = [('all', '全部'), ('published', '已公开' if is_posts else '已通过'),
               ('pending', '待审' if is_posts else '待处理'), ('returned', '已退回')]
    selected = request.query_params.get('state', 'all')
    if selected not in dict(choices):
        selected = 'all'
    context.update(selected=selected, choices=choices)
    if selected == 'all':
        return

    def matches(item):
        if selected == 'published' and is_posts:
            return item['publiclyListed']
        if selected == 'returned':
            return item['state'] in ('needs_revision', 'returned')
        return item['state'] == selected

    for key in (('topics', 'replies') if is_posts else ('items',)):
        context[key] = [item for item in context[key] if matches(item)]


def prepare_account(conn, request, name, context):
    if name == 'campus_account.html':
        section = {'/account': 'overview', '/account/security': 'security',
                   '/account/appearance': 'appearance'}[request.url.path]
    elif name in SECTIONS:
        section = SECTIONS[name]
    else:
        return name

    viewer = context['viewer']
    if not viewer:
        raise ApiError(401, 'unauthenticated', '请先登录。')
    owner = viewer['forumUserId']
    context['accountUI'] = section
    context['hasAvatar'] = avatar_state(conn, owner)[1]
    if section == 'overview':
        # Count topics once, excluding their opening floors from replies.
        counts = conn.execute("""
            SELECT (SELECT COUNT(*) FROM topics t JOIN communities c ON c.id=t.community_id
                    WHERE t.author_id=:owner) AS topics,
                   (SELECT COUNT(*) FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id
                    WHERE p.author_id=:owner AND p.post_number>1) AS replies,
                   (SELECT COUNT(*) FROM post_corrections pc JOIN posts p ON p.id=pc.post_id
                    WHERE pc.author_id=:owner AND pc.state='pending') AS pending,
                   (SELECT COUNT(*) FROM trial_corrections WHERE user_id=:owner
                    AND state IN ('received','reviewing','awaiting_release')) AS cases
        """, {'owner': owner}).fetchone()
        context['stats'] = dict(counts, net=_net(conn, owner))
    elif name in ('posts.html', 'my_corrections.html'):
        filter_records(request, section, context)
    elif name == 'profile.html':
        context['ownEmail'] = conn.execute('SELECT email FROM users WHERE forum_user_id=?', (owner,)).fetchone()[0]
        return 'campus_account.html'
    elif name == 'closure.html':
        context['effect'] = CLOSURE_NOTICE
    elif name == 'notifications.html':
        from site_app.messages import POLICIES, receive_policy
        context.update(policy=receive_policy(conn, owner), policies=POLICIES)
    elif name == 'campus_account.html' and section == 'security':
        context['recoveryAvailable'] = _recovery_available(request.app.state.settings)
    return name
