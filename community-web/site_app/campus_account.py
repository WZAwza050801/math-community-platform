"""Personal pages in the selected campus trial, using the existing account stores."""
from fastapi import Request
from fastapi.responses import RedirectResponse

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
    'message_conversation.html': 'notifications',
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


def _news_receipts(conn, owner, selected):
    from site_app.read_api import news_source_href

    # Only original member submissions establish ownership. Never show an editor's private revision.
    rows = conn.execute("""
        SELECT n.id,n.state,n.slug,n.title,n.source_name,n.source_url
        FROM intents i JOIN news n ON n.id=CASE WHEN json_valid(i.response_json)
            THEN json_extract(i.response_json,'$.newsId') END
        WHERE i.actor_id=? AND i.action='submit-news'
          AND CASE WHEN json_valid(i.response_json) THEN
              json_type(i.response_json,'$.duplicate')='false'
              AND json_extract(i.response_json,'$.origin')='member'
              AND json_extract(i.response_json,'$.version')=1 ELSE 0 END
        ORDER BY i.rowid DESC
    """, (owner,))
    for row in rows:
        state = row['state']
        if state == 'published' and not (row['source_name'] and news_source_href(row['source_url'])):
            state = 'unavailable'
        if state == 'draft':
            state = 'pending'
        if selected not in ('all', state):
            continue
        label = {'pending': '待审', 'published': '已公开', 'withdrawn': '已撤下'}.get(state, '未公开')
        receipt = {'id': row['id'], 'label': label}
        if state == 'published':
            receipt.update(slug=row['slug'], title=row['title'])
        yield receipt


def prepare_account(conn, request, name, context):
    if name == 'news_submit.html':
        context['csrf'] = _require_user(conn, request)['csrf']
        return 'campus_news_submit.html'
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
    context['hasAvatar'] = viewer['campusNav']['avatar']
    if section == 'overview':
        # Count topics once, excluding their opening floors from replies.
        counts = conn.execute("""
            SELECT (SELECT COUNT(*) FROM topics t JOIN communities c ON c.id=t.community_id
                    WHERE t.author_id=:owner) AS topics,
                   (SELECT COUNT(*) FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id
                    WHERE p.author_id=:owner AND p.post_number>1) AS replies,
                   (SELECT COUNT(*) FROM post_corrections pc JOIN posts p ON p.id=pc.post_id
                    WHERE pc.author_id=:owner AND pc.state='pending') AS pending,
                   (SELECT COUNT(*) FROM campus_corrections WHERE user_id=:owner
                    AND state IN ('received','reviewing','awaiting_release')) AS cases
        """, {'owner': owner}).fetchone()
        context['stats'] = dict(counts, net=_net(conn, owner))
    elif name in ('posts.html', 'my_corrections.html'):
        filter_records(request, section, context)
        if section == 'posts':
            context['newsReceipts'] = list(_news_receipts(conn, owner, context['selected']))
    elif name == 'profile.html':
        context['ownEmail'] = conn.execute('SELECT email FROM users WHERE forum_user_id=?', (owner,)).fetchone()[0]
        return 'campus_account.html'
    elif name == 'closure.html':
        context['effect'] = CLOSURE_NOTICE
    elif name == 'notifications.html':
        from site_app.messages import POLICIES, receive_policy
        context.update(policy=receive_policy(conn, owner), policies=POLICIES)
        context['related'] = next((i['card'] for i in context['items'] if i.get('card')), None)
        return 'campus_notifications.html'
    elif name in ('messages.html', 'message_conversation.html'):
        from site_app.campus_inbox import prepare_mailbox
        prepare_mailbox(conn, request, context)
        return 'campus_messages.html'
    elif name == 'campus_account.html' and section == 'security':
        context['recoveryAvailable'] = _recovery_available(request.app.state.settings)
    return name
