"""Separate verified upstream titles from source-bound, unreviewed card text."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

DATASET = 'unsolvedmath_hf:cafsdf/UnsolvedMath@2026-06-25'
URL = 'https://huggingface.co/datasets/cafsdf/UnsolvedMath'
KIND = 'l188_external_exact_title_v1'
FORMAT = 'l188_external_title_batch_v1'


def load_upstream(upstream: Path, upstream_sha: str) -> dict:
    raw = Path(upstream).resolve(strict=True).read_bytes()
    if len(raw) > 10_000_000 or hashlib.sha256(raw).hexdigest() != upstream_sha:
        raise ValueError('Upstream file checksum or size does not match')
    source_rows = json.loads(raw.decode('utf-8'))
    if not isinstance(source_rows, list) or len(source_rows) > 10000:
        raise ValueError('Invalid upstream dataset')
    source_by_id = {}
    for item in source_rows:
        if not isinstance(item, dict) or type(item.get('id')) is not int or item['id'] in source_by_id:
            raise ValueError('Invalid or duplicate upstream identity')
        source_by_id[item['id']] = item
    return source_by_id


def plan(site: Path, editorial: Path, audit: Path, upstream: Path, upstream_sha: str) -> dict:
    source_by_id = load_upstream(upstream, upstream_sha)
    renderer = renderer_sha256()
    with closing(readonly(audit)) as db:
        if db.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall() != [('research-card-math-scan-l188-v1', renderer)]:
            raise ValueError('Audit renderer or format does not match')
        audit_rows = {r[0]: r[1:] for r in db.execute('SELECT card_id,source_hash,rendered,fallbacks,warning FROM card_math_scan')}
    skipped, provisional = Counter(), []
    with closing(readonly(site)) as source, closing(readonly(editorial)) as drafts:
        source.execute('BEGIN'); drafts.execute('BEGIN')
        rows = source.execute('''SELECT id,statement,source_url,source_id,label,paper_status
            FROM research_cards WHERE canonical_uid IS NULL AND source_dataset=? ORDER BY id''', (DATASET,)).fetchall()
        for uid, text, url, source_id, label, status in rows:
            if not isinstance(text, str) or not isinstance(source_id, str) or not re.fullmatch(r'UM-[1-9][0-9]*', source_id):
                skipped['invalid_source'] += 1; continue
            if url != URL or label != 'open_problem' or status != 'external_open':
                skipped['source_metadata_mismatch'] += 1; continue
            check = audit_rows.get(uid)
            if not check or check[0] != digest(text):
                skipped['source_mismatch'] += 1; continue
            # The current renderer can silently miss dollar math starting with whitespace.
            if re.search(r'(?<!\\)(?<!\$)\$(?!\$)[ \t]+\\[A-Za-z]', text):
                skipped['spaced_math_candidate'] += 1; continue
            record = source_by_id.get(int(source_id[3:]))
            if not record or not isinstance(record.get('title'), str) or not isinstance(record.get('statement'), str):
                skipped['upstream_missing'] += 1; continue
            title, upstream_body = record['title'], record['statement']
            if not title.strip() or len(title) > 180 or '\n' in title or '\r' in title or not text.startswith(title + '. '):
                skipped['upstream_title_mismatch'] += 1; continue
            body = text[len(title) + 2:]
            if not body or re.search(r'(?m)^#{2,3} ', body) or re.search(r'[\x00-\x09\x0b-\x1f\x7f]', text):
                skipped['unsafe_structure'] += 1; continue
            if body == upstream_body:
                match = 'exact'
            elif body == upstream_body.rstrip('.'):
                match = 'trailing_periods_removed'
            elif body.strip() == upstream_body.strip():
                match = 'edge_whitespace'
            else:
                skipped['upstream_body_mismatch'] += 1; continue
            if check[2] or check[3]:
                skipped['formula_warning'] += 1; continue
            markdown = MARKER + '\n## ' + title + '\n\n' + body + '\n'
            provenance = json.dumps({'kind': KIND, 'dataset': DATASET, 'source_id': source_id,
                'upstream_sha256': upstream_sha, 'upstream_body_match': match}, sort_keys=True)
            previous = drafts.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance
                FROM card_editorial_history WHERE card_id=? ORDER BY revision DESC LIMIT 1''', (uid,)).fetchone()
            already = bool(previous and previous == (1, digest(text), text, title, markdown, 'machine', provenance))
            if previous and not already:
                skipped['existing_draft'] += 1; continue
            provisional.append({'card_id': uid, 'source': text, 'source_hash': digest(text), 'title': title,
                                'body': body, 'markdown': markdown, 'draft_sha256': digest(markdown),
                                'provenance': provenance, 'already': already, 'audit_rendered': check[1]})
    candidates = []
    for start in range(0, len(provisional), 200):
        batch = provisional[start:start + 200]
        before = render_many([(x['card_id'], 0, x['source']) for x in batch])
        after = render_many([(x['card_id'], 0, x['markdown']) for x in batch])
        for item in batch:
            a, b = before[item['card_id']], after[item['card_id']]
            if (a['rendered'] != item['audit_rendered'] or a['fallbacks'] or a['warning']
                    or b['fallbacks'] or b['warning'] or a['rendered'] != b['rendered']
                    or a['observed_formulas'] != b['observed_formulas']):
                skipped['render_changed'] += 1; continue
            candidates.append(item)
    if renderer != renderer_sha256():
        raise ValueError('Renderer changed during planning')
    return {'format': FORMAT, 'renderer_sha256': renderer, 'upstream_sha256': upstream_sha,
            'examined': len(rows), 'skipped': dict(skipped), 'candidates': candidates}


def report_for(result: dict) -> dict:
    return {'format': result['format'], 'renderer_sha256': result['renderer_sha256'],
            'upstream_sha256': result['upstream_sha256'], 'examined': result['examined'],
            'skipped': result['skipped'], 'candidates': [
                {key: item[key] for key in ('card_id', 'source_hash', 'draft_sha256')} for item in result['candidates']]}


def _assert_report(report: dict, result: dict) -> None:
    actual = report_for(result)
    if any(report.get(key) != actual[key] for key in ('format', 'renderer_sha256', 'upstream_sha256', 'examined', 'candidates')):
        raise ValueError('Batch no longer matches its reviewed report')


def apply(report: dict, site: Path, editorial: Path, audit: Path, upstream: Path,
          metadata: Path, reviews: Path, backup_dir: Path, *, planner=plan) -> dict:
    sha = report.get('upstream_sha256', '')
    _assert_report(report, planner(site, editorial, audit, upstream, sha))
    backup(site, editorial, metadata, reviews, backup_dir)
    site = Path(site).resolve(strict=True); editorial = Path(editorial).resolve(strict=True)
    lock = site.with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri() + '?mode=rw', uri=True)) as db:
            db.execute('BEGIN IMMEDIATE')
            result = planner(site, editorial, audit, upstream, sha)
            _assert_report(report, result)
            inserted = 0
            for item in result['candidates']:
                if item['already']:
                    continue
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,1,?,?,?,?, 'machine',?)''', (item['card_id'], item['source_hash'], item['source'],
                                                          item['title'], item['markdown'], item['provenance']))
                inserted += 1
            db.commit()
        return {'inserted': inserted, 'already_applied': len(result['candidates']) - inserted,
                'backup_dir': str(backup_dir)}
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'audit', 'upstream', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--upstream-sha256', required=True)
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.action == 'preview':
        result = plan(args.site, args.editorial, args.audit, args.upstream, args.upstream_sha256)
        report = report_for(result)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        print(json.dumps({'examined': result['examined'], 'skipped': result['skipped'],
                          'ready': sum(not item['already'] for item in result['candidates']),
                          'already_applied': sum(item['already'] for item in result['candidates'])}))
    else:
        if not all((args.metadata, args.reviews, args.backup_dir)):
            parser.error('apply requires metadata, reviews and backup-dir')
        report = json.loads(args.report.read_text(encoding='utf-8'))
        if report.get('upstream_sha256') != args.upstream_sha256:
            raise ValueError('Upstream checksum differs from report')
        print(json.dumps(apply(report, args.site, args.editorial, args.audit, args.upstream,
                               args.metadata, args.reviews, args.backup_dir)))


if __name__ == '__main__':
    main()
