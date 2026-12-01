"""Mark conservative, isolated source-exact simple mathematical relations."""
from __future__ import annotations

import re

from scripts.research_format_pilot_l188 import _math_spans
from site_app.problem_editorial_store import MARKER

LETTERS = r'A-Za-z\u0391-\u03a9\u03b1-\u03c9'
RELATION = re.compile(
    r'(?<![\w\\$^_])([' + LETTERS + r'])[ ]*(?:=|[<>](?!=)|[≤≥≠])[ ]*'
    r'(?:-?\d+(?:\.\d+)?|[' + LETTERS + r'])(?![\w\\$^_(\u2032\u2033\u0027])')
OPERAND = r'[' + LETTERS + r'](?:[_^][' + LETTERS + r'0-9])?'
SCRIPTED_RELATION = re.compile(
    r'(?<![\w\\$^_])' + OPERAND + r'[ ]*(?:=|[<>](?!=)|[≤≥≠])[ ]*'
    r'(?:-?\d+(?:\.\d+)?|' + OPERAND + r')(?![\w\\$^_(\u2032\u2033\u0027])')
OPERATORS = frozenset('+-−*/=<>≤≥≠∈∉^_·⋅∖×÷∪∩⊂⊃')
MATH_WORDS = r'(?:sin|cos|tan|log|ln|exp|lim|dim|rank|sup|inf|sum|prod|det|ker|gcd)'


def delimit(markdown: str) -> tuple[str, list[str]]:
    return _delimit(markdown, RELATION, False)


def delimit_scripted(markdown: str) -> tuple[str, list[str]]:
    return _delimit(markdown, SCRIPTED_RELATION, True)


def _delimit(markdown: str, pattern: re.Pattern, scripted: bool) -> tuple[str, list[str]]:
    if not markdown.startswith(MARKER + '\n## ') or '\n\n' not in markdown:
        raise ValueError('Unsupported draft')
    spans = _math_spans(markdown)
    body_start = markdown.index('\n\n') + 2
    body = markdown[body_start:]
    if '://' in body or re.search(r'<[A-Za-z!/][^>]*>', body):
        raise ValueError('Link or markup')
    outside = ''.join(ch if not any(a <= i < b for a, b in spans) else ' '
                      for i, ch in enumerate(markdown))
    depths, stack = {}, []
    for i, char in enumerate(outside):
        depths[i] = len(stack)
        if char in '{([':
            stack.append(char)
        elif char in '})]':
            if not stack or {'}': '{', ')': '(', ']': '['}[char] != stack[-1]:
                raise ValueError('Unbalanced brackets')
            stack.pop()
    if stack:
        raise ValueError('Unbalanced brackets')
    matches = []
    for match in pattern.finditer(markdown):
        start, end = match.span()
        if scripted and not any(char in match.group() for char in '_^'):
            continue
        if start < body_start or depths[start] or any(a <= start < b for a, b in spans):
            continue
        before, after = markdown[body_start:start].rstrip(), markdown[end:].lstrip()
        # Only ordinary boundaries can surround a complete relation. In
        # particular, superscript/subscript glyphs and combining marks are not
        # punctuation boundaries.
        if start > body_start and not (markdown[start - 1].isspace() or markdown[start - 1] in ',.;:!?'):
            continue
        if end < len(markdown) and not (markdown[end].isspace() or markdown[end] in ',.;:!?'):
            continue
        if before[-1:] in OPERATORS or after[:1] in OPERATORS:
            continue
        if re.search(r'(?:^|\W)(?:[' + LETTERS + r']|[A-Za-z]+[_^][A-Za-z0-9{}]+|' + MATH_WORDS + r')\s*$', before):
            continue
        if scripted:
            if re.search(r'(?:^|\W)(?:deg|ord|tr|codim)\s*$', before):
                continue
            if after and after[0] in '≈≃≅∼':
                continue
            if re.match(r'(?:union|intersect|minus|plus|times|tensor|wedge|glued|mod|cap|cup|setminus|x)(?![A-Za-z])', after):
                continue
            if re.match(r'[' + LETTERS + r'](?:[₀-₉₊₋₌₍₎]|[\u0300-\u036f])', after):
                continue
            if re.match(r'[' + LETTERS + r']\s+(?:pi|theta|alpha|beta|gamma|delta)(?![A-Za-z])', after):
                continue
        if (re.match(MATH_WORDS + r'(?![A-Za-z])', after)
                or re.match(r'[' + LETTERS + r']\s*[_^]', after)
                or re.match(r'[' + LETTERS + r']\s+[' + LETTERS + r'](?!\w)', after)
                or re.match(r'(?:,\s*)?(?:…|\.\.\.)', after)
                or re.match(r',\s*\d', after)):
            continue
        matches.append(match)
    result = markdown
    for match in reversed(matches):
        result = result[:match.start()] + '$' + match.group() + '$' + result[match.end():]
    return result, [match.group() for match in matches]
