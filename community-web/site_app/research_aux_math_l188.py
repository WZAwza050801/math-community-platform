"""Identity of the code used to scan the raw canonical statement."""
import hashlib
import re
import sqlite3
from contextlib import closing
from pathlib import Path


_CONTROL = re.compile(r'[\x00-\x09\x0b-\x1f\x7f]')
_DAMAGING_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_SUSPECT_TEX_TAB = re.compile(r'\t(?:ext(?:bf|it|rm|sf|tt|braceleft|braceright)?|o|imes|heta|au|ilde)(?![A-Za-z])')
_SUSPECT_TEX_NEWLINE = re.compile(r'(?<![\\$])\$(?!\$)[^$\n`]{0,500}\n(?:u|abla)(?![A-Za-z])[^$\n`]{0,500}\$(?!\$)')


def has_suspicious_control(value: str | None) -> bool:
    # Tabs and carriage returns can be legitimate, but can also be escaped TeX.
    return bool(_CONTROL.search(value or ''))


def has_damaging_control(value: str | None) -> bool:
    """Detect non-whitespace controls without treating tabs or line endings as damage."""
    return bool(_DAMAGING_CONTROL.search(value or ''))


def has_pictographic_source_symbol(value: str | None) -> bool:
    """Flag pictographs for source comparison; they may be intentional text."""
    return any(0x1F000 <= ord(char) <= 0x1FAFF for char in (value or ''))


def has_suspected_tex_tab(value: str | None) -> bool:
    """Flag a tab followed by a known TeX command suffix; it is only a clue."""
    return bool(_SUSPECT_TEX_TAB.search(value or ''))


def has_suspected_tex_newline(value: str | None) -> bool:
    """Flag a possible escaped command split by a newline inside inline math."""
    text = value or ''
    if '`' in text or ('\nu' not in text and '\nabla' not in text):
        return False
    return bool(_SUSPECT_TEX_NEWLINE.search(text))


def renderer_sha256() -> str:
    root = Path(__file__).resolve().parent.parent
    digest = hashlib.sha256()
    for name in ('site_app/static/problem-math.js', 'site_app/static/vendor/katex/katex.min.js',
                 'scripts/audit_editorial_math.cjs'):
        digest.update(name.encode('ascii') + b'\0')
        digest.update((root / name).read_bytes())
        digest.update(b'\0')
    return digest.hexdigest()


def body_audit_available(path: Path | None) -> bool:
    if path is None:
        return False
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        manifest = db.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()
        return len(manifest) == 1 and tuple(manifest[0]) == ('research-body-math-scan-l188-v1', renderer_sha256())


def body_audit_for(path: Path | None, uid: str, revision: int, source_hash: str, markdown: str) -> dict | None:
    if not body_audit_available(path):
        return None
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('''SELECT rendered,fallbacks,warning FROM body_math_scan
            WHERE uid=? AND revision=? AND source_hash=? AND draft_sha256=?''',
            (uid, revision, source_hash, hashlib.sha256((markdown or '').encode('utf-8')).hexdigest())).fetchone()
        return dict(row) if row else None
