"""P50. A private, visibility-filtered collection of trial problems, papers and public topics."""
from collections import Counter
import json
from urllib.parse import quote, urlencode

from site_app.errors import ApiError
from site_app.problem_workspace import list_favorites, remove_favorite, save_favorite
from site_app.read_api import _page
from site_app.research_access_l184 import may_read_candidates
from site_app.textutil import normalize_query
from site_app.trial_editions import current
from site_app.writes import _now

ROOT = '/account/bookmarks'
TABS = (('all', '全部'), ('problem', '研究题目'), ('paper', '论文'), ('topic', '讨论'))


def address(group=''):
    return ROOT + ('/groups/' + quote(group, safe='') if group else '')


def change(conn, request, actor, payload, paper):
    uid = str(payload.get('problemUid', ''))
    key = str(payload.get('paperRef', '')) if paper else uid
    action = payload.get('action')
    if action != 'remove' and not may_read_candidates(conn, request):
        raise ApiError(404, 'not_found', '资料当前不可读。')
    if paper:
        archive = getattr(request.app.state, 'trial_research_archive', None)
        if not archive:
            raise ApiError(404, 'not_found', '论文库当前不可读。')
        if action == 'remove':
            conn.execute('DELETE FROM paper_favorites WHERE user_id=? AND paper_ref=?', (actor, key))
            return
        if action == 'save':
            record = archive.paper(request, key)
            if record['ref'] != key or not any(row['uid'] == uid for row in record['items']):
                raise ApiError(404, 'not_found', '论文与题目不匹配。')
            conn.execute('''INSERT INTO paper_favorites(user_id,paper_ref,problem_uid,created_at) VALUES(?,?,?,?)
                            ON CONFLICT(user_id,paper_ref) DO UPDATE SET problem_uid=excluded.problem_uid''',
                         (actor, key, uid, _now()))
            return
    elif action == 'save':
        return save_favorite(conn, actor, uid)
    elif action == 'remove':
        return remove_favorite(conn, actor, uid)
    if action != 'move':
        raise ApiError(422, 'invalid_field', '收藏操作无效。')
    group = payload.get('groupId')
    if not isinstance(group, str) or not conn.execute(
            'SELECT 1 FROM bookmark_groups WHERE user_id=? AND id=?', (actor, group)).fetchone():
        raise ApiError(409, 'conflict', '分组不存在或已删除，请刷新。')
    table, column = ('paper', 'paper_ref') if paper else ('problem', 'problem_uid')
    saved = conn.execute(f'SELECT * FROM {table}_favorites WHERE user_id=? AND {column}=?', (actor, key)).fetchone()
    if not saved or not current(conn, saved['problem_uid']):
        raise ApiError(404, 'not_found', '收藏不存在或当前不可读。')
    if paper and not any(row['uid'] == saved['problem_uid'] for row in archive.paper(request, key)['items']):
        raise ApiError(404, 'not_found', '论文当前不可读。')
    conn.execute(f'''INSERT INTO {table}_favorite_groups(user_id,{column},group_id) VALUES(?,?,?)
                     ON CONFLICT(user_id,{column}) DO UPDATE SET group_id=excluded.group_id''', (actor, key, group))


