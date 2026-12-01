"""Audit candidate drafts using the exact JavaScript renderer shipped by the site."""
from __future__ import annotations

import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_store import readonly


def audit(editorial: Path, limit: int = 200) -> int:
    with closing(readonly(editorial)) as db:
        rows = db.execute('''SELECT e.uid,e.revision,e.markdown FROM editorial e
            LEFT JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
            WHERE e.status='pending_review' AND a.uid IS NULL ORDER BY e.uid LIMIT ?''', (limit,)).fetchall()
    if not rows:
        return 0
    script = Path(__file__).resolve().parent.parent / 'scripts' / 'audit_editorial_math.cjs'
    data = ''.join(json.dumps({'uid': uid, 'revision': revision, 'markdown': markdown}, ensure_ascii=True) + '\n'
                   for uid, revision, markdown in rows)
    completed = subprocess.run(['node', str(script)], input=data, capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=120, check=True)
    parsed = [json.loads(line) for line in completed.stdout.splitlines()]
    expected = {(uid, rev) for uid, rev, _ in rows}
    if len(parsed) != len(rows) or any('error' in x for x in parsed) or {(x['uid'], x['revision']) for x in parsed} != expected:
        raise ValueError('Incomplete math audit; nothing was stored')
    count = 0
    with closing(sqlite3.connect(editorial)) as db, db:
        for row in parsed:
            current = db.execute('SELECT revision FROM editorial WHERE uid=?', (row['uid'],)).fetchone()
            if current and current[0] == row['revision']:
                db.execute('INSERT OR REPLACE INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES (?,?,?,?,?)',
                           (row['uid'], row['revision'], row['rendered'], row['fallbacks'], int(row['warning'])))
                count += 1
    return count
