"""Import reviewed machine topic labels while preserving unlinked-card source text."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_card_topic_pilot_l188 import PROMPT, candidate
from scripts.research_card_topic_review_l188 import REVIEW_PROMPT
from scripts.research_format_pilot_l188 import MODEL
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT = 'research-card-topic-import-l188-v1'
KIND = 'l188_machine_topic_label_v1'


def _prepare(db: sqlite3.Connection, jobs: list[Path]) -> dict:
    identity = renderer_sha256()
    prepared, seen, skipped = [], set(), 0
    if not jobs or len(jobs) > 20:
        raise ValueError('Invalid job count')
    for job in jobs:
        with closing(readonly(job)) as receipts:
            if receipts.execute('SELECT model,prompt,renderer_sha256 FROM manifest').fetchall() != [(MODEL, PROMPT, identity)]:
                raise ValueError('Job or renderer changed')
            rows = receipts.execute('''SELECT t.uid,t.source_hash,t.title,t.candidate_hash,t.input_tokens,t.output_tokens,
                r.source_hash,r.title,r.candidate_hash,r.model,r.prompt,r.reason,r.input_tokens,r.output_tokens,r.finished_at
                FROM tasks t JOIN topic_review r ON r.uid=t.uid WHERE t.state='ready' AND r.state='accept' ORDER BY t.uid''').fetchall()
        for uid, sha, title, draft_hash, tokens_in, tokens_out, rsha, rtitle, rhash, model, prompt, reason, rin, rout, finished in rows:
            if (not isinstance(uid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', uid) or uid in seen
                    or (rsha, rtitle, rhash, model, prompt) != (sha, title, draft_hash, MODEL, REVIEW_PROMPT)
                    or not isinstance(reason, str) or len(reason) > 500 or not isinstance(finished, str) or not finished):
                raise ValueError('Duplicate or inconsistent review receipt')
            seen.add(uid)
            source = db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?', (uid,)).fetchone()
            old = db.execute('SELECT 1 FROM card_editorial_history WHERE card_id=? LIMIT 1', (uid,)).fetchone()
            if not source or source[1] is not None or old or digest(source[0] or '') != sha:
                skipped += 1
                continue
            text = source[0] or ''
            checked_title, markdown = candidate(text, {'title': title})
            if not checked_title or digest(markdown) != draft_hash:
                raise ValueError('Candidate changed: ' + uid)
            prepared.append({'uid': uid, 'source': text, 'source_hash': sha, 'title': title, 'markdown': markdown,
                'review_reason': reason, 'reviewed_at': finished, 'input_tokens': tokens_in, 'output_tokens': tokens_out,
                'review_input_tokens': rin, 'review_output_tokens': rout})
    if prepared:
        before = render_many([(x['uid'], 0, x['source']) for x in prepared])
        after = render_many([(x['uid'], 1, x['markdown']) for x in prepared])
        for item in prepared:
            old, new = before[item['uid']], after[item['uid']]
            if (old['fallbacks'] or old['warning'] or new['fallbacks'] or new['warning']
                    or old['rendered'] != new['rendered'] or old['observed_formulas'] != new['observed_formulas']):
                raise ValueError('Render check failed: ' + item['uid'])
    if identity != renderer_sha256():
        raise ValueError('Renderer changed')
    return {'format': FORMAT, 'renderer_sha256': identity, 'items': prepared, 'skipped': skipped}


def report_for(plan: dict) -> dict:
    return {'format': FORMAT, 'renderer_sha256': plan['renderer_sha256'], 'skipped': plan['skipped'],
            'items': [{'uid': x['uid'], 'source_hash': x['source_hash'], 'title_hash': digest(x['title']),
                'draft_hash': digest(x['markdown']), 'review_reason_hash': digest(x['review_reason']),
                'reviewed_at': x['reviewed_at'], 'input_tokens': x['input_tokens'], 'output_tokens': x['output_tokens'],
                'review_input_tokens': x['review_input_tokens'], 'review_output_tokens': x['review_output_tokens']}
                for x in plan['items']]}


def preview(site: Path, editorial: Path, jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return report_for(_prepare(db, jobs))


def _already(report: dict, site: Path, editorial: Path) -> bool:
    if report.get('format') != FORMAT or report.get('renderer_sha256') != renderer_sha256() or not report.get('items'):
        return False
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri()+'?mode=ro',))
        for item in report['items']:
            row = db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.title,h.markdown,h.origin,h.provenance
                FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id) WHERE c.id=?''', (item['uid'],)).fetchone()
            if not row:
                return False
            try:
                provenance = json.loads(row[7])
            except (TypeError, ValueError):
                return False
            if (row[1] is not None or digest(row[0] or '') != item['source_hash'] or row[2] != 1 or row[3] != item['source_hash']
                    or digest(row[4]) != item['title_hash'] or digest(row[5]) != item['draft_hash'] or row[6] != 'machine'
                    or provenance.get('kind') != KIND or provenance.get('reviewed_at') != item['reviewed_at']):
                return False
    return True


def apply(report: dict, site: Path, editorial: Path, jobs: list[Path], metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    if _already(report, site, editorial):
        return {'applied': 0, 'already_applied': len(report['items'])}
    if preview(site, editorial, jobs) != report or not report['items']:
        raise ValueError('Inputs changed since preview or no candidates')
    backup(site, editorial, metadata, reviews, backup_dir)
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    lock = site.with_name('.'+site.name+'.l188-refresh.lock'); token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw', uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source', (site.as_uri()+'?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            plan = _prepare(db, jobs)
            if report_for(plan) != report:
                raise ValueError('Inputs changed after backup')
            for item in plan['items']:
                provenance = json.dumps({'kind': KIND, 'model': MODEL, 'generation_prompt': PROMPT,
                    'review_prompt': REVIEW_PROMPT, 'reviewed_at': item['reviewed_at'], 'review_reason': item['review_reason'],
                    'input_tokens': item['input_tokens'], 'output_tokens': item['output_tokens'],
                    'review_input_tokens': item['review_input_tokens'], 'review_output_tokens': item['review_output_tokens'],
                    'renderer_sha256': plan['renderer_sha256'], 'math_review': 'pending'}, sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,1,?,?,?,?, 'machine',?)''', (item['uid'], item['source_hash'], item['source'], item['title'], item['markdown'], provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': len(report['items']), 'backup_dir': str(backup_dir)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'report'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--job', type=Path, action='append', required=True)
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--'+name, type=Path)
    args = parser.parse_args()
    if args.action == 'preview':
        report = preview(args.site, args.editorial, args.job)
        fd = os.open(args.report, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
        result = {'ready': len(report['items']), 'skipped': report['skipped']}
    else:
        if not all((args.metadata, args.reviews, args.backup_dir)):
            parser.error('apply requires metadata, reviews and backup-dir')
        result = apply(json.loads(args.report.read_text(encoding='utf-8')), args.site, args.editorial, args.job,
                       args.metadata, args.reviews, args.backup_dir)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
