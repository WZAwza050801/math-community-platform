"""检索归一、正文分块和转义后的 HTML。"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from bisect import bisect_left, bisect_right
from urllib.parse import parse_qs, urlsplit

from markdown_it import MarkdownIt
from markdown_it.rules_block.table import escapedSplit, mdTrim
from markdown_it.rules_inline.backticks import backtick
from markdown_it.token import Token
from site_app.emoji import EMOJI

_FENCE_PATTERN = (
    r'(?m:^[ ]{0,3})(?P<backtick_run>`{3,})(?!`)[^`\n]*\n(?P<backtick_fence>.*?)'
    r'(?:(?m:^[ ]{0,3})(?P=backtick_run)`*[ \t]*(?=\n|$)|\Z)'
    r'|(?m:^[ ]{0,3})(?P<tilde_run>~{3,})(?!~)[^\n]*\n(?P<tilde_fence>.*?)'
    r'(?:(?m:^[ ]{0,3})(?P=tilde_run)~*[ \t]*(?=\n|$)|\Z)'
)
_CONTENT_TOKEN = re.compile(
    _FENCE_PATTERN + r'|```[a-zA-Z0-9]*\n(?P<fence>.*?)```'
    r'|(?<!`)(?P<inline_run>`+)(?!`)'
    r'|\$\$(?P<formula>.+?)\$\$', re.S)
_CODE_BOUNDARY = re.compile(_FENCE_PATTERN + r'|`+|\n[^\S\n]*\n', re.S)
_STYLE_OPEN = re.compile(r'\[(align|size|color)=([^\]\n]{1,16})\]')
_RESTRICT_TAG = re.compile(r'\[(/)?(replyview|posteronly|allowviewers)(?:=([^\[\]\n]{0,512}))?\]', re.IGNORECASE)
_REPLYVIEW_TAG = _RESTRICT_TAG
_RESTRICTED_MARKS = ('replyview', 'posteronly', 'allowviewers')
_RESTRICT_LABELS = {'replyview': '回复后可见', 'posteronly': '仅楼主可见', 'allowviewers': '仅指定用户可见'}
_MEDIA_OPEN = re.compile(r'\[(video|audio|bili)\]')
_EMOJI_TOKEN = re.compile(r':emoji\[([a-z0-9-]{1,80})\]:')
_FLOOR_QUOTE_TOKEN = re.compile(r':floor\[([1-9][0-9]{0,18}):([1-9][0-9]{0,18}):([1-9][0-9]{0,18})\]:')
_CJK_URL_BOUNDARY = re.compile(r'[，。！？；：、（）【】《》「」『』“”‘’]')
_HTTP_CANDIDATE = re.compile(r'https?://', re.IGNORECASE)
_HTTP_PROSE_RUN = re.compile(r'https?://[^\s<>，。！？；：、（）【】《》「」『』“”‘’]*', re.IGNORECASE)
_MAX_AUTOLINK_CANDIDATES = 256
_SIMPLE_LIST_LINE = re.compile(r'(?m)^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])[ \t]+\S')
_LIST_EXTENSION_TAG = re.compile(
    r'\[(?:(/)?(replyview|posteronly|allowviewers|u)'
    r'|(allowviewers|align|size|color)=[^\]\n]{0,512}'
    r'|/(align|size|color))\]',
    re.IGNORECASE)


def _bili_reference(value: str) -> tuple[str, str, int] | None:
    if len(value) > 2048 or '\\' in value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme or parsed.netloc:
            if (parsed.scheme not in {'http', 'https'} or parsed.hostname not in {'www.bilibili.com', 'm.bilibili.com', 'bilibili.com'}
                    or parsed.username is not None or parsed.password is not None or parsed.port is not None):
                return None
            identity = re.fullmatch(r'/video/((?:BV[0-9A-Za-z]{10})|(?:[aA][vV][1-9][0-9]{0,15}))/?', parsed.path)
        else:
            identity = re.fullmatch(r'((?:BV[0-9A-Za-z]{10})|(?:[aA][vV][1-9][0-9]{0,15}))', parsed.path)
        if not identity or parsed.fragment:
            return None
        query = parse_qs(parsed.query, keep_blank_values=True)
        pages = query.get('p', ['1'])
        if len(pages) != 1 or not re.fullmatch(r'[1-9][0-9]{0,3}', pages[0]):
            return None
        number = identity.group(1)
        return ('bvid', number, int(pages[0])) if number.startswith('BV') else ('aid', number[2:], int(pages[0]))
    except ValueError:
        return None


def _inside_bare_url(state):
    # Linkification runs after inline parsing; keep recognized URL text together.
    cache = state.env.setdefault('_community_url_spans', {})
    spans = cache.get(state.src)
    if spans is None:
        spans = []
        for candidate in _HTTP_PROSE_RUN.finditer(state.src):
            text = candidate.group()
            if ':emoji[' not in text and ':floor[' not in text and '$' not in text:
                continue
            for match in state.md.linkify.match(text) or []:
                spans.append((candidate.start() + match.index, candidate.start() + match.last_index))
        cache[state.src] = spans
    index = bisect_right(spans, (state.pos, state.posMax + 1)) - 1
    return index >= 0 and state.pos < spans[index][1]


def _inline_emoji(state, silent):
    match = _EMOJI_TOKEN.match(state.src, state.pos, state.posMax)
    if not match or match.group(1) not in EMOJI or _inside_bare_url(state):
        return False
    if not silent:
        token = state.push('community_emoji', '', 0)
        token.meta = {'id': match.group(1)}
    state.pos = match.end()
    return True


def _inline_floor_quote(state, silent):
    if state.linkLevel or state.src[state.pos:state.pos + 7] != ':floor[':
        return False
    if _inside_bare_url(state):
        return False
    match = _FLOOR_QUOTE_TOKEN.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    topic_id, post_number, version = map(int, match.groups())
    if max(topic_id, post_number, version) > 9223372036854775807:
        return False
    if not silent:
        token = state.push('community_floor_quote', '', 0)
        token.content = match.group(0)
        token.meta = {'topicId': topic_id, 'postNumber': post_number, 'version': version}
    state.pos = match.end()
    return True


def _inline_media(state, silent):
    match = _MEDIA_OPEN.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    kind = match.group(1)
    closing = f'[/{kind}]'
    end = state.src.find(closing, match.end(), min(state.posMax, match.end() + 2049))
    if end < 0:
        return False
    value = state.src[match.end():end].strip()
    if kind == 'bili':
        ref = _bili_reference(value)
        if not ref:
            return False
        field, number, page = ref
        original_id = number if field == 'bvid' else 'av' + number
        href = f'https://www.bilibili.com/video/{original_id}?p={page}'
        title = f'B站视频 {original_id} 第 {page} P'
    else:
        if not _safe_external_href(value):
            return False
        href = value
        title = '视频' if kind == 'video' else '音频'
    if not silent:
        token = state.push('community_media', '', 0)
        token.meta = {'type': 'link', 'text': title, 'href': href, 'media': kind}
    state.pos = end + len(closing)
    return True


def _inline_formula(state, silent):
    if state.src.startswith(r'\(', state.pos):
        start = state.pos + 2
        end = state.src.find(r'\)', start, state.posMax)
        width = 2
    elif state.src[state.pos:state.pos + 1] == '$':
        start = state.pos + 1
        if (start >= state.posMax or state.src[start].isspace() or state.src[start] == '$' or
                (state.pos > 0 and state.src[state.pos - 1] == '$') or _inside_bare_url(state)):
            return False
        end = start
        while True:
            end = state.src.find('$', end, state.posMax)
            if end < 0:
                return False
            backslash = end - 1
            while backslash >= start and state.src[backslash] == '\\':
                backslash -= 1
            if (end - backslash - 1) % 2 == 0:
                break
            end += 1
        # Tight delimiters and the digit guard keep $100 and $100和$200 literal.
        # A candidate must not consume a backtick boundary before inline code
        # gets a chance to claim its own dollars (for example, $200 ... `$x$`).
        prefix = state.env.get('_community_prefix')
        if (end == start or state.src[end - 1].isspace() or
                (end + 1 < state.posMax and (state.src[end + 1].isdigit() or state.src[end + 1] == '$')) or
                '`' in state.src[start:end] or '\n' in state.src[start:end] or
                (prefix and prefix in state.src[start:end])):
            return False
        width = 1
    else:
        return False
    if end < 0 or end == start:
        return False
    if not silent:
        state.push('community_formula', '', 0).content = state.src[start:end]
    state.pos = end + width
    return True


def _inline_placeholder(state, silent):
    if not state.src.startswith('[', state.pos):
        return False
    end = state.src.find(']', state.pos + 1, min(state.posMax, state.pos + 80))
    if end < 0:
        return False
    value = state.env.get('_community_placeholders', {}).get(state.src[state.pos:end + 1])
    if value is None:
        return False
    if not silent:
        token = state.push('community_placeholder', '', 0)
        token.meta = value
    state.pos = end + 1
    return True


def _escape_before_placeholder(state, silent):
    prefix = state.env.get('_community_prefix')
    if not prefix or state.src[state.pos:state.pos + 1] != '\\' or not state.src.startswith(prefix, state.pos + 1):
        return False
    if not silent:
        state.pending += '\\'
    state.pos += 1
    return True


def _bounded_backtick(state, silent):
    prefix = state.env.get('_community_prefix')
    boundary = state.src.find(prefix, state.pos, state.posMax) if prefix else -1
    old_max = state.posMax
    if boundary >= 0:
        state.posMax = boundary
    try:
        return backtick(state, silent)
    finally:
        state.posMax = old_max


def _inline_underline(state, silent):
    if not state.src.startswith('[u]', state.pos) or state.level >= state.md.options['maxNesting']:
        return False
    end = state.src.find('[/u]', state.pos + 3, state.posMax)
    if end < 0 or end == state.pos + 3:
        return False
    if not silent:
        state.push('underline_open', 'u', 1)
        children = []
        state.md.inline.parse(state.src[state.pos + 3:end], state.md, state.env, children)
        state.tokens.extend(children)
        state.push('underline_close', 'u', -1)
    state.pos = end + 4
    return True


def _inline_replyview(state, silent):
    opening = _RESTRICT_TAG.match(state.src, state.pos, state.posMax)
    nesting = state.env.get('_replyview_depth', 0)
    if opening is None or opening.group(1) or nesting >= 16:
        return False
    mode = opening.group(2).lower()
    cache = state.env.setdefault('_replyview_pairs', {})
    pairs = cache.get(state.src)
    if pairs is None:
        pairs = {}
        stack = []
        for match in _RESTRICT_TAG.finditer(state.src):
            if not match.group(1):
                stack.append(match.start())
            elif stack:
                start = stack[-1]
                if _RESTRICT_TAG.match(state.src, start).group(2).lower() != match.group(2).lower():
                    # Mismatched close: leave the opener unpaired so nothing is guessed.
                    stack.pop()
                    continue
                stack.pop()
                pairs[start] = (match.start(), match.end())
        cache[state.src] = pairs
    closing = pairs.get(opening.start())
    if closing is None or closing[1] > state.posMax:
        return False
    if not silent:
        state.push(mode + '_open', '', 1)
        children = []
        state.env['_replyview_depth'] = nesting + 1
        try:
            state.md.inline.parse(state.src[opening.end():closing[0]], state.md, state.env, children)
        finally:
            state.env['_replyview_depth'] = nesting
        state.tokens.extend(children)
        state.push(mode + '_close', '', -1)
    state.pos = closing[1]
    return True


def _inline_style(state, silent):
    match = _STYLE_OPEN.match(state.src, state.pos, state.posMax)
    if not match:
        return False
    name, value = match.groups()
    if not _style_mark(name + ':' + value):
        return False
    end = state.src.find('[/' + name + ']', match.end(), state.posMax)
    if end < 0 or end == match.end():
        return False
    if not silent:
        token = state.push('community_style_open', '', 1)
        token.meta = {'mark': name + ':' + value}
        children = []
        state.md.inline.parse(state.src[match.end():end], state.md, state.env, children)
        state.tokens.extend(children)
        state.push('community_style_close', '', -1)
    state.pos = end + len(name) + 3
    return True


def _style_mark(mark: str) -> tuple[str, str] | None:
    if mark == 'replyview':
        # Keep the historical markup byte-identical; other modes add a mode class.
        return '<span class="reply-visible"><span class="reply-visible-label">回复后可见：</span>', '</span>'
    if mark in _RESTRICTED_MARKS:
        return ('<span class="reply-visible reply-visible--' + mark + '"><span class="reply-visible-label">'
                + _RESTRICT_LABELS[mark] + '：</span>', '</span>')
    if mark in {'strong', 'em', 'del', 'u'}:
        return '<' + mark + '>', '</' + mark + '>'
    name, sep, value = mark.partition(':')
    if not sep:
        return None
    if name == 'align' and value in {'left', 'center', 'right'}:
        return '<span class="editor-align-' + value + '">', '</span>'
    if name == 'size' and value in {'12', '14', '16', '18', '24', '32'}:
        return '<span style="font-size:' + value + 'px">', '</span>'
    if name == 'color' and re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        return '<span style="color:' + value + '">', '</span>'
    return None


def _bound_autolink_candidates(state):
    for token in state.tokens:
        if token.type != 'inline' or not token.children:
            continue
        count = 0
        link_depth = 0
        for child in token.children:
            if child.type == 'link_open':
                link_depth += 1
            elif child.type == 'link_close':
                link_depth -= 1
            elif child.type == 'text' and not link_depth:
                count += len(_HTTP_CANDIDATE.findall(child.content))
                if count > _MAX_AUTOLINK_CANDIDATES:
                    token.meta['_community_original_content'] = token.content
                    token.content = ''
                    break


def _restore_autolink_content(state):
    for token in state.tokens:
        if '_community_original_content' in token.meta:
            token.content = token.meta.pop('_community_original_content')


_MARKDOWN = MarkdownIt('commonmark', {'html': False, 'linkify': True}).enable(['strikethrough', 'linkify'])
_MARKDOWN.inline.ruler.disable('linkify')
_MARKDOWN.linkify.set({'fuzzy_link': False, 'fuzzy_email': False, 'fuzzy_ip': False})
for _scheme in ('ftp:', 'mailto:', '//'):
    _MARKDOWN.linkify.add(_scheme, None)
_MARKDOWN.core.ruler.before('linkify', 'community_bound_autolink', _bound_autolink_candidates)
_MARKDOWN.core.ruler.after('linkify', 'community_restore_autolink', _restore_autolink_content)
_TABLE_MARKDOWN = MarkdownIt('commonmark', {'html': False}).enable('table')
_TABLE_DIVIDER = re.compile(r'^[ ]{0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$')
_MARKDOWN.inline.ruler.at('backticks', _bounded_backtick)
_MARKDOWN.inline.ruler.before('escape', 'community_escape_placeholder', _escape_before_placeholder)
_MARKDOWN.inline.ruler.before('escape', 'community_formula', _inline_formula)
_MARKDOWN.inline.ruler.before('link', 'community_placeholder', _inline_placeholder)
_MARKDOWN.inline.ruler.before('link', 'community_media', _inline_media)
_MARKDOWN.inline.ruler.before('link', 'community_emoji', _inline_emoji)
_MARKDOWN.inline.ruler.before('link', 'community_floor_quote', _inline_floor_quote)
_MARKDOWN.inline.ruler.before('link', 'community_style', _inline_style)
_MARKDOWN.inline.ruler.before('link', 'community_underline', _inline_underline)
_MARKDOWN.inline.ruler.before('link', 'community_replyview', _inline_replyview)


def normalize_query(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(text.split())


def content_digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_blocks(source: str) -> list[dict]:
    return _prose(source)


def _code_run_closures(source: str):
    # Pair code-span delimiters in one backwards pass. Searching the remaining
    # input separately for every unmatched run becomes quadratic on long posts.
    closing_runs = {}
    next_by_length = {}
    for run in reversed(list(_CODE_BOUNDARY.finditer(source))):
        if run.group('backtick_fence') is not None or run.group('tilde_fence') is not None or run.group(0).startswith('\n'):
            next_by_length.clear()
        else:
            length = run.end() - run.start()
            closing_runs[run.start()] = next_by_length.get(length)
            next_by_length[length] = run.end()

    return closing_runs


def _content_tokens(source: str):
    closing_runs = _code_run_closures(source)
    search_at = 0
    while match := _CONTENT_TOKEN.search(source, search_at):
        end = match.end()
        if match.group('inline_run') is not None:
            end = closing_runs.get(match.start())
            if end is None:
                search_at = match.end()
                continue
        yield match, end
        search_at = end


def _structured_code_matches(source: str):
    if not any(marker in source for marker in ('    ', '\t', '```', '~~~')):
        return
    tokens = []
    _TABLE_MARKDOWN.block.parse(source, _TABLE_MARKDOWN, {}, tokens)
    # Markdown block maps count LF lines; splitlines() also splits Unicode separators.
    offsets = [0]
    for line in source.split('\n'):
        offsets.append(min(len(source), offsets[-1] + len(line) + 1))
    candidates = [(offsets[token.map[0]], offsets[token.map[1]], token.content.removesuffix('\n'))
                  for token in tokens if token.map and (token.type == 'code_block' or (token.type == 'fence' and token.level > 0))]
    if not candidates:
        return
    closing_runs = _code_run_closures(source)
    search_at = 0
    index = 0
    # Earlier math or code spans take precedence; retain the next match so
    # alternating prose and code does not rescan the rest of a long post.
    match = _CONTENT_TOKEN.search(source, search_at)
    while index < len(candidates):
        start, end, content = candidates[index]
        if match is None or match.start() >= start:
            yield start, end, content
            search_at = end
            index += 1
            if match is not None and match.start() < end:
                match = _CONTENT_TOKEN.search(source, search_at)
            continue
        token_end = match.end()
        if match.group('inline_run') is not None:
            token_end = closing_runs.get(match.start())
            if token_end is None:
                search_at = match.end()
                match = _CONTENT_TOKEN.search(source, search_at)
                continue
        search_at = token_end
        while index < len(candidates) and candidates[index][0] < token_end:
            index += 1
        match = _CONTENT_TOKEN.search(source, search_at)


def _table_matches(source: str):
    if '|' not in source or '\n' not in source:
        return
    lines = source.split('\n')
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)
    protected = [(match.start(), end) for match, end in _content_tokens(source)]
    starts = [start for start, _ in protected]

    def inside_content(position):
        index = bisect_right(starts, position) - 1
        return index >= 0 and protected[index][0] < position < protected[index][1]

    next_blank = len(lines)
    segment_end = [len(lines)] * len(lines)
    for index in range(len(lines) - 1, -1, -1):
        if not lines[index].strip() or re.match(r'^[ ]{0,3}\$\$', lines[index]):
            next_blank = index
        segment_end[index] = next_blank

    index = 0
    while index + 1 < len(lines):
        if ('|' not in lines[index] or not _TABLE_DIVIDER.fullmatch(lines[index + 1]) or
                inside_content(offsets[index])):
            index += 1
            continue
        end = segment_end[index]
        # Bound markdown-it's row/column expansion before asking it to build tokens.
        if (end - index) * (lines[index].count('|') + 1) > 8192:
            index = end
            continue
        initial = []
        _TABLE_MARKDOWN.block.parse('\n'.join(lines[index:index + 2]), _TABLE_MARKDOWN, {}, initial)
        if not initial or initial[0].type != 'table_open':
            index += 1
            continue
        candidate = '\n'.join(lines[index:end])
        tokens = []
        _TABLE_MARKDOWN.block.parse(candidate, _TABLE_MARKDOWN, {}, tokens)
        if not tokens or tokens[0].type != 'table_open' or not tokens[0].map:
            index += 1
            continue
        consumed = tokens[0].map[1]
        stop = min(len(source), offsets[index + consumed])
        if inside_content(stop):
            index += consumed
            continue
        rows = []
        row = None
        align = ''
        extra_cells = False
        for token in tokens[1:]:
            if token.type == 'table_close':
                break
            if token.type == 'tr_open':
                row = {'cells': [], 'header': not rows}
                if rows and token.map:
                    columns = escapedSplit(mdTrim(lines[index + token.map[0]]))
                    if columns and columns[0] == '':
                        columns.pop(0)
                    if columns and columns[-1] == '':
                        columns.pop()
                    if len(columns) > len(rows[0]['cells']):
                        extra_cells = True
            elif token.type in {'th_open', 'td_open'}:
                style = token.attrGet('style') or ''
                align = style.removeprefix('text-align:') if style.startswith('text-align:') else ''
                if align not in {'left', 'right', 'center'}:
                    align = ''
            elif token.type == 'inline' and row is not None:
                row['cells'].append({'source': token.content, 'align': align})
            elif token.type == 'tr_close' and row is not None:
                rows.append(row)
                row = None
        if rows and not extra_cells:
            yield offsets[index], stop, rows
        index += consumed


def _simple_list_matches(source: str):
    """Find bounded, single-line top-level lists; leave complex containers unchanged."""
    candidates = _SIMPLE_LIST_LINE.finditer(source)
    if not next(candidates, None):
        return
    if sum(1 for _ in candidates) >= 128:
        return
    lines = source.split('\n')
    offsets = [0]
    for line in lines:
        offsets.append(min(len(source), offsets[-1] + len(line) + 1))
    tokens = []
    _TABLE_MARKDOWN.block.parse(source, _TABLE_MARKDOWN, {}, tokens)
    protected = [(match.start(), end, match.group('inline_run') is not None)
                 for match, end in _content_tokens(source)]
    protected_starts = [left for left, _, _ in protected]
    block_protected = [(left, right) for left, right, inline in protected if not inline]
    block_starts = [left for left, _ in block_protected]
    multiline_formulas = []
    cursor = 0
    while (left := source.find('\\(', cursor)) >= 0:
        right = source.find('\\)', left + 2)
        if right < 0:
            break
        right += 2
        if '\n' in source[left:right]:
            multiline_formulas.append((left, right))
        cursor = right
    formula_starts = [left for left, _ in multiline_formulas]
    index = 0
    while index < len(tokens):
        opening = tokens[index]
        if opening.level != 0 or opening.type not in {'bullet_list_open', 'ordered_list_open'} or not opening.map:
            index += 1
            continue
        close_type = opening.type.replace('_open', '_close')
        end_index = index + 1
        while end_index < len(tokens) and not (tokens[end_index].level == 0 and tokens[end_index].type == close_type):
            end_index += 1
        inner = tokens[index + 1:end_index]
        start, end = offsets[opening.map[0]], offsets[opening.map[1]]
        at_start = bisect_right(protected_starts, start) - 1
        at_end = bisect_left(protected_starts, end) - 1
        block_before_end = bisect_left(block_starts, end) - 1
        formula_before_end = bisect_left(formula_starts, end) - 1
        overlaps = ((at_start >= 0 and protected[at_start][0] < start < protected[at_start][1]) or
                    (at_end >= 0 and protected[at_end][0] < end < protected[at_end][1]) or
                    (block_before_end >= 0 and block_protected[block_before_end][1] > start) or
                    (formula_before_end >= 0 and multiline_formulas[formula_before_end][1] > start))
        items = []
        if not overlaps and len(inner) <= 640 and len(inner) % 5 == 0:
            for offset in range(0, len(inner), 5):
                group = inner[offset:offset + 5]
                if ([token.type for token in group] != ['list_item_open', 'paragraph_open', 'inline',
                                                         'paragraph_close', 'list_item_close'] or
                        not group[2].map or group[2].map[1] - group[2].map[0] != 1):
                    items = []
                    break
                marker = re.match(r'^ {0,3}([-+*]|[0-9]{1,9}[.)])[ \t]+', lines[group[2].map[0]])
                if not marker:
                    items = []
                    break
                stack = []
                for tag in _LIST_EXTENSION_TAG.finditer(group[2].content):
                    name = (tag.group(2) or tag.group(3) or tag.group(4)).lower()
                    if tag.group(1) or tag.group(4):
                        if not stack or stack.pop() != name:
                            stack.append(name)
                            break
                    else:
                        stack.append(name)
                if stack:
                    items = []
                    break
                items.append({'marker': marker.group(1) + ' ', 'source': group[2].content})
        if items and end_index < len(tokens):
            number = opening.attrGet('start')
            yield start, end, {'ordered': opening.type == 'ordered_list_open',
                               'number': int(number if number is not None else 1), 'items': items}
        index = end_index + 1


def _heading_matches(source: str):
    """Use block maps for top-level ATX headings, retaining custom math/code precedence."""
    if not re.search(r'(?m)^ {0,3}#{1,6}(?:[ \t]|$)', source):
        return
    offsets = [0]
    for line in source.split('\n'):
        offsets.append(min(len(source), offsets[-1] + len(line) + 1))
    tokens = []
    _TABLE_MARKDOWN.block.parse(source, _TABLE_MARKDOWN, {}, tokens)
    protected = [(match.start(), end) for match, end in _content_tokens(source)]
    # Legacy inline formulas may span source lines containing a literal heading.
    cursor = 0
    while (left := source.find('\\(', cursor)) >= 0:
        right = source.find('\\)', left + 2)
        if right < 0:
            break
        right += 2
        if '\n' in source[left:right]:
            protected.append((left, right))
        cursor = right
    protected.sort()
    starts = [left for left, _ in protected]
    # Prefix maxima also handle a legacy formula containing a code-like run.
    ends = []
    for _, right in protected:
        ends.append(max(ends[-1] if ends else 0, right))
    for index, token in enumerate(tokens):
        if token.type != 'heading_open' or token.level != 0 or not token.markup.startswith('#') or not token.map:
            continue
        start, end = offsets[token.map[0]], offsets[token.map[1]]
        before_start = bisect_right(starts, start) - 1
        before_end = bisect_left(starts, end) - 1
        if ((before_start >= 0 and ends[before_start] > start) or
                (before_end >= 0 and ends[before_end] > end)):
            continue
        yield start, end, len(token.markup), tokens[index + 1].content


def _simple_quote_matches(source: str):
    """Accept bounded, explicit, single-level prose quotes; keep complex input unchanged."""
    if not re.search(r'(?m)^ {0,3}>', source):
        return
    lines = source.split('\n')
    offsets = [0]
    for line in lines:
        offsets.append(min(len(source), offsets[-1] + len(line) + 1))
    tokens = []
    _TABLE_MARKDOWN.block.parse(source, _TABLE_MARKDOWN, {}, tokens)
    protected = [(match.start(), end) for match, end in _content_tokens(source)
                 if match.group('inline_run') is None or '\n' in source[match.start():end]]
    cursor = 0
    while (left := source.find('\\(', cursor)) >= 0:
        right = source.find('\\)', left + 2)
        if right < 0:
            break
        right += 2
        if '\n' in source[left:right]:
            protected.append((left, right))
        cursor = right
    protected.sort()
    starts = [left for left, _ in protected]
    ends = []
    for _, right in protected:
        ends.append(max(ends[-1] if ends else 0, right))
    index = 0
    while index < len(tokens):
        opening = tokens[index]
        if opening.type != 'blockquote_open' or opening.level != 0 or not opening.map:
            index += 1
            continue
        end_index = index + 1
        while end_index < len(tokens) and not (tokens[end_index].type == 'blockquote_close' and
                                                tokens[end_index].level == 0):
            end_index += 1
        inner = tokens[index + 1:end_index]
        start, end = offsets[opening.map[0]], offsets[opening.map[1]]
        before_end = bisect_left(starts, end) - 1
        overlaps = before_end >= 0 and ends[before_end] > start
        # Only ordinary paragraphs, every source line explicit, at most 128 lines.
        simple = (end_index < len(tokens) and not overlaps and inner and len(inner) <= 384 and
                  opening.map[1] - opening.map[0] <= 128 and len(inner) % 3 == 0 and
                  all([token.type for token in inner[offset:offset + 3]] ==
                      ['paragraph_open', 'inline', 'paragraph_close']
                      for offset in range(0, len(inner), 3)))
        content = []
        if simple:
            for line in lines[opening.map[0]:opening.map[1]]:
                marker = re.match(r'^ {0,3}>[ \t]?', line)
                if not marker:
                    content = []
                    break
                content.append(line[marker.end():])
        if content:
            value = '\n'.join(content)
            # A tag crossing a quote boundary must retain the existing inline group.
            stack = []
            for tag in _LIST_EXTENSION_TAG.finditer(value):
                name = (tag.group(2) or tag.group(3) or tag.group(4)).lower()
                if tag.group(1) or tag.group(4):
                    if not stack or stack.pop() != name:
                        stack.append(name)
                        break
                else:
                    stack.append(name)
            if not stack:
                yield start, end, value
        index = end_index + 1


def _prose(source: str, *, headings: bool = True, quotes: bool = True) -> list[dict]:
    source = source.replace('\r\n', '\n').replace('\r', '\n').strip('\n')
    if not source.strip():
        return []
    digest = hashlib.sha256(source.encode('utf-8', 'surrogatepass')).hexdigest()[:16]
    attempt = 0
    prefix = f'[community-placeholder-{digest}-{attempt}-'
    while prefix in source:
        attempt += 1
        prefix = f'[community-placeholder-{digest}-{attempt}-'
    placeholders = {}

    def placeholder(kind, content=''):
        key = prefix + str(len(placeholders)) + ']'
        placeholders[key] = {'type': kind, 'text': content}
        return key

    if quotes:
        quote_parts = []
        quote_cursor = 0
        for start, end, content in _simple_quote_matches(source):
            quote_parts.append(source[quote_cursor:start])
            quote_parts.append(placeholder('quote_start') + content + placeholder('quote_end'))
            if source[start:end].endswith('\n'):
                quote_parts.append('\n')
            quote_cursor = end
        if quote_parts:
            quote_parts.append(source[quote_cursor:])
            source = ''.join(quote_parts)

    list_parts = []
    list_cursor = 0
    for start, end, values in _simple_list_matches(source):
        list_parts.append(source[list_cursor:start])
        list_parts.append(placeholder('list', values))
        trailing = re.search(r'(?:\n[ \t]*)+$', source[start:end])
        if trailing:
            list_parts.append(trailing.group())
        list_cursor = end
    if list_parts:
        list_parts.append(source[list_cursor:])
        source = ''.join(list_parts)

    code_parts = []
    code_cursor = 0
    for start, end, content in _structured_code_matches(source):
        code_parts.append(source[code_cursor:start])
        code_parts.append(placeholder('code', content))
        if source[start:end].endswith('\n'):
            code_parts.append('\n')
        code_cursor = end
    if code_parts:
        code_parts.append(source[code_cursor:])
        source = ''.join(code_parts)

    table_parts = []
    table_cursor = 0
    for start, end, rows in _table_matches(source):
        table_parts.append(source[table_cursor:start])
        table_parts.append(placeholder('table', rows))
        if source[start:end].endswith('\n'):
            table_parts.append('\n')
        table_cursor = end
    if table_parts:
        table_parts.append(source[table_cursor:])
        source = ''.join(table_parts)

    if headings:
        heading_parts = []
        heading_cursor = 0
        for start, end, level, content in _heading_matches(source):
            heading_parts.append(source[heading_cursor:start])
            heading_parts.append(placeholder('heading_start', level) + content + placeholder('heading_end'))
            if source[start:end].endswith('\n'):
                heading_parts.append('\n')
            heading_cursor = end
        if heading_parts:
            heading_parts.append(source[heading_cursor:])
            source = ''.join(heading_parts)

    def prose_part(part):
        chunks = re.split(r'(\n[^\S\n]*\n)', part)
        output = []
        for chunk in chunks:
            if re.fullmatch(r'\n[^\S\n]*\n', chunk):
                output.append(placeholder('break'))
                continue
            lines = chunk.split('\n')
            if len(lines) == 1:
                output.append(chunk)
            else:
                output.append('\n'.join([lines[0].rstrip(), *[line.strip() for line in lines[1:-1]], lines[-1].lstrip()]))
        return ''.join(output)

    pieces = []
    cursor = 0
    for match, end in _content_tokens(source):
        if match.start() > cursor:
            pieces.append(prose_part(source[cursor:match.start()]))
        fence = next((match.group(name) for name in ('backtick_fence', 'tilde_fence', 'fence')
                      if match.group(name) is not None), None)
        if fence is not None:
            content = fence.strip('\n') if match.group('fence') is not None else fence.removesuffix('\n')
            pieces.append(placeholder('code', content))
        elif match.group('formula') is not None:
            pieces.append(placeholder('formula', match.group('formula').strip()))
        else:
            pieces.append(source[match.start():end])
        cursor = end
    if cursor < len(source):
        pieces.append(prose_part(source[cursor:]))
    blocks = []
    inlines = []
    heading = None

    def flush():
        while inlines and inlines[0]['type'] == 'text' and not inlines[0]['text'].strip():
            inlines.pop(0)
        while inlines and inlines[-1]['type'] == 'text' and not inlines[-1]['text'].strip():
            inlines.pop()
        if inlines and inlines[0]['type'] == 'text':
            inlines[0]['text'] = inlines[0]['text'].lstrip()
        if inlines and inlines[-1]['type'] == 'text':
            inlines[-1]['text'] = inlines[-1]['text'].rstrip()
        if inlines or heading is not None:
            block = {'type': 'paragraph', 'inlines': list(inlines)}
            if heading is not None:
                block['heading'] = heading
            blocks.append(block)
        inlines.clear()

    quote_start = None
    for item in _inlines(''.join(pieces), placeholders, prefix):
        if item['type'] == 'quote_start':
            flush()
            quote_start = len(blocks)
        elif item['type'] == 'quote_end':
            flush()
            if quote_start is not None:
                for position in range(quote_start, len(blocks)):
                    block = blocks[position]
                    block['quote'] = {'first': position == quote_start, 'last': position == len(blocks) - 1}
                    block['inlines'].insert(0, {'type': 'text', 'text': '> ', 'quoteMarker': True})
            quote_start = None
        elif item['type'] == 'heading_start':
            flush()
            heading = item['text']
        elif item['type'] == 'heading_end':
            flush()
            heading = None
        elif item['type'] == 'break':
            flush()
        elif item['type'] == 'block_list':
            flush()
            data = item['text']
            for position, entry in enumerate(data['items']):
                values = [{'type': 'text', 'text': entry['marker'], 'listMarker': True}]
                for part in _prose(entry['source'], headings=False, quotes=False):
                    if part['type'] != 'paragraph':
                        continue
                    for value in part['inlines']:
                        value = dict(value)
                        marks = item.get('marks', []) + value.get('marks', [])
                        if marks:
                            value['marks'] = marks
                        values.append(value)
                blocks.append({'type': 'paragraph', 'inlines': values,
                               'list': {'ordered': data['ordered'], 'number': data['number'],
                                        'first': position == 0, 'last': position == len(data['items']) - 1}})
        elif item['type'] == 'block_table':
            flush()
            rows = item['text']
            for row_index, row in enumerate(rows):
                cells = row['cells']
                values = []
                for cell_index, cell in enumerate(cells):
                    if cell_index:
                        values.append({'type': 'text', 'text': ' | ', 'tableSeparator': True})
                    for part in _prose(cell['source'], headings=False, quotes=False):
                        if part['type'] == 'paragraph':
                            entries = part['inlines']
                        else:
                            entry = {'type': part['type'], 'text': part['text']}
                            if part.get('marks'):
                                entry['marks'] = part['marks']
                            entries = [entry]
                        for entry in entries:
                            entry = dict(entry)
                            marks = item.get('marks', []) + entry.get('marks', [])
                            if marks:
                                entry['marks'] = marks
                            values.append(entry)
                blocks.append({'type': 'paragraph', 'inlines': values,
                               'table': {'header': row['header'], 'start': row_index == 0,
                                         'end': row_index == len(rows) - 1,
                                         'align': [cell['align'] for cell in cells]}})
        elif item['type'] in {'block_formula', 'block_code'}:
            flush()
            block = {'type': 'formula', 'display': True, 'text': item['text']} if item['type'] == 'block_formula' else {'type': 'code', 'text': item['text']}
            if item.get('marks'):
                block['marks'] = item['marks']
            blocks.append(block)
        else:
            inlines.append(item)
    flush()
    return blocks


def _trim_auto_link_punctuation(tokens: list[Token]) -> None:
    index = 0
    while index + 2 < len(tokens):
        opening, content, closing = tokens[index:index + 3]
        if (opening.type == 'link_open' and opening.markup == 'linkify' and
                content.type == 'text' and closing.type == 'link_close'):
            boundary = _CJK_URL_BOUNDARY.search(content.content)
            if boundary and boundary.start() > 0:
                end = boundary.start()
                trailing = Token('text', '', 0)
                trailing.content = content.content[end:]
                trailing.level = closing.level
                content.content = content.content[:end]
                opening.attrSet('href', _MARKDOWN.normalizeLink(content.content))
                tokens.insert(index + 3, trailing)
                index += 3
        index += 1


def _inlines(source: str, placeholders: dict | None = None, prefix: str = '') -> list[dict]:
    items: list[dict] = []
    marks: list[str] = []
    href = None
    rejected_href = None
    rejected_auto = False
    tags = {'strong': 'strong', 'em': 'em', 's': 'del', 'underline': 'u',
            'replyview': 'replyview', 'posteronly': 'posteronly', 'allowviewers': 'allowviewers'}
    env = {'_community_placeholders': placeholders or {}, '_community_prefix': prefix}
    tokens = _MARKDOWN.parseInline(source, env)[0].children or []
    # Keep source line boundaries until math recognition, then retain the legacy
    # single-space/text-item representation for prose and multiline \(...\).
    joined = []
    for token in tokens:
        if token.type in {'softbreak', 'hardbreak'}:
            token.type = 'text'
            token.content = ' '
        elif token.type == 'community_formula':
            token.content = token.content.replace('\n', ' ')
        if token.type == 'text' and joined and joined[-1].type == 'text':
            joined[-1].content += token.content
        else:
            joined.append(token)
    tokens = joined
    _trim_auto_link_punctuation(tokens)
    for token in tokens:
        kind = token.type
        if kind == 'community_style_open':
            marks.append(token.meta['mark'])
        elif kind == 'community_style_close':
            if marks:
                marks.pop()
        elif kind.endswith('_open') and kind[:-5] in tags:
            marks.append(tags[kind[:-5]])
        elif kind.endswith('_close') and kind[:-6] in tags:
            if marks:
                marks.pop()
        elif kind == 'link_open':
            candidate = token.attrGet('href') or ''
            href = candidate if _safe_href(candidate) else None
            if href is None:
                rejected_href = candidate
                rejected_auto = token.markup == 'linkify'
                if not rejected_auto:
                    items.append({'type': 'text', 'text': '['})
        elif kind == 'link_close':
            href = None
            if rejected_href is not None:
                if not rejected_auto:
                    items.append({'type': 'text', 'text': '](' + rejected_href + ')'})
                rejected_href = None
                rejected_auto = False
        elif kind == 'community_placeholder':
            item = {'type': {'break': 'break', 'formula': 'block_formula', 'code': 'block_code',
                             'table': 'block_table', 'list': 'block_list',
                             'quote_start': 'quote_start', 'quote_end': 'quote_end',
                             'heading_start': 'heading_start', 'heading_end': 'heading_end'}[token.meta['type']],
                    'text': token.meta['text']}
            if marks:
                item['marks'] = list(marks)
            items.append(item)
        elif kind == 'community_media':
            item = dict(token.meta)
            if marks:
                item['marks'] = list(marks)
            items.append(item)
        elif kind == 'community_emoji':
            emoji_id = token.meta['id']
            emoji = EMOJI[emoji_id]
            item = {'type': 'text', 'text': '[' + emoji['alt'] + ']', 'emojiId': emoji_id}
            if marks:
                item['marks'] = list(marks)
            items.append(item)
        elif kind == 'community_floor_quote':
            item = {'type': 'text', 'text': token.content, 'floorQuote': token.meta}
            if marks:
                item['marks'] = list(marks)
            items.append(item)
        elif kind == 'image':
            candidate = token.attrGet('src') or ''
            if _safe_image_href(candidate):
                item = {'type': 'link', 'text': token.content or '图片', 'href': href or candidate, 'media': 'image'}
                if href:
                    item['mediaSrc'] = candidate
            else:
                item = {'type': 'text', 'text': '![' + token.content + '](' + candidate + ')'}
            if marks:
                item['marks'] = list(marks)
            items.append(item)
        elif kind in {'text', 'code_inline', 'community_formula', 'softbreak', 'hardbreak'}:
            value = ' ' if kind in {'softbreak', 'hardbreak'} else token.content
            if not value:
                continue
            item = {'type': 'formula' if kind == 'community_formula' else
                    'code' if kind == 'code_inline' else 'link' if href else 'text', 'text': value}
            if href and item['type'] == 'link':
                item['href'] = href
            if marks:
                item['marks'] = list(marks)
            items.append(item)
    return items


def _safe_href(href: str) -> bool:
    if '\\' in href or any(ord(char) < 32 or ord(char) == 127 for char in href):
        return False
    if href.startswith('/'):
        return not href.startswith('//')
    try:
        parsed = urlsplit(href)
        return parsed.scheme in {'http', 'https'} and bool(parsed.hostname) and parsed.username is None and parsed.password is None
    except ValueError:
        return False


def _safe_external_href(href: str) -> bool:
    return bool(href) and not href.startswith('/') and _safe_href(href)


def _safe_image_href(href: str) -> bool:
    return _safe_external_href(href) or bool(re.fullmatch(r'/api/v1/attachments/(?:img|file)-[0-9a-f]{32}/content', href))


def render_blocks(blocks: list[dict]) -> str:
    parts: list[str] = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if block['type'] == 'paragraph' and block.get('quote', {}).get('first') is True:
            parts.append('<blockquote>')
            while index < len(blocks) and blocks[index]['type'] == 'paragraph' and blocks[index].get('quote'):
                row = blocks[index]
                if row is not block and row['quote'].get('first'):
                    break
                entries = row['inlines']
                if entries and entries[0].get('quoteMarker') is True:
                    entries = entries[1:]
                parts.append('<p>' + _render_inlines(entries) + '</p>')
                index += 1
                if row['quote'].get('last'):
                    break
            parts.append('</blockquote>')
            continue
        if block['type'] == 'paragraph' and block.get('list', {}).get('first'):
            data = block['list']
            ordered = data.get('ordered') is True
            tag = 'ol' if ordered else 'ul'
            start = data.get('number', 1)
            attribute = f' start="{start}"' if ordered and isinstance(start, int) and 0 <= start <= 999999999 and start != 1 else ''
            parts.append('<' + tag + attribute + '>')
            while index < len(blocks) and blocks[index]['type'] == 'paragraph' and blocks[index].get('list'):
                row = blocks[index]
                if row is not block and row['list'].get('first'):
                    break
                entries = row['inlines']
                if entries and entries[0].get('listMarker') is True:
                    entries = entries[1:]
                parts.append('<li>' + _render_inlines(entries) + '</li>')
                index += 1
                if row['list'].get('last'):
                    break
            parts.append('</' + tag + '>')
            continue
        if block['type'] == 'paragraph' and block.get('table', {}).get('start'):
            rows = []
            while index < len(blocks) and blocks[index]['type'] == 'paragraph' and blocks[index].get('table'):
                row = blocks[index]
                if rows and row['table'].get('start'):
                    break
                rows.append(row)
                index += 1
                if row['table'].get('end'):
                    break
            parts.append(_render_table(rows))
            continue
        if block["type"] == "formula":
            attributes = _block_attributes('formula-scroll', block.get('marks', []))
            parts.append(
                '<div' + attributes + '>' + _block_reply_label(block) + '<code class="formula-src">'
                + html.escape(block["text"])
                + "</code></div>"
            )
        elif block["type"] == "code":
            attributes = _block_attributes('code-block', block.get('marks', []))
            parts.append(
                _block_reply_label(block) + '<pre' + attributes + '><code>' + html.escape(block["text"]) + "</code></pre>"
            )
        elif block["type"] == "paragraph":
            level = block.get('heading')
            tag = 'h' + str(level) if type(level) is int and 1 <= level <= 6 else 'p'
            entries = block["inlines"]
            standalone = (tag == 'p' and any(item.get('emojiId') for item in entries)
                          and all(item.get('emojiId') or (item.get('type')=='text' and not item['text'].strip())
                                  for item in entries))
            style = ' class="emoji-line"' if standalone else ''
            parts.append('<' + tag + style + '>' + _render_inlines(entries) + '</' + tag + '>')
        index += 1
    return "".join(parts)


def _restricted_mark(marks) -> str | None:
    for mark in marks or ():
        if mark in _RESTRICTED_MARKS:
            return mark
    return None


def _render_table(rows: list[dict]) -> str:
    entries = [item for row in rows for item in row['inlines']
               if not item.get('tableSeparator') and item.get('text')]
    modes = {_restricted_mark(item.get('marks')) for item in entries}
    restricted = bool(entries) and len(modes) == 1 and None not in modes
    mode = next(iter(modes)) if restricted else None
    parts = ['<div class="editor-table-scroll" role="region" aria-label="表格，可横向滚动" tabindex="0">']
    if mode:
        parts.append('<span class="reply-visible-label">' + _RESTRICT_LABELS[mode] + '：</span>')
    parts.append('<table>')
    in_body = False
    for row in rows:
        header = row['table'].get('header') is True
        if header:
            parts.append('<thead>')
        elif not in_body:
            parts.append('<tbody>')
            in_body = True
        parts.append('<tr>')
        cells = [[]]
        for item in row['inlines']:
            if item.get('tableSeparator') is True:
                cells.append([])
            else:
                cells[-1].append(item)
        alignments = row['table'].get('align', [])
        for position, cell in enumerate(cells):
            tag = 'th' if header else 'td'
            align = alignments[position] if position < len(alignments) else ''
            style = ' style="text-align:' + align + '"' if align in {'left', 'center', 'right'} else ''
            if mode:
                cell = [dict(item, marks=[mark for mark in item.get('marks', []) if mark != mode]) for item in cell]
            parts.append('<' + tag + (' scope="col"' if header else '') + style + '>' + _render_inlines(cell) + '</' + tag + '>')
        parts.append('</tr>')
        if header:
            parts.append('</thead>')
    if in_body:
        parts.append('</tbody>')
    parts.append('</table></div>')
    return ''.join(parts)


def _block_attributes(base_class: str, marks: list) -> str:
    classes = [base_class]
    styles = []
    for mark in marks:
        if not isinstance(mark, str) or not _style_mark(mark):
            continue
        if mark in _RESTRICTED_MARKS:
            classes.append('reply-visible')
            if mark != 'replyview':
                classes.append('reply-visible--' + mark)
        elif mark.startswith('align:'):
            classes.append('editor-align-' + mark[6:])
        elif mark.startswith('size:'):
            styles.append('font-size:' + mark[5:] + 'px')
        elif mark.startswith('color:'):
            styles.append('color:' + mark[6:])
        elif mark in {'strong', 'em', 'del', 'u'}:
            styles.append({'strong': 'font-weight:bold', 'em': 'font-style:italic',
                           'del': 'text-decoration:line-through', 'u': 'text-decoration:underline'}[mark])
    return ' class="' + ' '.join(classes) + '"' + (' style="' + ';'.join(styles) + '"' if styles else '')


def _block_reply_label(block: dict) -> str:
    mode = _restricted_mark(block.get('marks'))
    return '<span class="reply-visible-label">' + _RESTRICT_LABELS[mode] + '：</span>' if mode else ''


def _inline_html(item: dict) -> str:
    if item["type"] == "text" and item.get('emojiId') in EMOJI:
        emoji = EMOJI[item['emojiId']]
        value = ('<img class="community-emoji" src="/static/emoji/' + html.escape(emoji['file'], quote=True)
                 + '" alt="' + html.escape(emoji['alt'], quote=True) + '" loading="lazy">')
    elif item["type"] == "text":
        value = html.escape(item["text"])
    elif item["type"] == "formula":
        value = (
            '<span class="formula-scroll formula-inline"><code class="formula-src">'
            + html.escape(item["text"])
            + "</code></span>"
        )
    elif item["type"] == "code":
        value = "<code>" + html.escape(item["text"]) + "</code>"
    elif item.get('media') == 'image' and _safe_href(item['href']) and _safe_image_href(item.get('mediaSrc', item['href'])):
        value = ('<a href="' + html.escape(item['href'], quote=True) + '"><img class="editor-image" src="'
                 + html.escape(item.get('mediaSrc', item['href']), quote=True) + '" alt="' + html.escape(item['text'], quote=True)
                 + '" loading="lazy" referrerpolicy="no-referrer"></a>')
    elif item.get('media') in {'video', 'audio'} and _safe_external_href(item['href']):
        # W8-07：外站媒体默认只给链接；点击「加载」表示同意后才创建媒体元素并拉流。
        kind = item['media']
        label = '视频' if kind == 'video' else '音频'
        url = html.escape(item['href'], quote=True)
        text = html.escape(item['text'])
        value = ('<span class="external-media" data-external-media="' + kind + '">'
                 '<button type="button" class="external-media-load" data-load-media="' + kind
                 + '" data-media-src="' + url + '" data-media-label="' + html.escape(item['text'], quote=True)
                 + '" aria-label="同意加载外站' + label + '并播放：' + html.escape(item['text'], quote=True)
                 + '">加载外站' + label + '</button>'
                 '<a class="external-media-link" href="' + url
                 + '" target="_blank" rel="noopener noreferrer external">在新窗口打开' + text + '</a>'
                 '<noscript><span class="meta">未启用脚本时不会在页内播放，请使用上面的链接。</span></noscript>'
                 '<span class="meta external-media-status" role="status"></span></span>')
    elif item.get('media') == 'bili' and _bili_reference(item['href']):
        field, number, page = _bili_reference(item['href'])
        player = f'https://player.bilibili.com/player.html?{field}={number}&page={page}&autoplay=0'
        value = ('<span class="editor-bili" data-external-media="bili">'
                 '<button type="button" class="external-media-load" data-bili-player="'
                 + html.escape(player, quote=True) + '" aria-label="同意加载 B 站播放器并播放：'
                 + html.escape(item['text'], quote=True) + '">播放 ' + html.escape(item['text'])
                 + '</button> <a class="external-media-link" href="' + html.escape(item['href'], quote=True)
                 + '" target="_blank" rel="noopener noreferrer external">在 B 站打开</a>'
                 '<noscript><span class="meta">未启用脚本时不会在页内播放，请使用上面的链接。</span></noscript>'
                 '<span class="meta external-media-status" role="status"></span></span>')
    else:
        value = ('<a href="' + html.escape(item["href"], quote=True) + '">'
                 + html.escape(item["text"]) + "</a>")
    return value


def _render_inlines(items: list[dict]) -> str:
    parts: list[str] = []
    active: list[str] = []
    for item in items:
        desired = [mark for mark in item.get('marks', []) if isinstance(mark, str) and _style_mark(mark)]
        common = 0
        while common < min(len(active), len(desired)) and active[common] == desired[common]:
            common += 1
        for mark in reversed(active[common:]):
            parts.append(_style_mark(mark)[1])
        for mark in desired[common:]:
            parts.append(_style_mark(mark)[0])
        parts.append(_inline_html(item))
        active = desired
    for mark in reversed(active):
        parts.append(_style_mark(mark)[1])
    return ''.join(parts)


def format_occurred(value: str, precision: str) -> str:
    if precision == "year":
        return value[:4]
    if precision == "month":
        return value[:7]
    if precision == "day":
        return value[:10]
    raise ValueError(precision)
