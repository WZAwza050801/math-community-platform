"""Public discussion windows; legacy full-detail reads remain unchanged."""

from __future__ import annotations

import re
from urllib.parse import urlencode

from site_app.errors import ApiError
from site_app.floor_links import floor_path
from site_app.read_api import _post_payload, _public_topic, _topic_problems, _topic_summary, page_indexes


def discussion_window(conn, origin, topic_id, *, post_number=None, after=None, before=None,
                      order='oldest', author='all', limit=20, forum_ok=True, viewer=None, include_research=True,
                      page_links=None):
    if not forum_ok:
        raise ApiError(503, 'forum_unavailable', '讨论暂时不能核对，请稍后再试。')
    if (not 1 <= topic_id <= 9223372036854775807 or order not in {'oldest', 'newest'} or not 1 <= limit <= 50 or
            sum(value is not None for value in (post_number, after, before)) > 1 or
            any(value is not None and not 1 <= value <= 9223372036854775807 for value in (post_number, after, before))):
        raise ApiError(422, 'invalid_field', '楼层窗口参数无效。')
    topic = _public_topic(conn, topic_id)
    if topic is None:
        raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')

    author_id = None
    reset = False
    if author == 'op':
        opening = conn.execute('SELECT anonymous FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()
        if opening and opening['anonymous']:
            author, reset = 'all', True
        else:
            author_id = topic['author_id']
    elif author != 'all':
        if not re.fullmatch(r'[a-z0-9-]{3,32}', author):
            raise ApiError(422, 'invalid_field', '作者筛选无效。')
        user = conn.execute('SELECT forum_user_id FROM users WHERE handle=? AND closed=0', (author,)).fetchone()
        if user is None:
            raise ApiError(422, 'invalid_field', '作者筛选无效。')
        author_id = user['forum_user_id']

    target_state = None
    if post_number is not None:
        target = conn.execute('SELECT state,author_id,anonymous FROM posts WHERE topic_id=? AND post_number=?',
                              (topic_id, post_number)).fetchone()
        target_state = 'missing' if target is None else 'visible' if target['state'] == 'published' else 'withdrawn'
        if (target_state == 'visible' and author_id is not None
                and (target['author_id'] != author_id or target['anonymous'])):
            author, author_id, reset = 'all', None, True

    where = "p.topic_id=? AND p.state='published'"
    parameters = [topic_id]
    if author_id is not None:
        # W8-04：任何按账号筛选（含「只看楼主」）都不返回匿名楼层，否则等于替读者完成跨楼追踪。
        where += ' AND p.author_id=? AND p.anonymous=0'
        parameters.append(author_id)
    direction = 'ASC' if order == 'oldest' else 'DESC'
    reverse = 'DESC' if direction == 'ASC' else 'ASC'
    forward_op = '>' if direction == 'ASC' else '<'
    backward_op = '<' if direction == 'ASC' else '>'
    projection = """SELECT p.*, u.handle AS author_handle, u.nickname AS author_nickname,
        (SELECT COUNT(*) FROM likes l WHERE l.topic_id=p.topic_id AND l.post_number=p.post_number) AS like_count,
        (SELECT COUNT(*) FROM post_corrections c WHERE c.post_id=p.id AND c.state='published') AS correction_count
        FROM posts p JOIN users u ON u.forum_user_id=p.author_id WHERE """

    def select(bound, op, sorting, count):
        clause = where + (' AND p.post_number ' + op + ' ?' if bound is not None else '')
        values = parameters + ([bound] if bound is not None else []) + [count]
        return conn.execute(projection + clause + ' ORDER BY p.post_number ' + sorting + ' LIMIT ?', values).fetchall()

    if post_number is not None:
        prior = select(post_number, backward_op, reverse, limit // 2)
        inclusive = '>=' if direction == 'ASC' else '<='
        later = select(post_number, inclusive, direction, limit - len(prior))
        if len(prior) + len(later) < limit:
            prior = select(post_number, backward_op, reverse, limit - len(later))
        rows = list(reversed(prior)) + later
    elif before is not None:
        rows = list(reversed(select(before, backward_op, reverse, limit)))
    else:
        rows = select(after, forward_op, direction, limit)

    def exists(bound, op):
        return bool(conn.execute('SELECT 1 FROM posts p JOIN users u ON u.forum_user_id=p.author_id WHERE ' +
                                 where + ' AND p.post_number ' + op + ' ? LIMIT 1', parameters + [bound]).fetchone())

    def href(**extra):
        query = {'window': '1', 'order': order, 'author': author, **extra}
        return f'/discussions/{topic_id}?' + urlencode(query)

    previous = href(before=rows[0]['post_number']) if rows and exists(rows[0]['post_number'], backward_op) else None
    following = href(after=rows[-1]['post_number']) if rows and exists(rows[-1]['post_number'], forward_op) else None
    latest = conn.execute('SELECT MAX(p.post_number) FROM posts p JOIN users u ON u.forum_user_id=p.author_id WHERE ' + where,
                          parameters).fetchone()[0]

    if page_links is not None and rows and (previous or following):
        # Page boundaries are visible floors in the chosen order, not consecutive floor numbers.
        source = ' FROM posts p JOIN users u ON u.forum_user_id=p.author_id WHERE ' + where
        total, start = conn.execute(
            f'SELECT count(*), sum(p.post_number {backward_op} ?)' + source,
            [rows[0]['post_number'], *parameters]).fetchone()
        indexes = page_indexes(start // limit, (total - 1) // limit)
        for index in indexes:
            if index == 0:
                url = href()
            else:
                bound = conn.execute('SELECT p.post_number' + source + f' ORDER BY p.post_number {direction} LIMIT 1 OFFSET ?',
                                     [*parameters, index * limit - 1]).fetchone()[0]
                url = href(after=bound)
            page_links.append((index + 1, url, start == index * limit))

    attachments = {}
    if rows:
        floor_numbers = [row['post_number'] for row in rows]
        placeholders = ','.join('?' for _ in floor_numbers)
        for item in conn.execute('SELECT id,post_number,name,media_type,state,length(content) AS size FROM attachments '
                                 "WHERE topic_id=? AND post_number IN (" + placeholders + ') ORDER BY id',
                                 [topic_id, *floor_numbers]):
            valid_id = bool(re.fullmatch(r'[A-Za-z0-9_-]{1,80}', item['id']))
            attachments.setdefault(item['post_number'], []).append({
                'id': item['id'], 'name': item['name'], 'mediaType': item['media_type'], 'size': item['size'],
                'contentPath': f"/api/v1/attachments/{item['id']}/content", '_state': item['state'] if valid_id else 'invalid'})
    reply_cache = {}
    posts = [_post_payload(conn, row, origin, attachments.get(row['post_number'], []), viewer, reply_cache=reply_cache) for row in rows]
    for post in posts:
        post['publicUrl'] = origin + floor_path(topic_id, post['postNumber'])
        quote_ref = post.get('quoteRef')
        if quote_ref and quote_ref['state'] == 'visible':
            quote_ref['publicUrl'] = origin + floor_path(quote_ref['topicId'], quote_ref['postNumber'])
    return {
        'topic': _topic_summary(topic, origin),
        'posts': posts,
        'targetPostNumber': post_number, 'targetState': target_state,
        'problemUids': _topic_problems(conn, topic_id) if include_research else [],
        'order': order, 'author': author, 'filterReset': reset, 'previousHref': previous, 'nextHref': following,
        'firstHref': href(), 'latestHref': href(postNumber=latest) + f'#post-{latest}' if latest is not None else None,
    }
