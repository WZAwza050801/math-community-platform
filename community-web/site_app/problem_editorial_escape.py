"""Recover narrow JSON-escape damage in unreviewed formulas, preserving history."""
import json
import re
import sqlite3
from contextlib import closing

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import readonly, save_draft

RULES = {
    '\b': re.compile('\b' + r'(oldsymbol|igtriangledown|igtriangleup|igwedge|igoplus|igstar|ackslash|ullet|igcup|igcap|iggl|iggr|igg|igl|igr|ig|inom|egin|race|oxed|eta|mod|ar)(?![A-Za-z])'),
    '\f': re.compile('\f' + r'(rac|orall)(?![A-Za-z])'),
    '\t': re.compile('\t' + r'(ext(?=\{)|imes(?![A-Za-z])|heta(?![A-Za-z])|ilde(?![A-Za-z]))'),
    '\r': re.compile('\r' + r'(ho(?![A-Za-z]))'),
}


def recover(draft, source, errors, parsed_failures=None):
    result = draft
    for formula in dict.fromkeys(errors):
        occurrences = result.count(formula)
        # Repeated text is safe only when the renderer identified every occurrence
        # as a failed formula; otherwise one could be literal text or code.
        if occurrences != 1 and (not parsed_failures or occurrences != parsed_failures.count(formula)):
            continue
        corrected = formula
        for control, pattern in RULES.items():
            if control not in source:
                corrected = pattern.sub(lambda m: {'\b': '\\b', '\f': '\\f', '\t': '\\t', '\r': '\\r'}[control] + m.group(1), corrected)
        if corrected != formula:
            result = result.replace(formula, corrected)
    return result


def run(source, editorial, limit=200):
    with closing(readonly(editorial)) as db:
        rows = db.execute("""SELECT e.uid,e.revision,e.markdown,e.title,e.source_hash
            FROM editorial e JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
            WHERE e.status='pending_review' AND
              (instr(e.markdown,char(8))>0 OR instr(e.markdown,char(12))>0 OR
               instr(e.markdown,char(9)||'ext{')>0 OR instr(e.markdown,char(9)||'imes')>0 OR
               instr(e.markdown,char(9)||'heta')>0 OR instr(e.markdown,char(9)||'ilde')>0 OR instr(e.markdown,char(13)||'ho')>0)
            ORDER BY e.uid LIMIT ?""", (limit,)).fetchall()
    before = render_many([(u, r, m) for u, r, m, _, _ in rows])
    with closing(readonly(source)) as db:
        originals = {u: db.execute('SELECT statement FROM problems WHERE problem_uid=?', (u,)).fetchone()[0] for u, *_ in rows}
    def candidates(markdown, result):
        found = list(result['errors'])
        for formula in result.get('control_formulas', []):
            for start, end in [('$$', '$$'), ('\\[', '\\]'), ('\\(', '\\)'), ('$', '$')]:
                raw = start + formula + end
                if markdown.count(raw) == 1:
                    found.append(raw)
                    break
        return found
    changed = {u: recover(m, originals[u], candidates(m, before[u]), before[u]['errors']) for u, r, m, _, _ in rows}
    after = render_many([(u, r, changed[u]) for u, r, m, _, _ in rows])
    saved = 0
    for uid, revision, markdown, title, source_hash in rows:
        if changed[uid] != markdown and after[uid]['fallbacks'] <= before[uid]['fallbacks'] and after[uid]['rendered'] >= before[uid]['rendered']:
            save_draft(editorial, uid, source_hash, title, changed[uid],
                       json.dumps({'kind': 'json_escape_recovery', 'source': 'editorial source comparison'}),
                       revision, status='pending_review')
            saved += 1
    return {'examined': len(rows), 'improved': saved}
