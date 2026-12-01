"""Version-bound hints for possibly unmarked or ambiguously escaped math."""
import hashlib
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import digest, readonly

FORMAT = 'research-math-hints-l188-v1'
ASCII_HINT = re.compile(r'[A-Za-z][_^][A-Za-z0-9{]|[A-Za-z0-9)]\s*[=<>]\s*[A-Za-z0-9(]')
DOUBLED = re.compile(r'(?<!\\)\\\\[A-Za-z]+')


def rules_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _escaped(text: str, position: int) -> bool:
    count = 0
    while position and text[position - 1] == '\\':
        count += 1
        position -= 1
    return count % 2 == 1


def _math_spans(text: str) -> list[tuple[int, int]]:
    if '`' in text or re.search(r'[\x00-\x09\x0b-\x1f\x7f]', text):
        raise ValueError('code_or_control_character')
    spans, i = [], 0
    while i < len(text):
        opener = closer = ''
        if not _escaped(text, i) and text.startswith('$$', i):
            opener = closer = '$$'
        elif not _escaped(text, i) and text.startswith(r'\(', i):
            opener, closer = r'\(', r'\)'
        elif not _escaped(text, i) and text.startswith(r'\[', i):
            opener, closer = r'\[', r'\]'
        elif text[i] == '$' and not _escaped(text, i):
            if i + 1 >= len(text) or text[i + 1].isspace():
                raise ValueError('ambiguous_dollar')
            opener = closer = '$'
        if not opener:
            i += 1
            continue
        end = i + len(opener)
        while True:
            end = text.find(closer, end)
            if end < 0 or (opener == '$' and '\n' in text[i:end]):
                raise ValueError('unclosed_math')
            if not _escaped(text, end):
                if closer == '$' and (text.startswith('$$', end) or text[end - 1].isspace()):
                    raise ValueError('ambiguous_dollar')
                break
            end += len(closer)
        spans.append((i, end + len(closer)))
        i = end + len(closer)
    return spans


def flags(text: str) -> tuple[int, int, int]:
    try:
        spans = _math_spans(text)
    except ValueError:
        return 0, 0, 1
    body_start = text.index('\n\n') + 2 if text.startswith('<!-- problem-markdown-v1 -->\n## ') and '\n\n' in text else 0
    bare = any(match.start() >= body_start and not any(a <= match.start() < b for a, b in spans)
               for match in ASCII_HINT.finditer(text))
    doubled = any(any(a <= match.start() < b for a, b in spans) for match in DOUBLED.finditer(text))
    return int(bare), int(doubled), 0


def manifest_matches(db: sqlite3.Connection, schema: str = 'main') -> bool:
    table = db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name='hint_scan_manifest'").fetchone()
    if not table:
        return False
    rows = db.execute(f'SELECT format,rules_sha256 FROM {schema}.hint_scan_manifest').fetchall()
    return len(rows) == 1 and tuple(rows[0]) == (FORMAT, rules_sha256())


def read_hints(path: Path, uid: str, source: str, revision: int, markdown: str) -> dict | None:
    with closing(readonly(path)) as db:
        db.row_factory = sqlite3.Row
        if not manifest_matches(db):
            return None
        row = db.execute('''SELECT bare_ascii,doubled_escape,unparsed FROM body_math_hints
            WHERE uid=? AND revision=? AND source_hash=? AND draft_sha256=?''',
            (uid, revision, digest(source), digest(markdown))).fetchone()
        return dict(row) if row is not None else None
