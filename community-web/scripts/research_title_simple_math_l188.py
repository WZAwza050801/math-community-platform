"""Add source-backed delimiters to isolated math notation in machine titles."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.research_card_draft_math_l188 import SIMPLE
from scripts.research_damaged_source_reformat_l188 import OLD_KINDS, _kind
from scripts.research_source_paragraphs_l188 import BASE_KIND, BASE_PARAGRAPH_KIND, KIND as PARAGRAPH_KIND, SOURCE_KIND
from scripts.research_source_simple_math_l188 import delimit
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import has_suspicious_control, renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT = 'research-title-simple-math-l188-v1'
SCAN_FORMAT = 'research-body-math-scan-l188-v1'
REPAIR = 'l188_source_backed_title_simple_math_v1'
MACHINE_KINDS = OLD_KINDS | {SOURCE_KIND, PARAGRAPH_KIND, BASE_KIND, BASE_PARAGRAPH_KIND,
    'source_macro_l186', 'source_macro_exact_l187', 'source_macro_exact_l188_batch_v1',
    'l188_machine_paragraph_boundaries_v1', 'l188_canonical_ascii_math_v1',
    'l188_machine_text_escape_repair', 'l188_machine_control_escape_repair',
    'l188_machine_arrow_escape_repair', 'l188_machine_newline_escape_repair', 'latex_repair'}


def delimit_title(title: str, source: str) -> tuple[str, list[str]]:
    if not isinstance(title, str) or not isinstance(source, str) or '://' in source:
        return title, []
    wrapper = MARKER + '\n## title\n\n' + title
    revised, added = delimit(wrapper)
    source_tokens = {match.group() for match in SIMPLE.finditer(source)}
    if not added or any(value not in source_tokens for value in added):
        return title, []
    return revised.split('\n\n', 1)[1], added


def _prepare(db: sqlite3.Connection, audit: Path) -> dict:
    identity = renderer_sha256()
    with closing(readonly(audit)) as scan:
        if scan.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall() != [(SCAN_FORMAT, identity)]:
            raise ValueError('Scan or renderer changed')
        rows = scan.execute('''SELECT uid,revision,source_hash,draft_sha256 FROM body_math_scan
                               WHERE fallbacks=0 AND warning=0 ORDER BY uid''').fetchall()
    items = []
    for uid, revision, sha, old_hash in rows:
        source = db.execute('SELECT statement FROM source.problems WHERE problem_uid=?', (uid,)).fetchone()
        old = db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?', (uid, revision)).fetchone()
        current = db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?', (uid,)).fetchone()
        histories = db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?', (uid,)).fetchall()
        if (not source or not isinstance(source[0], str) or not old or not current or not histories
                or any(status != 'pending_review' or _kind(provenance) not in MACHINE_KINDS for status, provenance in histories)
                or _kind(old[4]) not in MACHINE_KINDS or old[3] != 'pending_review'
                or old[0] != sha or digest(source[0]) != sha or digest(old[2]) != old_hash
                or current[1] != sha or current[2] != sha or current[5] != 'pending_review' or not current[6]
                or db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1', (uid,)).fetchone()):
            continue
        title = old[1]
        if (not isinstance(title, str) or not title or has_suspicious_control(title) or '\n' in title
                or len(title) > 250 or not old[2].startswith(MARKER + '\n## ' + title + '\n\n')):
            continue
        try:
            new_title, added = delimit_title(title, source[0])
            provenance = json.loads(old[4])
        except (ValueError, TypeError, AttributeError):
            continue
        if not added or not isinstance(provenance, dict):
            continue
        revised = MARKER + '\n## ' + new_title + '\n\n' + old[2].split('\n\n', 1)[1]
        already = False
        if current == (revision, sha, sha, title, old[2], 'pending_review', 1, old[4]):
            pass
        elif current[0] == revision + 1 and current[3] == new_title and current[4] == revised:
            try:
                current_provenance = json.loads(current[7])
            except (TypeError, ValueError) as exc:
                raise ValueError('Current provenance changed: ' + uid) from exc
            repair = current_provenance.get('title_notation_repair') if isinstance(current_provenance, dict) else None
            if (not isinstance(repair, dict) or repair.get('kind') != REPAIR
                    or repair.get('previous_revision') != revision or repair.get('old_title_sha256') != digest(title)
                    or _kind(current[7]) != _kind(old[4])):
                raise ValueError('Current provenance changed: ' + uid)
            already = True
        else:
            raise ValueError('Current draft changed: ' + uid)
        items.append({'uid': uid, 'revision': revision, 'source_hash': sha, 'old': old, 'new_title': new_title,
                      'new': revised, 'added': added, 'provenance': provenance, 'already': already})
    safe = []
    for start in range(0, len(items), 100):
        batch = items[start:start+100]
        before = render_many([(x['uid'], x['revision'], x['old'][2]) for x in batch])
        after = render_many([(x['uid'], x['revision']+1, x['new']) for x in batch])
        for x in batch:
            a, b = before[x['uid']], after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning']
                    or b['rendered'] != a['rendered'] + len(x['added'])
                    or Counter(b['observed_formulas']) != Counter(a['observed_formulas']) + Counter(x['added'])):
                continue
            x['audit'] = b
            safe.append(x)
    if identity != renderer_sha256():
        raise ValueError('Renderer changed')
    return {'format': FORMAT, 'renderer_sha256': identity, 'items': safe}


def report_for(plan: dict) -> dict:
    return {'format': FORMAT, 'renderer_sha256': plan['renderer_sha256'], 'items': [
        {'uid': x['uid'], 'revision': x['revision'], 'source_hash': x['source_hash'],
         'old_title_hash': digest(x['old'][1]), 'old_hash': digest(x['old'][2]),
         'old_provenance_hash': digest(x['old'][4]), 'new_title_hash': digest(x['new_title']),
         'new_hash': digest(x['new']), 'expressions': len(x['added'])} for x in plan['items']]}


def _attach(db: sqlite3.Connection, site: Path, reviews: Path) -> None:
    db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri() + '?mode=ro',))
    db.execute('ATTACH DATABASE ? AS reviews', (reviews.resolve(strict=True).as_uri() + '?mode=ro',))


def _read(site: Path, editorial: Path, audit: Path, reviews: Path) -> dict:
    with closing(readonly(editorial)) as db:
        _attach(db, site, reviews)
        db.execute('BEGIN')
        return _prepare(db, audit)


def preview(site: Path, editorial: Path, audit: Path, reviews: Path) -> dict:
    return report_for(_read(site, editorial, audit, reviews))


def apply(report: dict, site: Path, editorial: Path, audit: Path, metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    initial = _read(site, editorial, audit, reviews)
    if report_for(initial) != report or not initial['items']:
        raise ValueError('Preview changed or no candidates')
    if all(x['already'] for x in initial['items']):
        return {'applied': 0, 'already_applied': len(initial['items'])}
    backup(site, editorial, metadata, reviews, backup_dir)
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    lock = site.with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri() + '?mode=rw', uri=True)) as db:
            _attach(db, site, reviews)
            db.execute('BEGIN IMMEDIATE')
            plan = _prepare(db, audit)
            if report_for(plan) != report:
                raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:
                    continue
                revision = x['revision'] + 1
                provenance = dict(x['provenance'])
                provenance['title_notation_repair'] = {'kind': REPAIR, 'previous_revision': x['revision'],
                    'old_title_sha256': digest(x['old'][1]), 'expressions': len(x['added'])}
                encoded = json.dumps(provenance, ensure_ascii=True, sort_keys=True)
                db.execute('UPDATE editorial SET title=?,markdown=?,revision=?,provenance=? WHERE uid=?',
                           (x['new_title'], x['new'], revision, encoded, x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (x['uid'], revision, x['source_hash'], x['new_title'], x['new'], encoded))
                a = x['audit']
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                           (x['uid'], revision, a['rendered'], a['fallbacks'], int(a['warning'])))
                for model, notes, when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'", (x['uid'], x['revision'])).fetchall():
                    note = f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版仅为标题中的孤立记号补定界符，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)",
                               (x['uid'], revision, x['source_hash'], 'l188-carried:' + model, note,
                                json.dumps({'kind': 'carried_forward', 'original_revision': x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not x['already'] for x in plan['items']), 'already_applied': sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'audit', 'reviews', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('metadata', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'preview':
        report = preview(args.site, args.editorial, args.audit, args.reviews)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        result = {'ready': len(report['items']), 'expressions': sum(x['expressions'] for x in report['items'])}
    else:
        if not args.metadata or not args.backup_dir:
            parser.error('apply requires metadata and backup directory')
        result = apply(json.loads(args.report.read_text(encoding='utf-8')), args.site, args.editorial, args.audit,
                       args.metadata, args.reviews, args.backup_dir)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
