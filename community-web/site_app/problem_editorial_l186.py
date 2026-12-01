"""Use per-paper macro evidence to propose source-bound, unreviewed formula fixes."""
import json
import os
import re
import sqlite3
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import apply_replacements, render_many, request_fix
from site_app.problem_editorial_store import readonly, save_draft
from site_app.problem_macro_extract import BODY, MACRO


def validated_evidence(rows, source_ids):
    result = {}
    for row in rows:
        uid, arxiv, sha, macros = row.get('uid'), row.get('arxiv'), row.get('source_sha256'), row.get('macros')
        if uid in result or source_ids.get(uid) != arxiv or not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or not isinstance(macros, dict):
            raise ValueError('Unmatched or duplicate source evidence')
        if any(not isinstance(k, str) or not MACRO.fullmatch(k) or not isinstance(v, str) or not re.fullmatch(BODY, v) for k, v in macros.items()):
            raise ValueError('Unsupported source macro')
        result[uid] = row
    return result


def store_evidence(editorial, rows, source_ids):
    evidence = validated_evidence(rows, source_ids)
    with closing(sqlite3.connect(editorial)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS editorial_source_macro
            (uid TEXT, arxiv TEXT, macro TEXT, definition TEXT, source_sha TEXT, PRIMARY KEY(uid,macro))''')
        for uid, item in evidence.items():
            for macro, definition in item['macros'].items():
                old = db.execute('SELECT arxiv,definition,source_sha FROM editorial_source_macro WHERE uid=? AND macro=?', (uid, macro)).fetchone()
                if old and old != (item['arxiv'], definition, item['source_sha256']):
                    raise ValueError('Conflicting stored macro evidence')
                db.execute('INSERT OR IGNORE INTO editorial_source_macro VALUES (?,?,?,?,?)',
                           (uid, item['arxiv'], macro, definition, item['source_sha256']))
    return len(evidence)


def run(snapshot, source, editorial, evidence_file, limit=50, workers=8, second_pass=False):
    key = os.environ.get('EDITORIAL_API_KEY', '')
    if not key or not 1 <= limit <= 100 or not 1 <= workers <= 8:
        raise ValueError('Missing key or unsafe batch limits')
    with closing(readonly(snapshot)) as db:
        ids = dict(db.execute('SELECT c.canonical_uid,p.arxiv_id FROM canonical_problem c JOIN problems p ON p.id=c.rep_card_id'))
    evidence = validated_evidence(json.loads(Path(evidence_file).read_text(encoding='utf-8')), ids)
    table = 'editorial_l186_v2_attempt' if second_pass else 'editorial_l186_attempt'
    with closing(sqlite3.connect(editorial)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS ' + table + '(uid TEXT PRIMARY KEY, revision INTEGER, result TEXT, evidence_sha TEXT, usage TEXT)')
        db.commit()
        rows = db.execute('''SELECT e.uid,e.revision,e.markdown,e.title,e.source_hash FROM editorial e
          JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
          LEFT JOIN ''' + table + ''' t ON t.uid=e.uid
          WHERE e.status='pending_review' AND a.fallbacks>0 AND t.uid IS NULL ORDER BY e.uid''').fetchall()
    rows = [row for row in rows if row[0] in evidence][:limit]
    if not rows:
        return {'attempted': 0}
    before = render_many([(u, r, m) for u, r, m, _, _ in rows])
    with closing(readonly(source)) as db:
        statements = {row[0]: db.execute('SELECT statement FROM problems WHERE problem_uid=?', (row[0],)).fetchone()[0] for row in rows}
    def propose(row):
        uid, revision, markdown, title, source_hash = row
        try:
            proposal, usage = request_fix(statements[uid], before[uid]['errors'], evidence[uid]['macros'], key)
            revised = apply_replacements(markdown, before[uid]['errors'], proposal.get('replacements'), evidence[uid]['macros'])
            return uid, revised, usage, False
        except (urllib.error.URLError, TimeoutError):
            return uid, markdown, {}, True
        except (ValueError, KeyError, TypeError):
            return uid, markdown, {}, False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        proposed = {item[0]: item for item in pool.map(propose, rows)}
    after = render_many([(u, r, proposed[u][1]) for u, r, *_ in rows])
    total = {'attempted': 0, 'improved': 0, 'unchanged': 0, 'failed': 0}
    for uid, revision, markdown, title, source_hash in rows:
        _, revised, usage, failed = proposed[uid]
        outcome = 'failed' if failed else 'unchanged'
        if not failed and revised != markdown and after[uid]['fallbacks'] < before[uid]['fallbacks']:
            provenance = json.dumps({'kind': 'source_macro_l186', 'model': 'deepseek-flash', 'arxiv': evidence[uid]['arxiv'],
                                     'source_sha256': evidence[uid]['source_sha256'], 'usage': usage})
            try:
                save_draft(editorial, uid, source_hash, title, revised, provenance, revision, status='pending_review')
                outcome = 'improved'
            except ValueError:
                outcome = 'failed'
        with closing(sqlite3.connect(editorial)) as db, db:
            db.execute('INSERT INTO ' + table + ' VALUES (?,?,?,?,?)', (uid, revision, outcome, evidence[uid]['source_sha256'], json.dumps(usage)))
        total['attempted'] += 1
        total[outcome] += 1
    return total
