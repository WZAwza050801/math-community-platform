"""HTML presentation of the campus news archive, using the existing public read model."""
from math import ceil
from urllib.parse import urlencode
import json

from site_app.errors import ApiError
from site_app.floor_links import floor_path
from site_app.news_feed import SUBJECTS
from site_app.read_api import NEWS_KINDS, NEWS_PERIODS
from site_app.textutil import parse_blocks, render_blocks
from site_app.trial_catalog import RESEARCH_FIELDS, _verified_topics
from site_app.trial_editions import current


FIELDS = {**{key: value['label'] for key, value in RESEARCH_FIELDS.items()},
          **{f'math.{key}': label for key, label in SUBJECTS.items()}}
TABS = {'latest': '最新', 'hot': '热门排行', 'personal': '为你推荐', 'week': '本周', 'all': '全部'}


def direct_fields(row):
    if row['id'].startswith('arxiv-'):
        return {key for key, label in FIELDS.items() if key.startswith('math.') and
                row['body'].startswith(f'研究方向　{label}（{key}）')}
    return {key for key, label in FIELDS.items() if label in row['title'] or label in row['summary']}


def select_field(conn, rows, field, include_problems):
    if field not in FIELDS:
        raise ApiError(422, 'invalid_field', '请选择有效的新闻领域。')
    labelled = {row['id'] for row in rows if field in direct_fields(row)}
    if field.startswith('math.') or not include_problems:
        return [row for row in rows if row['id'] in labelled]
    subfields = RESEARCH_FIELDS[field]['subfields']
    matches = {uid for uid, topics in _verified_topics(conn).items() if topics.keys() & subfields.keys()}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_catalog_directions'").fetchone():
        codes = {code.lower() for _, group in subfields.values() for code in group}
        matches.update(uid for uid, code in conn.execute('SELECT uid,code FROM trial_catalog_directions')
                       if code in codes)
    linked = [(row, matches.intersection(json.loads(row['problem_uids']))) for row in rows]
    candidates = {uid for _, ids in linked for uid in ids}
    visible = {uid for uid in candidates if current(conn, uid)}
    return [row for row, ids in linked if row['id'] in labelled or ids & visible]


def archive_links(period, date, kind, field, cursor, next_cursor):
    filters = {'date': date} if date else {'period': period}
    if kind != 'all':
        filters['kind'] = kind
    if field:
        filters['field'] = field
    choices = {k: v for k, v in filters.items() if k in ('kind', 'field')}
    tabs = {key: '/news?' + urlencode({'period': key, **choices}) for key in TABS}
    query = dict(filters)
    if cursor:
        query['cursor'] = cursor
    return {'tabs': TABS, 'tabLinks': tabs, 'fields': FIELDS, 'field': field,
            'periods': {'latest': '最新', **NEWS_PERIODS}, 'kinds': NEWS_KINDS,
            'detailQuery': '' if query == {'period': 'latest'} else '?' + urlencode(query),
            'next_url': '/news?' + urlencode({**filters, 'cursor': next_cursor}) if next_cursor else None}


def article_context(item, params):
    filters = {key: params[key] for key in ('period', 'date', 'kind', 'field', 'cursor') if params.get(key)}
    discussion = item['discussion']
    discussion_url = None
    if discussion:
        number = discussion['postNumber']
        discussion_url = (floor_path(discussion['topicId'], number) if number
                          else f"/discussions/{discussion['topicId']}?window=1")
    summary = item['summary'].strip()
    body = item['body'].strip()
    if summary and not body.startswith(summary):
        body = summary + '\n\n' + body
    # Feed metadata is plain text. Only the editorial body uses the site's rich text renderer.
    return {'item': item, 'articleHtml': None if item['automatic'] else render_blocks(parse_blocks(body)),
            'feedLines': body.splitlines() if item['automatic'] else [],
            'minutes': max(1, ceil(len(body) / 400)), 'discussionUrl': discussion_url,
            'backUrl': '/news?' + urlencode(filters) if filters else '/news'}
