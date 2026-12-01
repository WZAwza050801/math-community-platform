"""Read version-bound, regenerable scan hints for unlinked cards."""
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256

FORMAT = 'research-card-draft-scan-l188-v2'


def manifest_matches(db: sqlite3.Connection, schema: str = 'main') -> bool:
    rows = db.execute(f'SELECT format,renderer_sha256 FROM {schema}.scan_manifest').fetchall()
    return len(rows) == 1 and tuple(rows[0]) == (FORMAT, renderer_sha256())


def read_card_scan(path: Path, card_id: str, source: str, draft: dict | None) -> dict | None:
    with closing(readonly(path)) as db:
        db.row_factory = sqlite3.Row
        if not manifest_matches(db):
            raise ValueError('Scan version or renderer does not match')
        text = draft['markdown'] if draft else source
        row = db.execute('''SELECT rendered,fallbacks,warning,format_issue,controls,syntax_flag,bare_macro_flag
            FROM card_draft_scan WHERE card_id=? AND source_hash=? AND revision=? AND content_hash=? AND kind=?''',
            (card_id, digest(source), draft['revision'] if draft else 0, digest(text), 'draft' if draft else 'raw')).fetchone()
        if row is None:
            return None
        result = dict(row)
        result['scanned_at'] = db.execute('SELECT created_at FROM scan_manifest').fetchone()[0]
        return result


def labels(scan: dict) -> list[str]:
    result = []
    if scan['fallbacks'] or scan['warning']:
        result.append('公式排版提示')
    if scan['syntax_flag']:
        result.append('公式定界符待核对')
    if scan['bare_macro_flag']:
        result.append('疑似裸 LaTeX 命令')
    if scan['format_issue'] or scan['controls']:
        result.append('格式或控制字符待核对')
    return result
