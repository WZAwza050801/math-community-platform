"""Read-only selection for the existing protected review forms."""
from urllib.parse import urlencode


def _records(conn, section, state, owner):
    if section == 'topics':
        return conn.execute("""
            SELECT t.id, t.title, c.name AS category, p.created_at, t.review_reason,
                   CASE WHEN p.anonymous THEN '匿名作者' ELSE u.nickname END AS author
            FROM topics t LEFT JOIN communities c ON c.id=t.community_id
            LEFT JOIN posts p ON p.topic_id=t.id AND p.post_number=1 AND p.author_id=t.author_id
            LEFT JOIN users u ON u.forum_user_id=t.author_id
            WHERE t.state=? AND (?='pending' OR (t.visibility='public' AND c.visibility='public'))
            ORDER BY t.id DESC
        """, (state, state))
    if section == 'corrections':
        return conn.execute("""
            SELECT pc.id, '第 ' || p.post_number || ' 楼 · ' || t.title AS title,
                   c.name AS category, pc.created_at, pc.review_reason,
                   CASE WHEN p.anonymous THEN '匿名作者' ELSE u.nickname END AS author,
                   CASE WHEN p.state='published' AND t.state='published' AND t.visibility='public'
                        AND c.visibility='public' THEN p.source_markdown END AS original
            FROM post_corrections pc JOIN posts p ON p.id=pc.post_id
            LEFT JOIN topics t ON t.id=p.topic_id LEFT JOIN communities c ON c.id=t.community_id
            LEFT JOIN users u ON u.forum_user_id=pc.author_id
            WHERE pc.state=? ORDER BY pc.id DESC
        """, (state,))
    return conn.execute("""
        SELECT d.id, '讨论 ' || r.topic_id || ' · 第 ' || r.post_number || ' 楼' AS title,
               '举报' AS category, u.handle AS author, d.created_at AS created_at, d.reason AS result,
               CASE WHEN d.action='uphold' THEN '已成立' ELSE '已关闭' END AS label
        FROM decisions d JOIN reports r ON r.id=d.report_id LEFT JOIN users u ON u.forum_user_id=d.actor_id
        WHERE r.state<>'open' AND (?='done' OR d.actor_id=?)
        UNION ALL
        SELECT a.id, '申诉 · ' || d.rule_code, '申诉', u.handle, a.reviewed_at, a.review_reason,
               CASE a.outcome WHEN 'reverse' THEN '已撤销' WHEN 'adjust' THEN '已调整' ELSE '已维持' END
        FROM appeals a JOIN decisions d ON d.id=a.decision_id LEFT JOIN users u ON u.forum_user_id=a.reviewer_id
        WHERE a.state='closed' AND (?='done' OR a.reviewer_id=?)
        ORDER BY created_at DESC
    """, (state, owner, state, owner))


def prepare(conn, request, context):
    """Only called after staff authorization. Never use the URL to build a decision form."""
    section = request.url.path.rsplit('/', 1)[-1]
    params = request.query_params
    states = {
        'topics': {'pending': '待审', 'published': '已公开', 'needs_revision': '已退回'},
        'corrections': {'pending': '待审', 'published': '已通过', 'returned': '已退回'},
        'moderation': {'pending': '待处理', 'done': '已处理', 'mine': '我处理过的'},
    }[section]
    state = params.get('state', 'pending')
    if state not in states:
        state = 'pending'
    if section == 'moderation' and state == 'pending':
        rows = []
        for item in context['reports']:
            rows.append(dict(id=item['id'], title=f"{item['topic_title'] or '讨论不可用'} · 第 {item['post_number']} 楼",
                             author=item['reporter'], category='举报', created_at=item['created_at']))
        for item in context['appeals']:
            rows.append(dict(id=item['id'], title=item['decision_reason'], author=item['subject'],
                             category='申诉', created_at=item['created_at'], label='待复核'))
    else:
        rows = [dict(row) for row in _records(conn, section, state, context['viewer']['forumUserId'])]
    categories = (['举报', '申诉'] if section == 'moderation'
                  else sorted({row['category'] for row in rows if row['category']}))
    category = params.get('category', '')
    if category:
        rows = [row for row in rows if row['category'] == category]
    size = 10
    pages = max(1, (len(rows) + size - 1) // size)
    number = params.get('page', '')
    page = min(pages, max(1, int(number))) if number.isdecimal() and len(number) <= 6 else 1
    start = (page - 1) * size
    subset = rows[start:start + size]
    for row in subset:
        row['key'] = str(row['id']) if section != 'moderation' else row['category'] + '-' + str(row['id'])
    # An old link must not silently select a different pending action after another reviewer acts.
    selected = subset[0] if subset else None
    if 'pick' in params:
        selected = next((row for row in subset if row['key'] == params['pick']), None)
    context['queue'] = dict(section=section, states=states, state=state, categories=categories, category=category,
                            selected=selected, total=len(rows), page=page, pages=pages, rows=subset,
                            query=urlencode({'state': state, 'category': category}))
    target = selected['id'] if selected and state == 'pending' else None
    if section == 'moderation':
        for key, kind in [('reports', '举报'), ('appeals', '申诉')]:
            context[key] = [item for item in context[key]
                            if selected and item['id'] == target and selected['category'] == kind]
    else:
        id_key = 'id' if section == 'topics' else 'correctionId'
        context['items'] = [item for item in context['items'] if item[id_key] == target]
