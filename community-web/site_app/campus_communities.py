"""Member-only topic rows for the campus community page."""
import hashlib
import json
from urllib.parse import quote, urlencode

from site_app.anonymity import masked_nickname
from site_app.errors import ApiError
from site_app.read_api import _page
from site_app.research_contributions import RESEARCH_CONTRIBUTIONS
from site_app.taxonomy import tags_for_topics

SORTS = {'activity': '最近活动', 'new': '最新', 'floors': '楼层最多'}
KINDS = {'all': '全部类型', 'discussion': '普通讨论', 'proof_attempt': '证明尝试',
         'new_question': '新问题', 'unlabeled': '未标注'}


def _rows(conn, community_id, viewer, status, kind, contribution, sort):
    # The public API stays public. An unpublished title is available here only
    # under the same ownership and first-post conditions as the author's history.
    rows = conn.execute("""
        SELECT t.id, t.title, t.topic_kind, t.highlight, rc.kind AS contribution,
               t.state='pending' AS pending, first.anonymous, u.nickname,
               CASE WHEN t.state='pending' THEN first.created_at ELSE t.published_at END AS created,
               CASE WHEN t.state='pending' THEN first.created_at
                    ELSE coalesce(t.last_public_activity_at,t.published_at) END AS activity,
               (SELECT count(*) FROM posts p JOIN users a ON a.forum_user_id=p.author_id
                WHERE p.topic_id=t.id AND p.state='published') AS floors
        FROM topics t
        LEFT JOIN posts first ON first.topic_id=t.id AND first.post_number=1
            AND first.author_id=t.author_id AND first.state=t.state
        LEFT JOIN users u ON u.forum_user_id=first.author_id
        LEFT JOIN topic_research_contributions rc ON rc.topic_id=t.id
        WHERE t.community_id=? AND t.visibility='public'
            AND ((? != 'pending' AND t.state='published') OR
                 (? != 'published' AND t.state='pending' AND first.author_id=?))
            AND (?='all' OR coalesce(t.topic_kind,'unlabeled')=?)
            AND (?='all' OR rc.kind=?)
        ORDER BY t.id
    """, (community_id, status, status, viewer, kind, kind, contribution, contribution))
    topics = []
    for row in rows:
        topic = dict(row)
        topic['hasAuthor'] = topic['nickname'] is not None
        topic['author'] = masked_nickname(topic.pop('nickname'), topic['anonymous']) or '—'
        topics.append(topic)
    if sort == 'new':
        return sorted(topics, key=lambda t: t['created'] or '', reverse=True)
    return sorted(topics, key=lambda t: (t['floors'] if sort == 'floors' else 0, t['activity'] or ''), reverse=True)


def community_context(conn, user, slug, *, sort, kind, contribution, cursor, status, size):
    if (sort not in SORTS or status not in ('all', 'published', 'pending') or size not in ('10', '20')
            or kind not in KINDS or (contribution != 'all' and contribution not in RESEARCH_CONTRIBUTIONS)):
        raise ApiError(422, 'invalid_field', '专题排序、筛选或每页数量无效。')
    size = int(size)
    if not user:
        raise ApiError(401, 'login_required', '请先登录。')
    item = conn.execute("""SELECT id, name, description, pinned_topic_ids FROM communities
                           WHERE slug=? AND visibility='public'""", (slug,)).fetchone()
    if not item:
        raise ApiError(404, 'not_found', '这个专题不存在或尚未公开。')
    viewer = user['forum_user_id']
    following = conn.execute('SELECT 1 FROM community_follows WHERE user_id=? AND community_id=?',
                             (viewer, item['id'])).fetchone()
    topics = _rows(conn, item['id'], viewer, status, kind, contribution, sort)
    # Every page, including a saved snapshot, is projected from the current visible set.
    visible = {t['id']: t for t in topics}
    pins = [visible.pop(i) for i in json.loads(item['pinned_topic_ids']) if i in visible and not visible[i]['pending']]
    params = dict(sort=sort, status=status, kind=kind, researchContributionKind=contribution, size=size)
    path = '/communities/' + quote(slug, safe='')
    scope = viewer if any(t['pending'] for t in topics) else None
    signature = 'campus-community:' + hashlib.sha256(json.dumps([slug, params, scope]).encode()).hexdigest()
    links = {}
    expired = False
    try:
        ids, next_token = _page(conn, signature, [str(i) for i in visible], cursor, size, page_links=links)
    except ApiError as exc:
        if exc.code != 'snapshot_expired':
            raise
        ids, next_token, expired = [], None, True
    rows = [] if expired or links.get('current', 1) != 1 else pins
    rows = rows + [visible[int(i)] for i in ids if int(i) in visible]
    tags = tags_for_topics(conn, [t['id'] for t in rows if not t['pending']])

    def url(**updates):
        return path + '?' + urlencode({**params, **updates})

    if links:
        links['previous'] = url(cursor=links['previous']) if links['previous'] else None
        links['pages'] = [(n, url(cursor=token)) for n, token in links['pages']]
    return {
        'item': item, 'path': path, 'rows': rows, 'pins': {t['id'] for t in pins}, 'tags': tags,
        'csrf': user['csrf'], 'following': bool(following), 'expired': expired, 'refreshHref': url(),
        'sorts': SORTS, 'sortLinks': {name: url(sort=name) for name in SORTS}, 'sort': sort,
        'status': status, 'kinds': KINDS, 'kind': kind, 'contributions': RESEARCH_CONTRIBUTIONS,
        'contribution': contribution, 'pageSize': size, 'pageLinks': links,
        'nextHref': url(cursor=next_token) if next_token else None,
    }
