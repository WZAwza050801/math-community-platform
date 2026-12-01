"""Preview and apply checked, source-exact math delimiters to canonical drafts."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_canonical_math_pilot_l188 import MODEL, VERSION, build_candidate
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT = 'l188-canonical-ascii-math-batch-v1'
KIND = 'l188_canonical_ascii_math_v1'


def _prepare(db: sqlite3.Connection, jobs: list[Path]) -> dict:
    if not jobs or len(jobs) > 20:
        raise ValueError('Invalid job count')
    identity = renderer_sha256()
    receipts, seen = [], set()
    for job in jobs:
        with closing(readonly(job)) as task_db:
            if (task_db.execute('SELECT model,prompt_version FROM manifest').fetchall() != [(MODEL, VERSION)] or
                    task_db.execute('SELECT sha256 FROM renderer_manifest').fetchall() != [(identity,)]):
                raise ValueError('Job or renderer changed')
            for row in task_db.execute('''SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,
                input_tokens,output_tokens FROM tasks WHERE state='ready' ORDER BY uid'''):
                if row[0] != 'canonical' or row[1] in seen:
                    raise ValueError('Invalid or duplicate task')
                seen.add(row[1]); receipts.append(row)
    items = []
    for _, uid, source_hash, revision, old_hash, proposal, new_hash, inputs, outputs in receipts:
        if revision != 1:
            raise ValueError('Only first-version drafts are eligible')
        source = db.execute('SELECT statement FROM source.problems WHERE problem_uid=?', (uid,)).fetchone()
        current = db.execute('''SELECT source_hash,draft_source_hash,title,markdown,status,provenance,revision,in_source
                                FROM editorial WHERE uid=?''', (uid,)).fetchone()
        old = db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=1', (uid,)).fetchone()
        manual = db.execute("SELECT 1 FROM editorial_history WHERE uid=? AND status='draft' LIMIT 1", (uid,)).fetchone()
        if not source or not current or not old or manual or digest(source[0] or '') != source_hash:
            raise ValueError('Source or draft missing: ' + uid)
        try:
            kind = json.loads(old[4]).get('kind')
        except (TypeError, ValueError, AttributeError):
            kind = None
        if (kind not in ('machine_draft', 'machine_rewrite') or old[0] != source_hash or old[3] != 'pending_review'
                or digest(old[2]) != old_hash or current[0] != source_hash or current[1] != source_hash or not current[7]):
            raise ValueError('Old draft or source changed: ' + uid)
        revised, expressions = build_candidate(old[2], json.loads(proposal))
        if not expressions or digest(revised) != new_hash:
            raise ValueError('Candidate changed: ' + uid)
        already = False
        if current[6] == 1 and current[4] == 'pending_review' and current[2:4] == old[1:3] and current[5] == old[4]:
            pass
        elif current[6] == 2 and current[4] == 'pending_review' and current[2] == old[1] and current[3] == revised:
            try:
                provenance = json.loads(current[5])
            except (TypeError, ValueError):
                raise ValueError('Current provenance changed: ' + uid)
            if provenance.get('kind') != KIND or provenance.get('previous_revision') != 1:
                raise ValueError('Unrelated current revision: ' + uid)
            already = True
        else:
            raise ValueError('Current draft changed: ' + uid)
        items.append({'uid': uid, 'source_hash': source_hash, 'title': old[1], 'old': old[2], 'new': revised,
                      'expressions': expressions, 'proposal': proposal, 'input_tokens': inputs, 'output_tokens': outputs,
                      'already': already})
    for i in range(0, len(items), 100):
        batch = items[i:i + 100]
        before = render_many([(x['uid'], 1, x['old']) for x in batch])
        after = render_many([(x['uid'], 2, x['new']) for x in batch])
        for item in batch:
            a, b = before[item['uid']], after[item['uid']]
            remaining = list(b['observed_formulas'])
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or
                    b['rendered'] != a['rendered'] + len(item['expressions'])):
                raise ValueError('Formula rendering changed: ' + item['uid'])
            for expression in item['expressions']:
                if expression not in remaining:
                    raise ValueError('Formula was not rendered: ' + item['uid'])
                remaining.remove(expression)
            if sorted(remaining) != sorted(a['observed_formulas']):
                raise ValueError('Existing formulas changed: ' + item['uid'])
            item['audit'] = b
    if renderer_sha256() != identity:
        raise ValueError('Renderer changed')
    return {'format': FORMAT, 'renderer_sha256': identity, 'items': sorted(items, key=lambda x: x['uid'])}


def report_for(plan: dict) -> dict:
    return {'format': FORMAT, 'renderer_sha256': plan['renderer_sha256'], 'items': [
        {'uid': x['uid'], 'source_hash': x['source_hash'], 'old_hash': digest(x['old']), 'new_hash': digest(x['new']),
         'proposal_hash': digest(x['proposal']), 'expressions': len(x['expressions']),
         'input_tokens': x['input_tokens'], 'output_tokens': x['output_tokens']} for x in plan['items']]}


def _read(site: Path, editorial: Path, jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db, jobs)


def preview(site: Path, editorial: Path, jobs: list[Path]) -> dict:
    return report_for(_read(site, editorial, jobs))


def apply(report: dict, site: Path, editorial: Path, jobs: list[Path], metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    initial = _read(site, editorial, jobs)
    if report_for(initial) != report or not initial['items']:
        raise ValueError('Preview changed or no candidates')
    if all(x['already'] for x in initial['items']):
        return {'applied': 0, 'already_applied': len(initial['items'])}
    backup(site, editorial, metadata, reviews, backup_dir)
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    lock = site.with_name('.' + site.name + '.l188-refresh.lock'); token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri() + '?mode=rw', uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source', (site.as_uri() + '?mode=ro',)); db.execute('BEGIN IMMEDIATE')
            plan = _prepare(db, jobs)
            if report_for(plan) != report:
                raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:
                    continue
                provenance = json.dumps({'kind': KIND, 'model': MODEL, 'prompt_version': VERSION, 'previous_revision': 1,
                    'proposal_hash': digest(x['proposal']), 'expressions': len(x['expressions']),
                    'input_tokens': x['input_tokens'], 'output_tokens': x['output_tokens'], 'math_review': 'pending'}, sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=2,provenance=? WHERE uid=?', (x['new'], provenance, x['uid']))
                db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                              VALUES(?,2,?,?,?,'pending_review',?)''', (x['uid'], x['source_hash'], x['title'], x['new'], provenance))
                a = x['audit']
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,2,?,?,?)',
                           (x['uid'], a['rendered'], a['fallbacks'], int(a['warning'])))
                previous = db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=1 AND verdict='needs_revision'", (x['uid'],)).fetchall()
                for model, notes, when in previous:
                    inherited = f'沿用第 1 版的机器疑点（{when}）；新稿未重新核对，需继续核查。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                                  VALUES(?,?,?,?,'needs_revision',?,?)''',
                               (x['uid'], 2, x['source_hash'], 'l188-carried:' + model, inherited,
                                json.dumps({'kind': 'carried_forward', 'original_revision': 1})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not x['already'] for x in plan['items']), 'already_applied': sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--job', type=Path, action='append', required=True)
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'preview':
        report = preview(args.site, args.editorial, args.job)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        result = {'ready': len(report['items']), 'expressions': sum(x['expressions'] for x in report['items'])}
    else:
        if not all((args.metadata, args.reviews, args.backup_dir)):
            parser.error('apply requires metadata, reviews and backup-dir')
        result = apply(json.loads(args.report.read_text(encoding='utf-8')), args.site, args.editorial, args.job,
                       args.metadata, args.reviews, args.backup_dir)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
