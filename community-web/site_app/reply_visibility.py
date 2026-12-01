"""Server-side reply-to-view policy shared by reading, quotes and attachments."""

from __future__ import annotations

import json
import html
import re
from bisect import bisect_left, bisect_right
from urllib.parse import quote, unquote, urlsplit

_TAG = re.compile(r'\[(/?)replyview\]', re.IGNORECASE)
_ATTACHMENT_PATH = re.compile(r'/api/v1/attachments/([A-Za-z0-9_-]{1,80})/content')
_LINK_PREFIX = re.compile(r'\s*<?(?:https?://[^/\s()<>]+)?', re.IGNORECASE)
_PARAGRAPH_BREAK = re.compile(r'\n[^\S\n]*\n')
PLACEHOLDER = '【回复后可见】'
ATTACHMENT_PLACEHOLDER = '【回复后可见的附件】'


def has_restricted(source: str) -> bool:
    return bool(_TAG.search(source))


def can_reveal(conn, viewer, topic_id: int, author_id: str, *, reply_cache: dict | None = None) -> bool:
    """Optional cache is scoped to one read transaction, never shared across requests."""
    if viewer is None or viewer['closed']:
        return False
    if viewer['forum_user_id'] == author_id:
        return True
    try:
        roles = json.loads(viewer['roles'])
    except (TypeError, ValueError):
        roles = []
    if isinstance(roles, list) and 'staff' in roles:
        return True
    key = (viewer['forum_user_id'], topic_id)
    if reply_cache is not None and key in reply_cache:
        return reply_cache[key]
    revealed = conn.execute(
        "SELECT 1 FROM posts WHERE topic_id=? AND post_number>1 AND author_id=? AND state='published' LIMIT 1",
        (topic_id, viewer['forum_user_id']),
    ).fetchone() is not None
    if reply_cache is not None:
        reply_cache[key] = revealed
    return revealed


def _segments(source: str, reveal: bool) -> list[str | None]:
    result: list[str | None] = []
    depth = 0
    cursor = 0
    for match in _TAG.finditer(source):
        if depth == 0 or reveal:
            result.append(source[cursor:match.start()])
        if not match.group(1):
            if depth == 0 and not reveal:
                result.append(None)
            depth += 1
        else:
            if depth == 0:
                # A stray closing tag is ambiguous: never expose any of the source.
                return [None] if not reveal else _TAG.split(source)[::2]
            depth -= 1
        cursor = match.end()
    if depth == 0 or reveal:
        result.append(source[cursor:])
    return result


def visible_source(source: str, reveal: bool) -> str:
    return ''.join(PLACEHOLDER if part is None else part for part in _segments(source, reveal))


def quote_segments(source: str, reveal: bool) -> list[str]:
    return [part for part in _segments(source, reveal) if isinstance(part, str) and part]


def _redact_attachment_paths(source: str, files, replacement: str = ATTACHMENT_PLACEHOLDER) -> str:
    if not files:
        return source
    identifiers = {item['id'] for item in files}
    matches = [(match.start(), match.end(), True) for match in _ATTACHMENT_PATH.finditer(source)
               if match.group(1) in identifiers]
    folded = source.casefold()
    has_percent = '%' in source
    for item in files:
        identifier = item['id']
        if re.fullmatch(r'[A-Za-z0-9_-]{6,80}', identifier) and (has_percent or identifier.casefold() in folded):
            encoded = (''.join('(?:' + re.escape(char) + '|%' + format(ord(char), '02x') + ')'
                               for char in identifier) if has_percent else re.escape(identifier))
            pattern = re.compile(encoded, re.IGNORECASE)
            matches.extend((match.start(), match.end(), False) for match in pattern.finditer(source))
        name = item['name'] or ''
        if len(name) >= 3 and '.' in name:
            variants = {name, quote(name, safe=''), html.escape(name, quote=True)}
            for variant in variants:
                if variant.casefold() not in folded:
                    continue
                pattern = re.compile(r'(?<![A-Za-z0-9_.-])' + re.escape(variant) + r'(?![A-Za-z0-9_.-])', re.IGNORECASE)
                matches.extend((match.start(), match.end(), False) for match in pattern.finditer(source))
    breaks = list(_PARAGRAPH_BREAK.finditer(source))
    break_starts = [item.start() for item in breaks]
    break_ends = [item.end() for item in breaks]
    intervals = []
    for start, end, path_match in matches:
        previous = bisect_right(break_ends, start) - 1
        following = bisect_left(break_starts, end)
        paragraph_start = break_ends[previous] if previous >= 0 else 0
        paragraph_end = break_starts[following] if following < len(breaks) else len(source)
        label_end = source.rfind('](', paragraph_start, start)
        prefix = source[label_end + 2:start] if label_end >= 0 else ''
        link_target = bool(label_end >= 0 and path_match and _LINK_PREFIX.fullmatch(prefix))
        if label_end >= 0 and not path_match:
            try:
                decoded = html.unescape(unquote(prefix)).strip().removeprefix('<')
                parsed = urlsplit(decoded)
                link_target = parsed.path.endswith('/api/v1/attachments/') and parsed.scheme in {'', 'http', 'https'}
            except ValueError:
                link_target = False
        if link_target:
            close = source.find(')', end, paragraph_end)
            depth = 0
            opening = None
            for index in range(label_end - 1, paragraph_start - 1, -1):
                char = source[index]
                if char not in '[]':
                    continue
                backslashes = 0
                slash_index = index - 1
                while slash_index >= paragraph_start and source[slash_index] == '\\':
                    backslashes += 1
                    slash_index -= 1
                if backslashes % 2:
                    continue
                if char == ']':
                    depth += 1
                elif depth:
                    depth -= 1
                else:
                    opening = index
                    break
            if opening is not None and close >= 0:
                start = opening - 1 if opening > paragraph_start and source[opening - 1] == '!' else opening
                end = close + 1
        intervals.append((start, end))
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    pieces = []
    cursor = 0
    for start, end in merged:
        pieces.extend((source[cursor:start], replacement))
        cursor = end
    pieces.append(source[cursor:])
    return ''.join(pieces)


def _attached_files(conn, topic_id: int, post_number: int):
    return conn.execute('SELECT id,name FROM attachments WHERE topic_id=? AND post_number=?',
                        (topic_id, post_number)).fetchall()


def visible_post_source(conn, source: str, reveal: bool, topic_id: int, post_number: int, files=None) -> str:
    visible = visible_source(source, reveal)
    if reveal or not has_restricted(source):
        return visible
    return _redact_attachment_paths(visible, files if files is not None else _attached_files(conn, topic_id, post_number))


def visible_quote_segments(conn, source: str, reveal: bool, topic_id: int, post_number: int) -> list[str]:
    parts = quote_segments(source, reveal)
    if reveal or not has_restricted(source):
        return parts
    files = _attached_files(conn, topic_id, post_number)
    if not files:
        return parts
    sentinel = '\x00community-hidden-segment\x00'
    while sentinel in source:
        sentinel += '\x00'
    joined = ''.join(sentinel if part is None else part for part in _segments(source, False))
    return [part for part in _redact_attachment_paths(joined, files, sentinel).split(sentinel) if part]