def research(conn, request, actor):
    if not may_read_candidates(conn, request):
        return
    favorites = list_favorites(conn, actor)
    saved = conn.execute('''SELECT f.*,g.group_id FROM paper_favorites f
                            LEFT JOIN paper_favorite_groups g USING(user_id,paper_ref) WHERE f.user_id=?''',
                         (actor,)).fetchall()
    if not favorites and not saved:
        return
    archive = getattr(request.app.state, 'trial_research_archive', None)
    papers = {p['ref']: p for p in archive.papers(request)} if archive else {}
    codes = {}
    if getattr(request.app.state, 'trial_full_catalog', False):
        codes = dict(conn.execute('SELECT uid,min(upper(code)) FROM trial_catalog_directions GROUP BY uid'))
    by_uid = {i['uid']: (i, p['year']) for p in papers.values() for i in p['items']}
    folders = dict(conn.execute('SELECT problem_uid,group_id FROM problem_favorite_groups WHERE user_id=?', (actor,)))
    for item in favorites:
        uid = item['problemUid']
        info, year = by_uid.get(uid, ({}, None))
        title = info.get('label') or current(conn, uid)['title']
        meta = '　·　'.join(str(v) for v in (info.get('field'), info.get('topic'), year) if v)
        yield dict(kind='problem', key=uid, title=title, meta=meta or '研究题目',
                   badge=info.get('source_status') or '试读题', msc=codes.get(uid),
                   href='/problems/' + quote(uid, safe=''), group=folders.get(uid, 'default'), stamp=item['createdAt'])
    for item in saved:
        ref, uid = item['paper_ref'], item['problem_uid']
        paper = papers.get(ref)
        if paper and any(row['uid'] == uid for row in paper['items']):
            yield dict(kind='paper', key=ref, title=paper['title'], meta=f"{paper['authors']}　·　{paper['year']}",
                       badge='论文', href='/papers/' + ref + '?' + urlencode({'uid': uid}),
                       group=item['group_id'] or 'default', stamp=item['created_at'])


def collection(conn, request, actor, folders, topics, group, q, sort, cursor):
    tab = request.query_params.get('kind', 'all')
    if tab not in dict(TABS) or sort not in ('saved', 'new', 'activity') or len(q) > 100:
        raise ApiError(422, 'invalid_field', '请检查收藏筛选条件。')
    folder = next((g for g in folders if g['id'] == group), None)
    if group and not folder:
        raise ApiError(404, 'not_found', '分组不存在。')
    items = list(research(conn, request, actor))
    date_key = {'new': 'published_at', 'activity': 'last_public_activity_at', 'saved': 'created_at'}[sort]
    for t in topics:
        meta = t['community_name']
        if t['reply_count'] is not None:
            meta += f"　·　{t['reply_count']} 条回复"
        items.append(dict(kind='topic', key=t['id'], group=t['group_id'], title=t['title'],
                          meta=meta, badge='讨论',
                          href=f"/discussions/{t['id']}?window=1", stamp=t[date_key] or ''))
    sizes = Counter(row['group'] for row in items)
    for g in folders:
        g.update(count=sizes[g['id']], href=address(g['id']))
    search = normalize_query(q)
    matches = [r for r in items if (not group or r['group'] == group) and
               (not search or search in normalize_query(f"{r['title']} {r['key']} {r['meta']}"))]
    counts = Counter(r['kind'] for r in matches)
    counts['all'] = len(matches)
    ordered = sorted((r for r in matches if tab == 'all' or tab == r['kind']), key=lambda r: r['stamp'], reverse=True)
    records = {f"{r['kind']}:{r['key']}": r for r in ordered}
    signature = 'campus-bookmarks:' + json.dumps([actor, group or '', tab, search, sort])
    expired = False
    try:
        ids, more = _page(conn, signature, list(records), cursor, 20)
    except ApiError as exc:
        if exc.code != 'snapshot_expired':
            raise
        ids, more, expired = [], None, True
    root = address(group)
    manage = request.query_params.get('manage') == '1'
    params = {'kind': tab, 'sort': sort}
    if q:
        params['q'] = q
    if manage:
        params['manage'] = '1'
    tabs = [(name, label, counts[name], root + '?' + urlencode({**params, 'kind': name})) for name, label in TABS]
    return dict(folders=folders, folder=folder, total=len(items), tab=tab, tabs=tabs, root=root,
                rows=[records[k] for k in ids if k in records], manage=manage, search=q, sort=sort,
                create=request.query_params.get('create') == '1', expired=expired,
                nextHref=root + '?' + urlencode({**params, 'cursor': more}) if more else '',
                refreshHref=root + '?' + urlencode(params))
