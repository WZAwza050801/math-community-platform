"""P06 member search. Only render current editions and public opening posts."""
from datetime import UTC, datetime, timedelta
import re
from urllib.parse import urlencode

from site_app.anonymity import masked_nickname
from site_app.errors import ApiError
from site_app.campus_fields import FIELDS
from site_app.read_api import NEWS_TIMEZONE, _news_public, _search_rank, parse_time, search
from site_app.trial_editions import current

SCOPES = {'all': '全部', 'discussion': '主题', 'problem': '问题', 'news': '新闻', 'community': '专题'}
PERIODS = {'all': '不限时间', 'week': '近一周', 'month': '近一月'}
SORTS = {'relevance': '相关度', 'new': '最新'}


def _snippet(text):
    text = re.sub(r'(?m)^#{1,6}[ \t]+.*$', '', text[:2000].replace('<!-- problem-markdown-v1 -->', ''))
    text = re.sub(r'!?\[([^\]\n]*)\]\([^)\n]*\)', r'\1', text)
    text = ' '.join(text.split())
    return text[:150] + '…' if len(text) > 150 else text


def order_results(conn, matches, openings, normalized, sort, period, library, exact):
    """Filter before pagination. The generic index date is a placeholder for trial problems."""
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=7 if period == 'week' else 30) if period != 'all' else None
    rows = []
    metadata = {}
    revised = library.active(conn) if library else set()
    if library:
        from site_app.campus_audit_reading import GRADES
        originals = {r['entity_id'] for r in matches if r['kind']=='problem'}
        for draft in library.matching(conn, normalized):
            uid = draft['uid']
            if uid in originals and uid not in revised:
                continue
            date = datetime.fromisoformat(draft['checked']).replace(tzinfo=NEWS_TIMEZONE)
            if cutoff and not cutoff <= date <= now:
                continue
            rank = 0 if normalized in (uid,uid.removeprefix('op-2026-')) else (
                1 if normalized==draft['title'].casefold() else 2 if normalized in draft['title'].casefold() else 3)
            key = 'reading:'+uid
            rows.append((rank if sort=='relevance' else 0, -date.timestamp(), key, {'doc_key':key}))
            label = '外部候选' if draft['kind']=='candidate' else '修订试读' if uid in revised else '审校试读'
            metadata[key] = dict(reading=draft,caption=label+' · '+GRADES[draft['grade']],
                                 route='/problems/' if uid in revised else '/audit-problems/')
    for row in matches:
        key, entity = row['doc_key'], row['entity_id']
        if row['kind'] == 'problem':
            if 'reading:'+entity in metadata:
                continue
            edition = current(conn, entity)
            if not edition:
                continue
            stamp, excerpt = edition['created_at'], edition['markdown']
            label = '人工已审' if edition['review'] == 'reviewed' else '待核对 · 试读'
        elif row['kind'] == 'news':
            if not _news_public(conn, entity):
                continue
            stamp, label, excerpt = conn.execute(
                'SELECT published_at,source_name,summary FROM news WHERE id=?', (entity,)).fetchone()
        else:
            post, excerpt = openings[key]
            stamp = post['published_at']
            author = masked_nickname(post['nickname'], post['anonymous'])
            label = ' · '.join(filter(None, (author, post['community_name'])))
        date = parse_time(stamp) if stamp else None
        if date and date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        if cutoff and (not date or not cutoff <= date <= now):
            continue
        rank = _search_rank(row, normalized, exact) if sort == 'relevance' else 0
        if rank == 2 and normalized not in row['normalized_title']:
            rank = 3
        rows.append((rank, -(date.timestamp() if date else 0), key, row))
        metadata[key] = {'caption': label, 'snippet': excerpt,
                         'date': date.astimezone(NEWS_TIMEZONE).date().isoformat() if date else '',
                         'timestamp': date.isoformat() if date else ''}
    return [entry[-1] for entry in sorted(rows)], metadata


def page_context(conn, origin, params, *, include_research, communities, library=None):
    query = params.get('q', '').strip()
    scope, sort = params.get('scope', 'all'), params.get('sort', 'relevance')
    period, size = params.get('period', 'all'), params.get('size', '10')
    community, kind = params.get('community', ''), params.get('kind') or 'all'
    if scope not in SCOPES or sort not in SORTS or period not in PERIODS or size not in ('10', '20'):
        raise ApiError(422, 'invalid_field', '搜索范围、排序、时间范围或每页数量无效。')
    if scope == 'all' and (community or kind != 'all'):
        scope = 'discussion'
    area = params.get('field', '')
    if area and (not library or scope!='problem' or area not in FIELDS):
        raise ApiError(422, 'invalid_field', '请在问题搜索中选择有效的数学领域。')
    if scope == 'community':
        sort, period = 'relevance', 'all'
    message = '请输入关键词。' if not query and 'q' in params else ''
    if len(query) > 200:
        message = '搜索关键词不能超过 200 个字符。'
    result, expired, links = None, False, {}
    if query and not message:
        try:
            result = search(conn, origin, q=query, scope=scope, cursor=params.get('cursor'), limit=int(size),
                            community=community, kind=kind, include_research=include_research,
                            sort=sort, period=period, page_links=links, library=library, area=area)
        except ApiError as exc:
            if exc.code == 'snapshot_expired':
                expired = True
            elif exc.code == 'invalid_field' and exc.status == 422:
                message = exc.message
            else:
                raise

    if result:
        # Keep members on the same campus host and format only visible rows.
        for item in result['items']:
            item['href'] = item['publicUrl'].removeprefix(origin)
            item['snippet'] = _snippet(item['snippet'])

    def url(**changes):
        args = dict(scope=scope, q=query, sort=sort, period=period, size=size)
        if not query:
            args.pop('q')
        args.update(changes)
        if args['scope']=='problem' and area:
            args['field'] = area
        if args['scope'] == 'discussion':
            args.update(community=community, kind=kind)
        if args['scope'] == 'community':
            args.pop('sort')
            args.pop('period')
        return '/search?' + urlencode(args)

    if links:
        links['previous'] = url(cursor=links['previous']) if links['previous'] else None
        links['pages'] = [(n, url(cursor=token)) for n, token in links['pages']]
    return {
        'query': query, 'scope': scope, 'sort': sort, 'period': period, 'pageSize': int(size),
        'community': community, 'kind': kind, 'communities': communities, 'result': result,
        'message': message, 'expired': expired, 'refreshHref': url(),
        'pageLinks': links, 'nextHref': url(cursor=result['nextCursor']) if result and result['nextCursor'] else None,
        'area': area, 'areas': FIELDS if library else {},
        'scopes': SCOPES, 'periods': PERIODS, 'sorts': SORTS,
        'scopeLinks': {key: url(scope=key) for key in SCOPES},
        'sortLinks': {key: url(sort=key) for key in SORTS},
    }
