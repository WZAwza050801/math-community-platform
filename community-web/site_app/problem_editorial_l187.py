"""Repair a narrow class of damaged formula openers without rewriting prose."""
import json
import re
from contextlib import closing

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import readonly, save_draft


def restore_openers(markdown, source):
    if '\t' in source:
        return markdown, []
    result, commands = markdown, []
    for tail in ('ext{', 'heta', 'ilde'):
        old = '$\t' + tail
        new = '$\\t' + tail
        if result.count(old) == 1:
            result = result.replace(old, new, 1)
            commands.append('\\t' + tail)
    return result, commands


def verified_openers(markdown, commands, observed):
    # Require each restored opener to be parsed as the start of an actual formula,
    # and to be unique in the original Markdown, not a code span or prose fragment.
    for command in commands:
        if not any(formula.startswith(command) and markdown.count('$' + formula + '$') == 1 for formula in observed):
            return False
    return bool(commands)


INLINE_DOUBLE = re.compile(r'(?<!\\)\\\\(?=(?:text|geq|leq|ge|le|varphi|lambda|infty|mathbb|times|circ|frac|det|bigl|bigr|to|in)(?![A-Za-z]))')


def restore_inline_double(markdown, source, formulas):
    if '\\\\' in source:
        return markdown
    result = markdown
    for formula in dict.fromkeys(formulas):
        if '\n' in formula or any(x in formula for x in ('\\begin', '\\substack', '\\array')):
            continue
        corrected = INLINE_DOUBLE.sub(lambda _: '\\', formula)
        if corrected == formula:
            continue
        for start, end in [('\\(', '\\)'), ('$', '$')]:
            raw = start + formula + end
            if result.count(raw) == 1:
                result = result.replace(raw, start + corrected + end, 1)
                break
    return result


def run_inline(source, editorial):
    with closing(readonly(editorial)) as db:
        rows = [row for row in db.execute("SELECT uid,revision,markdown,title,source_hash FROM editorial WHERE status='pending_review'") if '\\\\' in row[2]]
    with closing(readonly(source)) as db:
        originals = {u: db.execute('SELECT statement FROM problems WHERE problem_uid=?', (u,)).fetchone()[0] for u, *_ in rows}
    before = render_many([(u, r, m) for u, r, m, _, _ in rows])
    changed = {u: restore_inline_double(m, originals[u], before[u]['inline_formulas']) for u, r, m, _, _ in rows}
    after = render_many([(u, r, changed[u]) for u, r, m, _, _ in rows])
    saved = 0
    for uid, revision, markdown, title, source_hash in rows:
        if (changed[uid] != markdown and after[uid]['fallbacks'] <= before[uid]['fallbacks']
                and after[uid]['rendered'] >= before[uid]['rendered']):
            save_draft(editorial, uid, source_hash, title, changed[uid],
                       json.dumps({'kind': 'inline_double_escape_l187'}), revision, status='pending_review')
            saved += 1
    return {'examined': len(rows), 'improved': saved}


def expand_recorded_macros(markdown, errors, macros):
    result = markdown
    for raw in dict.fromkeys(errors):
        if result.count(raw) != errors.count(raw):
            continue
        expanded = re.sub(r'\\[A-Za-z]+', lambda m: macros.get(m.group(), m.group()), raw)
        if expanded != raw:
            result = result.replace(raw, expanded)
    return result


def run_recorded_macros(editorial):
    with closing(readonly(editorial)) as db:
        rows = db.execute("""SELECT e.uid,e.revision,e.markdown,e.title,e.source_hash
            FROM editorial e JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
            WHERE e.status='pending_review' AND a.fallbacks>0 AND EXISTS
            (SELECT 1 FROM editorial_source_macro m WHERE m.uid=e.uid) ORDER BY e.uid""").fetchall()
        evidence = {}
        for uid, *_ in rows:
            values = db.execute('SELECT arxiv,macro,definition,source_sha FROM editorial_source_macro WHERE uid=?', (uid,)).fetchall()
            if len({(v[0], v[3]) for v in values}) == 1:
                evidence[uid] = {'macros': {v[1]: v[2] for v in values}, 'arxiv': values[0][0], 'source_sha256': values[0][3]}
    rows = [row for row in rows if row[0] in evidence]
    before = render_many([(u, r, m) for u, r, m, _, _ in rows])
    changed = {u: expand_recorded_macros(m, before[u]['errors'], evidence[u]['macros']) for u, r, m, _, _ in rows}
    after = render_many([(u, r, changed[u]) for u, r, m, _, _ in rows])
    saved = 0
    for uid, revision, markdown, title, source_hash in rows:
        if changed[uid] != markdown and after[uid]['fallbacks'] < before[uid]['fallbacks']:
            provenance = json.dumps({'kind': 'source_macro_exact_l187', 'arxiv': evidence[uid]['arxiv'],
                                     'source_sha256': evidence[uid]['source_sha256']})
            save_draft(editorial, uid, source_hash, title, changed[uid], provenance, revision, status='pending_review')
            saved += 1
    return {'examined': len(rows), 'improved': saved}


def run(source, editorial, limit=500):
    with closing(readonly(editorial)) as db:
        rows = db.execute("""SELECT e.uid,e.revision,e.markdown,e.title,e.source_hash
            FROM editorial e JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
            WHERE e.status='pending_review' AND (a.fallbacks>0 OR a.warning>0)
              AND (instr(e.markdown,'$'||char(9)||'ext{')>0 OR instr(e.markdown,'$'||char(9)||'heta')>0
                   OR instr(e.markdown,'$'||char(9)||'ilde')>0)
            ORDER BY e.uid LIMIT ?""", (limit,)).fetchall()
    with closing(readonly(source)) as db:
        originals = {u: db.execute('SELECT statement FROM problems WHERE problem_uid=?', (u,)).fetchone()[0] for u, *_ in rows}
    proposals = {u: restore_openers(m, originals[u]) for u, r, m, _, _ in rows}
    before = render_many([(u, r, m) for u, r, m, _, _ in rows])
    after = render_many([(u, r, proposals[u][0]) for u, r, m, _, _ in rows])
    saved = 0
    for uid, revision, markdown, title, source_hash in rows:
        candidate, commands = proposals[uid]
        if (candidate != markdown and verified_openers(candidate, commands, after[uid]['observed_formulas'])
                and after[uid]['fallbacks'] < before[uid]['fallbacks']):
            save_draft(editorial, uid, source_hash, title, candidate,
                       json.dumps({'kind': 'json_math_opener_l187'}), revision, status='pending_review')
            saved += 1
    return {'examined': len(rows), 'improved': saved}
