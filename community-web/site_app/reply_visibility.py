"""Server-side restricted-content policy shared by reading, quotes and attachments.

Three visibility modes are recognised, mirroring the B14 handlers:

* ``[replyview]…[/replyview]`` 回复后可见 — any current published reply in the topic unlocks it;
* ``[posteronly]…[/posteronly]`` 仅楼主可见 — only the topic author (and staff) unlock it;
* ``[allowviewers=a,b]…[/allowviewers]`` 指定用户可见 — only the listed handles unlock it.

Every mode also stays visible to the post author, staff and the topic author.
Parsing is fail-closed: an unbalanced, stray or mismatched tag hides the affected
text instead of exposing it.
"""

from __future__ import annotations

import json
import html
import re
from bisect import bisect_left, bisect_right
from typing import NamedTuple
from urllib.parse import quote, unquote, urlsplit

MODES = RESTRICTED_MARKS = ('replyview', 'posteronly', 'allowviewers')
MODE_LABELS = {
    'replyview': '回复后可见',
    'posteronly': '仅楼主可见',
    'allowviewers': '仅指定用户可见',
}
GENERIC_LABEL = '受限内容'

_TAG = re.compile(r'\[(/)?(replyview|posteronly|allowviewers)(?:=([^\[\]\n]{0,512}))?\]', re.IGNORECASE)
_HANDLE = re.compile(r'[a-z0-9-]{3,32}')
_ATTACHMENT_PATH = re.compile(r'/api/v1/attachments/([A-Za-z0-9_-]{1,80})/content')
_LINK_PREFIX = re.compile(r'\s*<?(?:https?://[^/\s()<>]+)?', re.IGNORECASE)
_PARAGRAPH_BREAK = re.compile(r'\n[^\S\n]*\n')
_MAX_NESTING = 32
PLACEHOLDER = '【回复后可见】'
ATTACHMENT_PLACEHOLDER = '【回复后可见的附件】'
_PLACEHOLDERS = {mode: '【' + label + '】' for mode, label in MODE_LABELS.items()}
_ATTACHMENT_PLACEHOLDERS = {mode: '【' + label + '的附件】' for mode, label in MODE_LABELS.items()}
_TOPIC_AUTHOR_KEY = '@topic-author'


class Span(NamedTuple):
    """One balanced top-level restricted span; nested tags belong to the outer mode."""

    mode: str
    viewers: tuple[str, ...]
    opening: str
    body: str
    closing: str


class Hidden(NamedTuple):
    """A span the reader may not see, kept only for placeholder selection."""

    mode: str


def has_restricted(source: str) -> bool:
    return bool(_TAG.search(source))


def restricted_modes(source: str) -> set[str]:
    return {match.group(2).lower() for match in _TAG.finditer(source)}


def parse_viewers(raw: str | None) -> tuple[str, ...]:
    """Only well-formed handles can grant access; anything else is simply ignored."""
    viewers: list[str] = []
    for part in (raw or '').split(','):
        handle = part.strip().lower()
        if _HANDLE.fullmatch(handle) and handle not in viewers:
            viewers.append(handle)
    return tuple(viewers)


def _topic_author(conn, topic_id: int, reply_cache: dict | None):
    key = (_TOPIC_AUTHOR_KEY, topic_id)
    if reply_cache is not None and key in reply_cache:
        return reply_cache[key]
    row = conn.execute('SELECT author_id FROM topics WHERE id=?', (topic_id,)).fetchone()
    value = row['author_id'] if row is not None else None
    if reply_cache is not None:
        reply_cache[key] = value
    return value


def _viewer_handle(conn, viewer) -> str | None:
    try:
        handle = viewer['handle']
    except (IndexError, KeyError):
        handle = None
    if handle:
        return str(handle).lower()
    row = conn.execute('SELECT handle FROM users WHERE forum_user_id=?', (viewer['forum_user_id'],)).fetchone()
    return row['handle'].lower() if row is not None else None


def _viewer_roles(viewer) -> list:
    try:
        roles = json.loads(viewer['roles'])
    except (TypeError, ValueError):
        return []
    return roles if isinstance(roles, list) else []


def can_reveal(conn, viewer, topic_id: int, author_id: str, mode: str = 'replyview',
               viewers: tuple[str, ...] = (), *, reply_cache: dict | None = None) -> bool:
    """Whether ``viewer`` may read a span of ``mode``.

    The optional cache is scoped to one read transaction, never shared across requests.
    """
    if viewer is None or viewer['closed']:
        return False
    if viewer['forum_user_id'] == author_id:
        return True
    if 'staff' in _viewer_roles(viewer):
        return True
    if mode == 'posteronly':
        return viewer['forum_user_id'] == _topic_author(conn, topic_id, reply_cache)
    if mode == 'allowviewers':
        handle = _viewer_handle(conn, viewer)
        return bool(handle) and handle in viewers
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


class Policy:
    """Per-read, per-author permission resolver reused across every restricted span."""

    def __init__(self, conn, viewer, topic_id: int, author_id: str, *, reply_cache: dict | None = None):
        self._conn = conn
        self._viewer = viewer
        self._topic_id = topic_id
        self._author_id = author_id
        self._reply_cache = reply_cache
        self._memo: dict[tuple[str, tuple[str, ...]], bool] = {}

    def allows(self, span) -> bool:
        key = (span.mode, tuple(span.viewers))
        if key not in self._memo:
            arguments = (self._conn, self._viewer, self._topic_id, self._author_id)
            extra = () if span.mode == 'replyview' and not span.viewers else (span.mode, span.viewers)
            if self._reply_cache is None:
                self._memo[key] = can_reveal(*arguments, *extra)
            else:
                self._memo[key] = can_reveal(*arguments, *extra, reply_cache=self._reply_cache)
        return self._memo[key]


