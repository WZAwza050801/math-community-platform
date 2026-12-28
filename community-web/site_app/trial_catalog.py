"""Search the member trial's released editions and their linked paper metadata."""
from urllib.parse import urlencode
import json
import re

from site_app.db import normalize_query
from site_app.errors import ApiError
from site_app.problem_editorial_store import digest
from site_app.read_api import PUBLIC_PROBLEM_LINKS
from site_app.research_search_l188 import _escape_like
from site_app.trial_catalog_fields import MSC_LABELS, RESEARCH_FIELDS
from site_app.trial_catalog_topics import TOPIC_ASSIGNMENTS
from site_app.trial_editions import current


PAGE_SIZES = (10, 20, 30, 50)
SCHEMA = """
CREATE TABLE trial_catalog_papers (
    uid TEXT NOT NULL REFERENCES problems(problem_uid), card_id TEXT NOT NULL,
    title TEXT, arxiv TEXT, doi TEXT, year INTEGER, href TEXT,
    PRIMARY KEY(uid,card_id)
);
CREATE TABLE trial_catalog_directions (
    uid TEXT NOT NULL REFERENCES problems(problem_uid), code TEXT NOT NULL,
    name_zh TEXT, name_en TEXT, branch_zh TEXT, branch_en TEXT,
    PRIMARY KEY(uid,code)
);
"""


def _verified_topics(conn):
    uids = sorted({uid for assignments in TOPIC_ASSIGNMENTS.values() for uid in assignments})
    if not uids:
        return {}
    placeholders = ','.join('?' for _ in uids)
    statements = {
        uid: digest(statement)
        for uid, statement in conn.execute(
            f'SELECT problem_uid, statement FROM problems WHERE problem_uid IN ({placeholders})', uids)
    }
    verified = {}
    for field in RESEARCH_FIELDS.values():
        for topic, (label, _) in field['subfields'].items():
            for uid, assignment in TOPIC_ASSIGNMENTS.get(topic, {}).items():
                if statements.get(uid) == assignment.source_sha256:
                    verified.setdefault(uid, {})[topic] = {'label': label, 'assignment': assignment}
    return verified


