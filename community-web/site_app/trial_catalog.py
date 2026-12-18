"""Search the member trial's released editions and their linked paper metadata."""
from urllib.parse import urlencode
import re

from site_app.db import normalize_query
from site_app.errors import ApiError
from site_app.problem_editorial_store import digest
from site_app.research_search_l188 import _escape_like
from site_app.trial_catalog_fields import MSC_LABELS, RESEARCH_FIELDS
from site_app.trial_catalog_topics import TOPIC_ASSIGNMENTS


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
           field='', subfield=''):
    q, paper, direction = (value.strip() for value in (q, paper, direction))
    if any(year and not re.fullmatch(r'[1-9][0-9]{3}', year) for year in (year_from, year_to)):
        raise ApiError(422, 'invalid_field', '发表年份须为四位数字。')
    year_from, year_to = (int(year) if year else None for year in (year_from, year_to))
    if (max(len(q), len(paper), len(direction)) > 160 or not 0 <= offset <= 100000
            or (year_from is not None and year_to is not None and year_from > year_to)):
        raise ApiError(422, 'invalid_field', '请核对搜索字段长度和发表年份范围。')
    selected_field = RESEARCH_FIELDS.get(field)
    subfields = selected_field['subfields'] if selected_field else {}
    if (field and not selected_field) or (subfield and subfield not in subfields):
        raise ApiError(422, 'invalid_field', '请核对研究方向和子方向。')
    conditions, args = [], []
    topics = _verified_topics(conn)
    selected_subfields = {subfield} if subfield else subfields.keys()
    field_codes = {code.lower() for key in selected_subfields for code in subfields[key][1]}
    field_conditions = []
    if field_codes:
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
    if q:
        term = '%' + _escape_like(normalize_query(q)) + '%'
        conditions.append("""(r.uid LIKE ? ESCAPE '\\' OR EXISTS(
            SELECT 1 FROM search_doc d WHERE d.doc_key='problem:'||r.uid
            AND (d.normalized_title LIKE ? ESCAPE '\\' OR d.body LIKE ? ESCAPE '\\')))""")
        args.extend(('%' + _escape_like(q) + '%', term, term))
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
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    limit = 30
    total = conn.execute('SELECT count(*) FROM trial_releases r' + where, args).fetchone()[0]
    rows = conn.execute(f"""SELECT r.uid AS problemUid,e.title,r.review,
        match.title AS paper_title,match.arxiv,match.year
        FROM trial_releases r JOIN trial_editions e USING(uid,version)
        LEFT JOIN trial_catalog_papers match ON match.uid=r.uid AND match.card_id=(
            SELECT p.card_id FROM trial_catalog_papers p WHERE {citation}
            ORDER BY p.year DESC,p.card_id LIMIT 1)
        {where} ORDER BY r.uid LIMIT ? OFFSET ?""", [*paper_args, *args, limit, offset]).fetchall()
    items = {row['problemUid']: dict(row) for row in rows}
    for uid, item in items.items():
        item['topics'] = list(topics.get(uid, {}).values())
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
            if match['code'] in field_codes:
                label = MSC_LABELS.get(code) or match['name_zh'] or match['name_en']
                item.setdefault('field_matches', []).append({'code': code, 'label': label})
    filters = dict(q=q, paper=paper, direction=direction, year_from=year_from,
                   year_to=year_to, field=field, subfield=subfield)
    params = {key: value for key, value in filters.items() if value not in ('', None)}
    return {'items': list(items.values()), 'total': total, 'filters': filters, 'fields': RESEARCH_FIELDS,
            'previous': '/problems?' + urlencode({**params, 'offset': max(0, offset-limit)}) if offset else None,
            'next': '/problems?' + urlencode({**params, 'offset': offset+limit}) if offset+limit < total else None}