def visibility_policy(conn, viewer, topic_id: int, author_id: str, *, reply_cache: dict | None = None):
    return Policy(conn, viewer, topic_id, author_id, reply_cache=reply_cache)


def _segments(source: str) -> list[str | Span | Hidden]:
    """Split into public text and balanced top-level spans; never raise on malformed input."""
    result: list[str | Span | Hidden] = []
    frames: list[dict] = []
    cursor = 0
    base_index: int | None = None

    def sink():
        return result if not frames else frames[-1]['pieces']

    for match in _TAG.finditer(source):
        closing = bool(match.group(1))
        mode = match.group(2).lower()
        sink().append(source[cursor:match.start()])
        cursor = match.end()
        if not closing:
            if len(frames) >= _MAX_NESTING:
                sink().append(match.group(0))
                continue
            if not frames:
                base_index = len(result)
            frames.append({'mode': mode, 'viewers': parse_viewers(match.group(3)) if mode == 'allowviewers' else (),
                           'opening': match.group(0), 'pieces': []})
            continue
        if not frames:
            # A stray closing tag is ambiguous: never expose any of the source.
            return [Hidden('replyview')]
        frame = frames.pop()
        if frame['mode'] != mode:
            # Mismatched close: hide the whole source rather than guess a boundary.
            return [Hidden('replyview')]
        span = Span(frame['mode'], frame['viewers'], frame['opening'],
                    ''.join(frame['pieces']), match.group(0))
        if frames:
            # Nested spans inherit the outer decision; keep raw markup for the renderer.
            frames[-1]['pieces'].append(span.opening + span.body + span.closing)
        else:
            result.append(span)
            base_index = None

    if frames:
        # Unclosed opening: drop everything it swallowed, keep the text before it.
        del result[base_index if base_index is not None else 0:]
        result.append(Hidden(frames[0]['mode']))
        return result
    result.append(source[cursor:])
    return result


def _allows(reveal, span) -> bool:
    """`reveal` is True/False, a Policy, or any callable deciding a single span."""
    if isinstance(reveal, bool):
        return reveal
    if isinstance(span, Hidden):
        return False
    decision = getattr(reveal, 'allows', None)
    if decision is not None:
        return decision(span)
    return bool(reveal(span))


def reveals_all(source: str, reveal) -> bool:
    if isinstance(reveal, bool):
        return reveal
    return all(_allows(reveal, part) for part in _segments(source) if not isinstance(part, str))


def _plain_segments(source: str) -> list[str]:
    """Unrestricted view: drop the tags, keep every character between them."""
    pieces: list[str] = []
    cursor = 0
    for match in _TAG.finditer(source):
        pieces.append(source[cursor:match.start()])
        cursor = match.end()
    pieces.append(source[cursor:])
    return pieces


def _flatten(source: str, reveal, *, with_tags: bool) -> list[tuple[bool, str]]:
    pieces: list[tuple[bool, str]] = []
    for part in _segments(source):
        if isinstance(part, str):
            if part:
                pieces.append((False, part))
        elif isinstance(part, Hidden) or not _allows(reveal, part):
            pieces.append((True, part.body if isinstance(part, Span) else ''))
        else:
            pieces.append((False, part.opening + part.body + part.closing if with_tags else part.body))
    return pieces


def _flatten_with_mode(source: str, reveal) -> list[tuple[bool, str, str]]:
    pieces: list[tuple[bool, str, str]] = []
    for part in _segments(source):
        if isinstance(part, str):
            if part:
                pieces.append((False, '', part))
        elif isinstance(part, Hidden) or not _allows(reveal, part):
            pieces.append((True, part.mode, ''))
        else:
            pieces.append((False, part.mode, part.opening + part.body + part.closing))
    return pieces


def visible_source(source: str, reveal) -> str:
    if reveal is True:
        return ''.join(_plain_segments(source))
    return ''.join(_PLACEHOLDERS.get(mode, '【' + GENERIC_LABEL + '】') if hidden else text
                   for hidden, mode, text in _flatten_with_mode(source, reveal))


def quote_segments(source: str, reveal) -> list[str]:
    if reveal is True:
        return [part for part in _plain_segments(source) if part]
    return [text for hidden, text in _flatten(source, reveal, with_tags=False) if not hidden and text]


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


def _restriction_mode(source: str) -> str | None:
    modes = restricted_modes(source)
    return next(iter(modes)) if len(modes) == 1 else None


def visible_post_source(conn, source: str, reveal, topic_id: int, post_number: int, files=None) -> str:
    visible = visible_source(source, reveal)
    if not has_restricted(source) or reveals_all(source, reveal):
        return visible
    mode = _restriction_mode(source)
    return _redact_attachment_paths(
        visible, files if files is not None else _attached_files(conn, topic_id, post_number),
        _ATTACHMENT_PLACEHOLDERS.get(mode, '【' + GENERIC_LABEL + '中的附件】'))


def visible_quote_segments(conn, source: str, reveal, topic_id: int, post_number: int) -> list[str]:
    if not has_restricted(source) or reveals_all(source, reveal):
        return quote_segments(source, reveal)
    files = _attached_files(conn, topic_id, post_number)
    if not files:
        return quote_segments(source, reveal)
    sentinel = '\x00community-hidden-segment\x00'
    while sentinel in source:
        sentinel += '\x00'
    joined = ''.join(sentinel if hidden else text for hidden, text in _flatten(source, reveal, with_tags=False))
    return [part for part in _redact_attachment_paths(joined, files, sentinel).split(sentinel) if part]


def restriction_spans(source: str) -> list[Span]:
    """Balanced top-level restricted spans, for all-or-nothing decisions like attachments."""
    return [part for part in _segments(source) if isinstance(part, Span)]
