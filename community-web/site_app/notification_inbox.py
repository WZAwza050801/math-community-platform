"""Viewer-scoped notification filtering with current visibility checks."""
import re

from site_app.errors import ApiError
from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL

KINDS = {'all', 'reply', 'mention', 'review', 'system', 'problem', 'news'}


def inbox_page(conn, user_id: str, kind: str, unread: bool, after: str, limit: int = 30):
    if kind not in KINDS or (after and not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', after)):
        raise ApiError(422, 'invalid_field', '通知筛选条件无效。')
    anchor = None
    if after:
        anchor = conn.execute('SELECT n.created_at,n.id FROM notifications n WHERE n.user_id=? AND n.id=? AND '
                              + VISIBLE_NOTIFICATION_SQL, (user_id, after, LEGACY_QUOTE_BODY)).fetchone()
        if anchor is None:
            raise ApiError(409, 'cursor_expired', '通知列表已变化，请返回第一页。')
    where = 'n.user_id=? AND ' + VISIBLE_NOTIFICATION_SQL
    params = [user_id, LEGACY_QUOTE_BODY]
    if kind == 'system':
        where += " AND n.kind NOT IN ('reply','mention','review','news')"
    elif kind == 'mention':
        where += " AND (n.kind='mention' OR n.event_key GLOB 'space-mention:*')"
    elif kind == 'problem':
        where += " AND (n.event_key GLOB 'trial-correction:*' OR n.event_key GLOB 'trial-release:*')"
    elif kind != 'all':
        where += ' AND n.kind=?'
        params.append(kind)
    if unread:
        where += ' AND n.read_at IS NULL'
    if anchor:
        where += ' AND (n.created_at,n.id)<(?,?)'
        params.extend((anchor['created_at'], anchor['id']))
    rows = conn.execute('SELECT n.* FROM notifications n WHERE ' + where +
                        ' ORDER BY n.created_at DESC,n.id DESC LIMIT ?', (*params, limit + 1)).fetchall()
    return rows[:limit], rows[limit - 1]['id'] if len(rows) > limit else None


def unread_count(conn, user_id: str) -> int:
    return conn.execute('SELECT COUNT(*) FROM notifications n WHERE n.user_id=? AND n.read_at IS NULL AND '
                        + VISIBLE_NOTIFICATION_SQL, (user_id, LEGACY_QUOTE_BODY)).fetchone()[0]
