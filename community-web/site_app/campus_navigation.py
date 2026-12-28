"""Role-specific navigation and pending counts for signed-in campus members."""
from site_app.avatar import avatar_state


def _queues(conn):
    queues = (
        ('主题审核', '/staff/topics', "topics WHERE state='pending'"),
        ('回复审核', '/staff/replies', "posts WHERE state='pending' AND post_number>1"),
        ('楼层更正审核', '/staff/corrections', "post_corrections WHERE state='pending'"),
        ('帖子举报', '/staff/moderation', "reports WHERE state='open'"),
        ('私信举报', '/staff/message-reports', "dm_reports WHERE state='open'"),
        ('申诉', '/staff/moderation', "appeals WHERE state='open'"),
        ('用户反馈', '/staff/contact', "contact_cases WHERE state IN ('open','handling','sending','delivery_unknown')"),
        ('题卡纠错', '/staff/problem-corrections',
         "campus_corrections WHERE state IN ('received','reviewing','awaiting_release')"),
    )
    return [(label, href, conn.execute(f'SELECT count(*) FROM {query}').fetchone()[0])
            for label, href, query in queues]


def navigation(conn, request, owner, roles):
    path = request.url.path
    area = path.split('/')[1]
    channel = {
        'staff': 'staff', 'account': 'account', 'users': 'account', 'news': 'news',
        'discussions': 'talk', 'communities': 'talk', 'problems': 'problem', 'mathlib-graph': 'graph',
        'audit-problems': 'problem', 'published-problems': 'problem', 'papers': 'problem', 'sources': 'problem',
    }.get(area, 'home')
    if path == '/account/news':
        channel = 'news'
    if area == 'internal' and path.startswith('/internal/problems/') and path.endswith('/discuss'):
        channel = 'talk'
    queues = _queues(conn) if 'staff' in roles else []
    counts = {}
    for _, href, count in queues:
        counts[href] = counts.get(href, 0) + count
    return {'channel': channel, 'avatar': avatar_state(conn, owner)[1], 'queues': queues, 'counts': counts}
