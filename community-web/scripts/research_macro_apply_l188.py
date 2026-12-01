"""Validate and transactionally apply a private source-macro assessment batch."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_l187 import expand_recorded_macros
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_backup_l188 import backup
from site_app.research_source_macro_l188 import extract_definitions
from site_app.research_aux_math_l188 import has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline
from scripts.research_macro_scan_l188 import ARXIV_URL, failed_definitions
from scripts.research_arxiv_source_recovery_l188 import cached_evidence

KIND = 'source_macro_exact_l188_batch_v1'
MACHINE_KINDS = {'machine_rewrite', 'machine_draft', 'source_macro_l186', 'source_macro_exact_l187', KIND,
                 'json_escape_recovery', 'inline_double_escape_l187', 'l188_machine_text_escape_repair',
                 'l188_machine_control_escape_repair', 'l188_machine_arrow_escape_repair', 'l188_machine_newline_escape_repair', 'latex_repair',
                 'l188_canonical_ascii_math_v1', 'l188_machine_paragraph_boundaries_v1'}
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
MACRO = re.compile(r'\\[A-Za-z]+\Z')


def _prepare(report: dict, source: sqlite3.Connection, db: sqlite3.Connection, cache: Path) -> list[dict]:
    if not isinstance(report, dict) or report.get('format') != 'research-macro-scan-l188-v1':
        raise ValueError('Invalid scan report')
    records = report.get('candidates')
    if not isinstance(records, list) or len(records) > 1000:
        raise ValueError('Invalid candidate list')
    prepared, seen = [], set()
    for item in records:
        if not isinstance(item, dict):
            raise ValueError('Invalid candidate')
        uid, revision, arxiv = item.get('uid'), item.get('revision'), item.get('arxiv')
        hashes = [item.get(key) for key in ('source_hash', 'draft_sha256', 'candidate_sha256', 'paper_sha256')]
        definitions = item.get('definitions')
        if (not isinstance(uid, str) or not uid or len(uid) > 128 or uid in seen
                or not isinstance(revision, int) or revision < 0 or not isinstance(arxiv, str)
                or not ARXIV_URL.fullmatch('https://arxiv.org/abs/' + arxiv)
                or re.search(r'v\d+$', arxiv, flags=re.I)
                or any(not isinstance(value, str) or not SHA256.fullmatch(value) for value in hashes)
                or not isinstance(definitions, dict) or not definitions or len(definitions) > 100
                or any(not isinstance(key, str) or not MACRO.fullmatch(key) or not isinstance(value, str)
                       for key, value in definitions.items())):
            raise ValueError('Invalid candidate fields')
        seen.add(uid)
        original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        if not original or digest(original[0] or '') != item['source_hash']:
            raise ValueError('Source statement changed: ' + uid)
        arxivs = {match.group(1) for (href,) in source.execute('SELECT href FROM sources WHERE problem_uid=?', (uid,))
                  if isinstance(href, str) and (match := ARXIV_URL.fullmatch(href))}
        if arxivs != {arxiv}:
            raise ValueError('Source paper link changed: ' + uid)
        filename = re.sub(r'v\d+$', '', arxiv, flags=re.I).replace('/', '_') + '.tex'
        paper = cache / filename
        if paper.is_symlink() or not paper.is_file() or paper.stat().st_size > 20_000_000:
            raise ValueError('Source paper unavailable: ' + uid)
        raw = paper.read_bytes()
        if hashlib.sha256(raw).hexdigest() != item['paper_sha256']:
            raise ValueError('Source paper changed: ' + uid)
        evidence = cached_evidence(paper, arxiv)
        if item.get('paper_evidence') != evidence:
            raise ValueError('Source paper evidence changed: ' + uid)
        try:
            extracted = extract_definitions(raw.decode('utf-8', errors='strict'))
        except UnicodeError as exc:
            raise ValueError('Source paper unreadable: ' + uid) from exc
        names = set(re.findall(r'\\[A-Za-z]+', original[0] or ''))
        if any(name not in names or extracted.get(name) != definition for name, definition in definitions.items()):
            raise ValueError('Unverified source macro: ' + uid)
        old = db.execute('SELECT markdown,title,source_hash,status,provenance FROM editorial_history WHERE uid=? AND revision=?',
                         (uid, revision)).fetchone()
        if old and any(check(value) for check in (has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline)
                       for value in old[:2]):
            raise ValueError('Damaged draft requires separate repair: ' + uid)
        current = db.execute('''SELECT revision,status,markdown,source_hash,draft_source_hash,in_source,provenance,title
                                FROM editorial WHERE uid=?''', (uid,)).fetchone()
        histories = db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?', (uid,)).fetchall()
        try:
            all_machine = all(status == 'pending_review' and isinstance(json.loads(provenance), dict)
                              and json.loads(provenance).get('kind') in MACHINE_KINDS for status, provenance in histories)
        except (TypeError, ValueError, AttributeError):
            all_machine = False
        if not old or not histories or not all_machine or digest(old[0]) != item['draft_sha256'] or old[2] != item['source_hash']:
            raise ValueError('Original draft history changed: ' + uid)
        if not current or current[3] != item['source_hash'] or current[4] != item['source_hash'] or not current[5] or current[7] != old[1]:
            raise ValueError('Current draft or source changed: ' + uid)
        already = False
        if current[0] == revision and current[1] == 'pending_review' and current[2] == old[0] and current[6] == old[4]:
            pass
        elif current[0] == revision + 1 and current[1] == 'pending_review' and digest(current[2]) == item['candidate_sha256']:
            try:
                provenance = json.loads(current[6])
            except (TypeError, ValueError) as exc:
                raise ValueError('Candidate provenance changed: ' + uid) from exc
            if (not isinstance(provenance, dict) or provenance.get('kind') != KIND or provenance.get('previous_revision') != revision
                    or provenance.get('paper_sha256') != item['paper_sha256']
                    or provenance.get('paper_evidence') != evidence):
                raise ValueError('Candidate provenance changed: ' + uid)
            already = True
        else:
            raise ValueError('Current draft revision changed: ' + uid)
        if evidence is None and not already:
            raise ValueError('Verified fixed-version source archive required: ' + uid)
        prepared.append({'item': item, 'old': old[0], 'title': old[1], 'already': already, 'paper_evidence': evidence})
    if not prepared:
        return prepared
    initial = render_many([(p['item']['uid'], p['item']['revision'], p['old']) for p in prepared])
    current = {p['item']['uid']: p['old'] for p in prepared}
    audits = initial
    for _ in range(20):
        changed = False
        for p in prepared:
            item, uid = p['item'], p['item']['uid']
            definitions = failed_definitions(audits[uid], item['definitions'])
            revised = expand_recorded_macros(current[uid], audits[uid]['errors'], definitions)
            if revised != current[uid]:
                current[uid] = revised
                changed = True
        if not changed:
            break
        audits = render_many([(p['item']['uid'], p['item']['revision'], current[p['item']['uid']]) for p in prepared])
    for p in prepared:
        item, uid = p['item'], p['item']['uid']
        before, after = initial[uid], audits[uid]
        if (digest(current[uid]) != item['candidate_sha256'] or after['fallbacks'] >= before['fallbacks']
                or after['rendered'] < before['rendered'] or (after['warning'] and not before['warning'])
                or before['fallbacks'] != item.get('before_fallbacks') or after['fallbacks'] != item.get('after_fallbacks')
                or before['rendered'] != item.get('before_rendered') or after['rendered'] != item.get('after_rendered')
                or bool(after['warning']) != item.get('warning_after')):
            raise ValueError('Candidate rendering or checksum changed: ' + uid)
        p['new'], p['audit'] = current[uid], after
    return prepared


def _reject_human_reviews(db: sqlite3.Connection, prepared: list[dict], schema: str = 'main') -> None:
    for item in prepared:
        if not item['already'] and db.execute(
                f'SELECT 1 FROM {schema}.research_reviews WHERE uid=? LIMIT 1',
                (item['item']['uid'],)).fetchone():
            raise ValueError('Human review exists: ' + item['item']['uid'])


def preview(report: dict, site: Path, editorial: Path, cache: Path, reviews: Path | None = None) -> dict:
    cache = cache.resolve(strict=True)
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db:
        source.execute('BEGIN')
        db.execute('BEGIN')
        prepared = _prepare(report, source, db, cache)
    if reviews is not None:
        with closing(readonly(reviews)) as review_db:
            _reject_human_reviews(review_db, prepared)
    return {'ready': sum(not p['already'] for p in prepared), 'already_applied': sum(p['already'] for p in prepared)}


def apply(report: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, cache: Path, backup_dir: Path) -> dict:
    preview(report, site, editorial, cache, reviews)
    backup(site, editorial, metadata, reviews, backup_dir)
    if site.is_symlink() or editorial.is_symlink():
        raise ValueError('Inputs must not be symlinks')
    target, cache = site.resolve(strict=True), cache.resolve(strict=True)
    lock = target.with_name('.' + target.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS reviews', (reviews.resolve(strict=True).as_uri() + '?mode=ro',))
            source.execute('BEGIN')
            db.execute('BEGIN IMMEDIATE')
            prepared = _prepare(report, source, db, cache)
            _reject_human_reviews(db, prepared, 'reviews')
            applied = 0
            for p in prepared:
                if p['already']:
                    continue
                item, audit = p['item'], p['audit']
                uid, old_revision, revision = item['uid'], item['revision'], item['revision'] + 1
                provenance_data = {'kind': KIND, 'previous_revision': old_revision, 'arxiv': item['arxiv'],
                                   'paper_sha256': item['paper_sha256'], 'definitions': item['definitions']}
                if p['paper_evidence'] is not None:
                    provenance_data['paper_evidence'] = p['paper_evidence']
                provenance = json.dumps(provenance_data, ensure_ascii=True, sort_keys=True)
                db.execute('''UPDATE editorial SET markdown=?,draft_source_hash=?,status='pending_review',provenance=?,revision=?
                              WHERE uid=?''', (p['new'], item['source_hash'], provenance, revision, uid))
                db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                              VALUES (?,?,?,?,?,'pending_review',?)''', (uid, revision, item['source_hash'], p['title'], p['new'], provenance))
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES (?,?,?,?,?)',
                           (uid, revision, audit['rendered'], audit['fallbacks'], int(audit['warning'])))
                previous = db.execute('''SELECT model,notes,reviewed_at FROM editorial_machine_review
                                         WHERE uid=? AND revision=? AND verdict='needs_revision' ''', (uid, old_revision)).fetchall()
                for model, notes, reviewed_at in previous:
                    inherited = f'沿用第 {old_revision} 版的机器疑点（{reviewed_at}）；宏展开后未重新调用模型，需继续核对。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                                  VALUES (?,?,?,?,?,?,?)''', (uid, revision, item['source_hash'], 'l188-carried:' + model,
                                                              'needs_revision', inherited,
                                                              json.dumps({'kind': 'carried_forward', 'original_revision': old_revision})))
                applied += 1
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': applied, 'already_applied': sum(p['already'] for p in prepared), 'backup_dir': str(backup_dir)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('report', 'site', 'editorial', 'cache'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--metadata', type=Path)
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--backup-dir', type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding='utf-8'))
    if args.apply:
        if not (args.metadata and args.reviews and args.backup_dir):
            parser.error('--apply requires --metadata, --reviews and a new --backup-dir')
        result = apply(report, args.site, args.editorial, args.metadata, args.reviews, args.cache, args.backup_dir)
    else:
        result = preview(report, args.site, args.editorial, args.cache, args.reviews)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
