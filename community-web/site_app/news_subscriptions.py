"""Opt-in campus news alerts, emitted in the transaction that creates floor one."""
import json
from urllib.parse import quote

from site_app.campus_news import FIELDS, direct_fields, select_field
from site_app.errors import ApiError


def preferences(conn, user):
    selected = sorted(r[0] for r in conn.execute(
        'SELECT field FROM news_subscriptions WHERE user_id=?', (user['forum_user_id'],)))
    return dict(selected=selected, previous=','.join(selected), csrf=user['csrf'])


def fields_for(conn, row):
    # Preserve the feed's primary classification. Editorial items can span fields.
    codes = direct_fields(row)
    if json.loads(row['problem_uids']):
        for code in FIELDS:
            if not code.startswith('math.') and select_field(conn, [row], code, True):
                codes.add(code)
    return sorted(codes)


def notify(conn, row, topic):
    if not conn.execute('SELECT 1 FROM news_subscriptions LIMIT 1').fetchone():
        return
    fields = fields_for(conn, row)
    if not fields:
        return
    marks = ','.join('?' for _ in fields)
    conn.execute(f"""INSERT INTO notifications(id,user_id,body,topic_id,post_number,created_at,kind,event_key)
        SELECT 'ntf-' || lower(hex(randomblob(16))), recipient, '你订阅的研究方向有新文章。', ?, 1,
               strftime('%Y-%m-%dT%H:%M:%SZ','now'), 'news', ?
        FROM (SELECT DISTINCT s.user_id AS recipient FROM news_subscriptions s
              JOIN users u ON u.forum_user_id=s.user_id AND u.closed=0 WHERE s.field IN ({marks}))
        WHERE true ON CONFLICT(user_id,event_key) WHERE event_key IS NOT NULL DO NOTHING""",
        (topic, f'news-field:{topic}', *fields))


def update(conn, user, form):
    actor = user['forum_user_id']
    mode = form.get('mode')
    if mode == 'replace':
        if form.get('previous') != preferences(conn, user)['previous']:
            raise ApiError(409, 'changed', '订阅已在其他页面更新，请刷新后重试。')
        selected = {k[6:] for k in form if k.startswith('field:')}
        if selected - FIELDS.keys():
            raise ApiError(422, 'invalid_field', '请选择已有研究方向。')
        conn.execute('DELETE FROM news_subscriptions WHERE user_id=?', (actor,))
        conn.executemany('INSERT INTO news_subscriptions(user_id,field) VALUES(?,?)',
                         [(actor, code) for code in selected])
        return '/news?updated=1#subscriptions'
    field = form.get('field')
    if mode not in ('follow', 'unfollow') or not isinstance(field, str) or field not in FIELDS:
        raise ApiError(422, 'invalid_field', '请选择已有研究方向。')
    slug = form.get('slug')
    if not isinstance(slug, str):
        raise ApiError(422, 'invalid_field', '缺少新闻。')
    from site_app.read_api import news_source_href
    row = conn.execute("SELECT * FROM news WHERE slug=? AND state='published'", (slug,)).fetchone()
    if not row or not row['source_name'] or not news_source_href(row['source_url']) or field not in fields_for(conn, row):
        raise ApiError(404, 'not_found', '新闻已撤下或方向已变更。')
    if mode == 'follow':
        conn.execute('INSERT INTO news_subscriptions VALUES(?,?) ON CONFLICT DO NOTHING', (actor, field))
    else:
        conn.execute('DELETE FROM news_subscriptions WHERE user_id=? AND field=?', (actor, field))
    return '/news/' + quote(slug, safe='') + '#article-fields'
