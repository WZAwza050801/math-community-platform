"""Resolve inline floor references under the reader's current permissions."""
from __future__ import annotations

from site_app.anonymity import ANONYMOUS_NICKNAME
from site_app.floor_links import floor_path
from site_app.reply_visibility import can_reveal, has_restricted, visible_quote_segments

MAX_INLINE_QUOTES = 32


def _reveal_for(conn, viewer, target, reply_cache):
    """One permission decision per (mode, allowlist) for the whole quoted floor."""
    if not has_restricted(target['source_markdown']):
        return True
    decisions = {}

    def allow(span):
        key = (span.mode, span.viewers)
        if key not in decisions:
            arguments = (conn, viewer, target['topic_id'], target['author_id'])
            extra = () if span.mode == 'replyview' and not span.viewers else (span.mode, span.viewers)
            if reply_cache is None:
                decisions[key] = can_reveal(*arguments, *extra)
            else:
                decisions[key] = can_reveal(*arguments, *extra, reply_cache=reply_cache)
        return decisions[key]

    return allow


def resolve_inline_quotes(conn, blocks: list[dict], viewer, *, forum_ok: bool = True, reply_cache=None) -> list[dict]:
    items = [item for block in blocks if block['type'] == 'paragraph'
             for item in block['inlines'] if item.get('floorQuote')]
    if not items:
        return blocks
    pairs = list(dict.fromkeys((item['floorQuote']['topicId'], item['floorQuote']['postNumber'])
                               for item in items[:MAX_INLINE_QUOTES]))
    targets = {}
    if forum_ok and pairs:
        where = ' OR '.join('(p.topic_id=? AND p.post_number=?)' for _ in pairs)
        params = [number for pair in pairs for number in pair]
        rows = conn.execute(
            'SELECT p.topic_id,p.post_number,p.version,p.state,p.source_markdown,p.created_at,p.author_id,p.anonymous,'
            'u.nickname FROM posts p JOIN users u ON u.forum_user_id=p.author_id '
            'JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id '
            "WHERE p.state='published' AND t.state='published' AND t.visibility='public' "
            "AND c.visibility='public' AND (" + where + ')', params).fetchall()
        targets = {(row['topic_id'], row['post_number']): row for row in rows}
    excerpt_cache = {}
    for index, item in enumerate(items):
        reference = item['floorQuote']
        target = targets.get((reference['topicId'], reference['postNumber']))
        item.pop('href', None)
        if index >= MAX_INLINE_QUOTES:
            item.update(type='text', text='【引用数量过多，未显示】')
        elif not forum_ok:
            item.update(type='text', text='【引用暂时无法核对】')
        elif target is None:
            item.update(type='text', text='【引用来源已撤下或不可用】')
        else:
            # W8-04：匿名楼的行内引用与讨论页、通知、深链接共用同一枚匿名标识。
            anonymous = bool(target['anonymous'])
            nickname = ANONYMOUS_NICKNAME if anonymous else target['nickname']
            title = f"引用 {nickname} · {target['created_at']} · 第 {target['post_number']} 楼"
            if target['version'] != reference['version']:
                title += '：原楼内容已变化，请查看原楼'
            else:
                key = (target['topic_id'], target['post_number'])
                if key not in excerpt_cache:
                    parts = visible_quote_segments(conn, target['source_markdown'],
                                                   _reveal_for(conn, viewer, target, reply_cache),
                                                   target['topic_id'], target['post_number'])
                    excerpt_cache[key] = next((line.strip()[:80] for part in parts
                                               for line in part.splitlines() if line.strip()), '')
                excerpt = excerpt_cache[key]
                if excerpt:
                    title += '：' + excerpt
            item.update(type='link', text=title, href=floor_path(target['topic_id'], target['post_number']))
    return blocks
