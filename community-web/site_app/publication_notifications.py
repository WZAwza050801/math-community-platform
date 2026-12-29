"""Create generic reply notifications only for current public publications."""

import secrets
import re
from datetime import datetime, timezone

LEGACY_QUOTE_BODY = '有人引用了你的楼层并提出质疑。'
VISIBLE_NOTIFICATION_SQL = """(n.kind <> 'mention_stale' AND (
    NOT (n.kind IN ('reply','mention','news') OR (n.kind='legacy' AND n.body=?))
    OR EXISTS (
        SELECT 1 FROM posts p JOIN topics t ON t.id=p.topic_id
        JOIN communities c ON c.id=t.community_id
        WHERE p.topic_id=n.topic_id AND p.post_number=n.post_number AND p.state='published'
          AND t.state='published' AND t.visibility='public' AND c.visibility='public'
          AND (p.anonymous=1 OR NOT EXISTS (SELECT 1 FROM blocks b WHERE
              (b.blocker_id=n.user_id AND b.blocked_id=p.author_id)
              OR (b.blocker_id=p.author_id AND b.blocked_id=n.user_id)))
          AND NOT (n.kind='legacy' AND EXISTS (
              SELECT 1 FROM notifications modern WHERE modern.user_id=n.user_id
                AND modern.event_key='reply:' || p.id AND modern.id<>n.id
          ))
    )
))"""


def emit_reply_notifications(conn, post_id: int) -> int:
    """Run within the publishing transaction; safe to replay for the same post."""
    post = conn.execute(
        "SELECT p.id,p.topic_id,p.post_number,p.author_id,p.anonymous,p.quote_topic_id,p.quote_post_number,"
        "t.author_id AS topic_author FROM posts p JOIN topics t ON t.id=p.topic_id "
        "JOIN communities c ON c.id=t.community_id WHERE p.id=? AND p.post_number>1 "
        "AND p.state='published' AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
        (post_id,),
    ).fetchone()
    if post is None:
        return 0
    actor = post['author_id']
    recipients = {post['topic_author']: '有人回复了你的主题。'}
    news = post['topic_author'] == 'system:news' and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_watches'").fetchone()
    if news:
        recipients = {row['user_id']: '你关注的新闻有了新评论。' for row in conn.execute(
            """SELECT w.user_id FROM news_watches w JOIN news_threads m ON m.news_id=w.news_id
               JOIN news n ON n.id=m.news_id WHERE m.topic_id=? AND n.state='published'""", (post['topic_id'],))}
    if post['quote_topic_id'] and post['quote_post_number']:
        quoted = conn.execute(
            "SELECT p.author_id FROM posts p JOIN topics t ON t.id=p.topic_id "
            "JOIN communities c ON c.id=t.community_id WHERE p.topic_id=? AND p.post_number=? "
            "AND p.state='published' AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
            (post['quote_topic_id'], post['quote_post_number']),
        ).fetchone()
        if quoted is not None:
            recipients[quoted['author_id']] = '有人回复了你的新闻评论。' if news else LEGACY_QUOTE_BODY
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    inserted = 0
    for recipient, body in recipients.items():
        if recipient == actor:
            continue
        eligible = conn.execute(
            "SELECT 1 FROM users u WHERE u.forum_user_id=? AND u.closed=0 "
            "AND (?=1 OR NOT EXISTS (SELECT 1 FROM blocks b WHERE (b.blocker_id=? AND b.blocked_id=?) "
            "OR (b.blocker_id=? AND b.blocked_id=?)))",
            (recipient, post['anonymous'], recipient, actor, actor, recipient),
        ).fetchone()
        if eligible is None:
            continue
        event_key = f'reply:{post_id}'
        already = conn.execute('SELECT 1 FROM notifications WHERE user_id=? AND event_key=?',
                               (recipient, event_key)).fetchone()
        if already is not None:
            continue
        legacy = conn.execute(
            "SELECT id FROM notifications WHERE user_id=? AND kind='legacy' AND event_key IS NULL "
            "AND topic_id=? AND post_number=? AND body=? ORDER BY created_at,id LIMIT 1",
            (recipient, post['topic_id'], post['post_number'], LEGACY_QUOTE_BODY),
        ).fetchone()
        if legacy is not None:
            inserted += conn.execute("UPDATE notifications SET kind='reply',event_key=? WHERE id=? AND event_key IS NULL",
                                     (event_key, legacy['id'])).rowcount
            continue
        inserted += conn.execute(
            "INSERT INTO notifications (id,user_id,body,topic_id,post_number,created_at,kind,event_key) "
            "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(user_id,event_key) WHERE event_key IS NOT NULL DO NOTHING",
            ('ntf-' + secrets.token_hex(16), recipient, body, post['topic_id'], post['post_number'],
             stamp, 'reply', event_key),
        ).rowcount
    return inserted