def search(conn, *, q='', paper='', direction='', year_from='', year_to='', offset=0,
           field='', subfield='', status='', size=30, library=None, group=''):
    from site_app.campus_library import LABELS
    if group not in LABELS or (group and not library):
        raise ApiError(422, 'invalid_field', '题目分组无效。')
    if size not in PAGE_SIZES or status not in ('', 'pending', 'reviewed', 'discussed'):
        raise ApiError(422, 'invalid_field', '请核对筛选状态和每页题数。')
    q, paper, direction = (value.strip() for value in (q, paper, direction))
    if any(year and not re.fullmatch(r'[1-9][0-9]{3}', year) for year in (year_from, year_to)):
        raise ApiError(422, 'invalid_field', '发表年份须为四位数字。')
    year_from, year_to = (int(year) if year else None for year in (year_from, year_to))
    if (max(len(q), len(paper), len(direction)) > 160 or not 0 <= offset <= 100000
            or (year_from is not None and year_to is not None and year_from > year_to)):
        raise ApiError(422, 'invalid_field', '请核对搜索字段长度和发表年份范围。')
    from site_app.campus_fields import FIELDS, keywords
    fields = FIELDS if library else RESEARCH_FIELDS
    selected_field = fields.get(field)
    subfields = selected_field['subfields'] if selected_field else {}
    if (field and not selected_field) or (subfield and subfield not in subfields):
        raise ApiError(422, 'invalid_field', '请核对研究方向和子方向。')
    conditions, args = [], []
    if status == 'discussed':
        conditions.append(f'EXISTS ({PUBLIC_PROBLEM_LINKS} AND tp.problem_uid=r.uid)')
    elif status:
        conditions.append('r.review=?')
        args.append(status)
    topics = _verified_topics(conn)
    selected_subfields = {subfield} if subfield else subfields.keys()
    field_codes = {code.lower() for key in selected_subfields for code in subfields[key][1]}
    field_conditions = []
    prefixes = {code for code in field_codes if len(code)==2}
    if prefixes:
        field_conditions.append('''EXISTS (SELECT 1 FROM trial_catalog_directions d
            WHERE d.uid=r.uid AND substr(d.code,1,2) IN (SELECT value FROM json_each(?)))''')
        args.append(json.dumps(sorted(prefixes)))
    if library and field_codes:
        snapshot = [uid for uid,rec in library.index.items() if rec['kind']=='existing'
                    and any(c[:2] in prefixes or c.lower() in field_codes for c in rec['msc'])]
        field_conditions.append('r.uid IN (SELECT value FROM json_each(?))')
        args.append(json.dumps(snapshot))
    if field_codes and not prefixes:
        code_params = ','.join('?' for _ in field_codes)
        field_conditions.append(f'''EXISTS (SELECT 1 FROM trial_catalog_directions d
            WHERE d.uid=r.uid AND d.code IN ({code_params}))''')
        args.extend(sorted(field_codes))
    topic_uids = [uid for uid, matches in topics.items() if not matches.keys().isdisjoint(selected_subfields)]
    if topic_uids:
        placeholders = ','.join('?' for _ in topic_uids)
        field_conditions.append(f'r.uid IN ({placeholders})')
        args.extend(topic_uids)
    if selected_field:
        conditions.append('(' + ' OR '.join(field_conditions or ['0']) + ')')
    active = library.active(conn) if library else set()
    drafts = list(library.matching(conn, q)) if library else []
    if group in ('added', 'candidate'):
        conditions.append('0')
    if group in ('base','revision'):
        selected = sorted(active) if group=='revision' else [
            uid for uid, row in library.index.items() if row['kind']=='existing']
        conditions.append('r.uid IN (SELECT value FROM json_each(?))')
        args.append(json.dumps(selected))
    if q:
        term = '%' + _escape_like(normalize_query(q)) + '%'
        conditions.append("""(r.uid LIKE ? ESCAPE '\\' OR EXISTS(
            SELECT 1 FROM search_doc d WHERE d.doc_key='problem:'||r.uid
            AND (d.normalized_title LIKE ? ESCAPE '\\' OR d.body LIKE ? ESCAPE '\\')))""")
        args.extend(('%' + _escape_like(q) + '%', term, term))
        if library:
            conditions[-1] = '(' + conditions[-1] + ' OR r.uid IN (SELECT value FROM json_each(?)))'
            args.append(json.dumps([r['uid'] for r in drafts if r['kind']=='existing']))
    paper_conditions, paper_args = ['p.uid=r.uid'], []
    if paper:
        term = '%' + _escape_like(paper) + '%'
        paper_conditions.append("""(p.title LIKE ? ESCAPE '\\' OR p.arxiv LIKE ? ESCAPE '\\'
                                 OR p.doi LIKE ? ESCAPE '\\' OR p.href LIKE ? ESCAPE '\\')""")
        paper_args.extend([term] * 4)
    if year_from is not None:
        paper_conditions.append('p.year>=?')
        paper_args.append(year_from)
    if year_to is not None:
        paper_conditions.append('p.year<=?')
        paper_args.append(year_to)
    citation = ' AND '.join(paper_conditions)
    if paper_args:
        conditions.append(f'EXISTS (SELECT 1 FROM trial_catalog_papers p WHERE {citation})')
        args.extend(paper_args)
    if direction:
        literal = _escape_like(direction)
        term = '%' + literal + '%'
        conditions.append("""EXISTS (SELECT 1 FROM trial_catalog_directions d WHERE d.uid=r.uid
            AND (d.code LIKE ? ESCAPE '\\' OR d.name_zh LIKE ? ESCAPE '\\' OR d.name_en LIKE ? ESCAPE '\\'
                 OR d.branch_zh LIKE ? ESCAPE '\\' OR d.branch_en LIKE ? ESCAPE '\\'))""")
        args.extend((literal + '%', term, term, term, term))
        if library:
            extra_directions = [uid for uid,rec in library.index.items() if rec['kind']=='existing'
                                and (direction in keywords(rec['msc']) or
                                     any(c.lower().startswith(direction.lower()) for c in rec['msc']))]
            conditions[-1] = '(' + conditions[-1] + ' OR r.uid IN (SELECT value FROM json_each(?)))'
            args.append(json.dumps(extra_directions))
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    total = conn.execute('SELECT count(*) FROM trial_releases r' + where, args).fetchone()[0]
    # Only catalogued releases have verified paper/year metadata and discussion counts.
    extra = []
    if library and not paper_args and status in ('', 'pending') and group not in ('base','revision'):
        for draft in drafts:
            if draft['kind']=='existing' or (group and group!=draft['kind']):
                continue
            codes = [code.lower() for code in draft['msc']]
            if selected_field and field_codes.isdisjoint(codes) and prefixes.isdisjoint(c[:2] for c in codes):
                continue
            if direction and direction not in keywords(codes) and not any(code.startswith(direction.lower()) or
                                     direction.casefold() in MSC_LABELS.get(code.upper(),'').casefold()
                                     for code in codes):
                continue
            extra.append(draft)
    extra.sort(key=lambda row:row['uid'])
    start = max(0, offset-total)
    total += len(extra)
    rows = conn.execute(f"""SELECT r.uid AS problemUid,e.title,r.review,
        match.title AS paper_title,match.arxiv,match.year,
        date(ev.created_at,'+8 hours') AS released,
        (SELECT count(*) FROM ({PUBLIC_PROBLEM_LINKS}) links WHERE links.problem_uid=r.uid) AS discussions
        FROM trial_releases r JOIN trial_editions e USING(uid,version)
        LEFT JOIN trial_release_events ev USING(uid,version)
        LEFT JOIN trial_catalog_papers match ON match.uid=r.uid AND match.card_id=(
            SELECT p.card_id FROM trial_catalog_papers p WHERE {citation}
            ORDER BY p.year DESC,p.card_id LIMIT 1)
        {where} ORDER BY r.uid LIMIT ? OFFSET ?""", [*paper_args, *args, size, offset]).fetchall()
    items = {row['problemUid']: dict(row) for row in rows}
    for uid, item in items.items():
        item['topics'] = list(topics.get(uid, {}).values())
        if uid in active:
            item.update(draft=library.index[uid],title=library.index[uid]['title'])
    direction_uids = [uid for uid, item in items.items() if field_codes or item['topics']]
    if direction_uids:
        uid_params = ','.join('?' for _ in direction_uids)
        matches = conn.execute(f'''SELECT uid,code,name_zh,name_en FROM trial_catalog_directions
            WHERE uid IN ({uid_params}) ORDER BY uid,code''', direction_uids)
        for match in matches:
            item = items[match['uid']]
            code = match['code'].upper()
            if item['topics']:
                item.setdefault('original_msc', []).append(code)
            if match['code'] in field_codes or code[:2] in prefixes:
                label = MSC_LABELS.get(code) or match['name_zh'] or match['name_en']
                item.setdefault('field_matches', []).append({'code': code, 'label': label})
    for draft in extra[start:start+size-len(items)]:
        items[draft['uid']] = dict(problemUid=draft['uid'], title=draft['title'], draft=draft,
                                   released=draft['checked'], discussions=None)
    filters = dict(q=q, paper=paper, direction=direction, year_from=year_from,
                   year_to=year_to, field=field, subfield=subfield)
    params = {key: value for key, value in filters.items() if value not in ('', None)}
    if group:
        params['group'] = group
    if size != 30:
        params['size'] = size

    def href(start=0, tab=status):
        query = dict(params)
        if tab:
            query['status'] = tab
        if start:
            query['offset'] = start
        return '/problems?' + urlencode(query) if query else '/problems'

    tabs = [(label, href(tab=key), status == key) for key, label in
            (('', '全部'), ('pending', '待核对'), ('reviewed', '人工已审'), ('discussed', '有讨论'))]
    def group_href(key):
        query = {k:v for k,v in params.items() if k!='group'}
        if key:
            query['group'] = key
        if status:
            query['status'] = status
        return '/problems?' + urlencode(query) if query else '/problems'

    groups = [(label,group_href(key),key==group) for key,label in LABELS.items()] if library else []
    return {'items': list(items.values()), 'total': total, 'groups':groups, 'group':group, 'filters': filters, 'fields': fields,
            'tabs': tabs, 'status': status, 'size': size, 'sizes': PAGE_SIZES,
            'pages': [(i // size + 1, href(i), i <= offset < i + size) for i in range(0, total, size)],
            'previous': href(max(0, offset-size)) if offset else None,
            'next': href(offset+size) if offset+size < total else None}


def reading_info(conn, uid, version):
    release = conn.execute("""SELECT date(created_at,'+8 hours') FROM trial_release_events
                              WHERE uid=? AND version=?""", (uid, version)).fetchone()
    directions = conn.execute("""SELECT upper(code) AS code, name_zh, name_en, branch_zh
                                 FROM trial_catalog_directions WHERE uid=? ORDER BY code""", (uid,)).fetchall()
    matches = conn.execute("""
        SELECT r.uid FROM trial_catalog_directions d
        JOIN trial_catalog_directions other ON d.code=other.code AND other.uid!=d.uid
        JOIN trial_releases r ON r.uid=other.uid
        WHERE d.uid=? GROUP BY r.uid ORDER BY count(*) DESC, r.uid LIMIT 3
    """, (uid,)).fetchall()
    related = [{'uid': row['uid'], 'title': edition['title']} for row in matches
               if (edition := current(conn, row['uid']))]
    discussions = conn.execute(PUBLIC_PROBLEM_LINKS + """
        AND tp.problem_uid=? ORDER BY t.last_public_activity_at DESC, tp.topic_id
    """, (uid,)).fetchall()
    expert_source = None
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='expert_rollbacks'").fetchone():
        from site_app.expert_store import edition_sources
        expert_source = edition_sources(conn,uid).get(version)
    elif conn.execute("SELECT 1 FROM sqlite_master WHERE name='expert_admissions'").fetchone():
        expert_source = conn.execute("""SELECT d.source,a.version FROM expert_admissions a
            JOIN expert_drafts d USING(uid,number) WHERE a.uid=?""",(uid,)).fetchone()
    return {'date': release[0] if release else None, 'directions': directions, 'expert_source':expert_source,
            'related': related, 'discussions': discussions}