_MENTION = re.compile(r'(?<![A-Za-z0-9_@])@([A-Za-z0-9-]{3,32})(?![A-Za-z0-9-])')


def _public_mentioned_handles(source: str) -> list[str]:
    from site_app.reply_visibility import RESTRICTED_MARKS, visible_source
    from site_app.textutil import parse_blocks

    handles = []
    seen = set()
    for block in parse_blocks(visible_source(source, False)):
        if block['type'] != 'paragraph':
            continue
        for item in block['inlines']:
            if any(mark in RESTRICTED_MARKS for mark in item.get('marks', [])):
                continue
            if item['type'] == 'text':
                found = (match.group(1).lower() for match in _MENTION.finditer(item['text']))
            elif item['type'] == 'link':
                match = re.fullmatch(r'@([a-z0-9-]{3,32})', item['text'])
                found = [match.group(1)] if match and item.get('href') == '/users/' + match.group(1) else []
            else:
                continue
            for handle in found:
                if handle not in seen:
                    seen.add(handle)
                    handles.append(handle)
                    if len(handles) == 50:
                        return handles
    return handles


def emit_mention_notifications(conn, post_id: int) -> int:
    """Notify public mentions at publication, without exposing restricted source."""
    from site_app.reply_visibility import visible_post_source

    post = conn.execute('SELECT p.id,p.topic_id,p.post_number,p.author_id,p.anonymous,p.source_markdown '
                        'FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id '
                        "WHERE p.id=? AND p.state='published' AND t.state='published' "
                        "AND t.visibility='public' AND c.visibility='public'", (post_id,)).fetchone()
    if post is None:
        return 0
    public_source = visible_post_source(conn, post['source_markdown'], False, post['topic_id'], post['post_number'])
    handles = _public_mentioned_handles(public_source)
    if not handles:
        return 0
    placeholders = ','.join('?' for _ in handles)
    recipients = conn.execute('SELECT u.forum_user_id FROM users u WHERE u.closed=0 AND u.forum_user_id<>? '
                              'AND u.handle IN (' + placeholders + ') '
                              'AND (?=1 OR NOT EXISTS (SELECT 1 FROM blocks b WHERE '
                              '(b.blocker_id=? AND b.blocked_id=u.forum_user_id) OR '
                              '(b.blocker_id=u.forum_user_id AND b.blocked_id=?)))',
                              (post['author_id'], *handles, post['anonymous'], post['author_id'], post['author_id'])).fetchall()
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    inserted = 0
    for row in recipients:
        recipient = row['forum_user_id']
        if conn.execute('SELECT 1 FROM notifications WHERE user_id=? AND event_key=?',
                        (recipient, f'reply:{post_id}')).fetchone():
            continue
        inserted += conn.execute(
            'INSERT INTO notifications (id,user_id,body,topic_id,post_number,created_at,kind,event_key) '
            'VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(user_id,event_key) WHERE event_key IS NOT NULL DO NOTHING',
            ('ntf-' + secrets.token_hex(16), recipient, '有人在公开讨论中提到了你。', post['topic_id'],
             post['post_number'], stamp, 'mention', f'mention:{post_id}'),
        ).rowcount
    return inserted


def emit_post_publication_notifications(conn, post_id: int) -> None:
    emit_reply_notifications(conn, post_id)
    emit_mention_notifications(conn, post_id)


def hide_removed_mentions(conn, post_id: int, source: str) -> None:
    """Keep prior receipts but hide those whose public mention was removed."""
    from site_app.reply_visibility import visible_post_source

    post = conn.execute('SELECT topic_id,post_number FROM posts WHERE id=?', (post_id,)).fetchone()
    if post is None:
        return
    public_source = visible_post_source(conn, source, False, post['topic_id'], post['post_number'])
    handles = set(_public_mentioned_handles(public_source))
    rows = conn.execute('SELECT n.id,u.handle FROM notifications n JOIN users u ON u.forum_user_id=n.user_id '
                        "WHERE n.kind='mention' AND n.event_key=?", (f'mention:{post_id}',)).fetchall()
    for row in rows:
        if row['handle'] not in handles:
            conn.execute("UPDATE notifications SET kind='mention_stale' WHERE id=? AND kind='mention'", (row['id'],))
