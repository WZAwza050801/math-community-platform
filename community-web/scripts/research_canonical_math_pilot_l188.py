"""Trial source-exact delimiters on existing, version-bound canonical drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from scripts.research_format_pilot_l188 import MODEL, _math_spans, create_job, load_item
from scripts.research_raw_math_pilot_l188 import ASCII_PROMPT_VERSION, _request, add_delimiters, validate_render
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256

VERSION = 'l188-canonical-ascii-math-v1'
OPERATORS = '=<>+*/^_−×÷≤≥∈∉∩∪⊂⊆|↦→←-'


def build_candidate(markdown: str, proposal: dict) -> tuple[str, list[str]]:
    if not markdown.startswith(MARKER + '\n## ') or '\n\n' not in markdown:
        raise ValueError('unsupported_draft')
    body_start = markdown.index('\n\n') + 2
    candidate, expressions = add_delimiters(markdown, proposal, allow_ascii=True)
    for selection in proposal['math']:
        if not isinstance(selection, dict):
            raise ValueError('context_required')
        context, expression = selection['context'], selection['text']
        start = markdown.index(context) + context.index(expression)
        end = start + len(expression)
        line = markdown[markdown.rfind('\n', 0, start) + 1:start]
        left = markdown[body_start:start].rstrip()[-1:]
        right = markdown[end:].lstrip()[:1]
        if start < body_start or line.lstrip().startswith('#') or (left and left in OPERATORS) or (right and right in OPERATORS):
            raise ValueError('partial_expression_or_heading')
    return candidate, expressions


def eligible(site: Path, editorial: Path, uid: str) -> dict:
    item = load_item(site, editorial, 'canonical', uid)
    with closing(readonly(editorial)) as db:
        row = db.execute('SELECT status,provenance,revision FROM editorial WHERE uid=?', (uid,)).fetchone()
        historical_manual = db.execute("SELECT 1 FROM editorial_history WHERE uid=? AND status='draft' LIMIT 1", (uid,)).fetchone()
    try:
        kind = json.loads(row[1]).get('kind')
    except (TypeError, ValueError, AttributeError):
        kind = None
    if row[0] != 'pending_review' or row[2] != 1 or kind not in ('machine_rewrite', 'machine_draft') or historical_manual:
        raise ValueError('not_first_machine_draft')
    _math_spans(item['markdown'])
    return item


def create(site: Path, editorial: Path, sample: Path, job: Path) -> dict:
    selection = json.loads(sample.read_text(encoding='utf-8'))
    for entry in selection:
        if entry.get('kind') != 'canonical':
            raise ValueError('Only canonical drafts are eligible')
        eligible(site, editorial, entry['uid'])
    result = create_job(site, editorial, sample, job)
    with closing(sqlite3.connect(job)) as db, db:
        db.execute('UPDATE manifest SET prompt_version=?', (VERSION,))
        db.execute('CREATE TABLE renderer_manifest(sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO renderer_manifest VALUES(?)', (renderer_sha256(),))
    return result


def request(item: dict, key: str) -> dict:
    result = _request(item['uid'], item['markdown'], key, ASCII_PROMPT_VERSION)
    if result['state'] != 'ready':
        return result
    accepted = []
    try:
        proposal = json.loads(result['proposal'])
        for entry in proposal['math']:
            try:
                build_candidate(item['markdown'], {'math': accepted + [entry]})
            except (ValueError, KeyError, TypeError):
                continue
            accepted.append(entry)
        proposal = {'math': accepted}
        revised, expressions = build_candidate(item['markdown'], proposal)
        validate_render(item['markdown'], revised, expressions)
        result.update(state='ready' if expressions else 'no_change', proposal=json.dumps(proposal, ensure_ascii=False),
                      candidate_hash=digest(revised), error='')
    except (ValueError, KeyError, TypeError):
        result.update(state='invalid', proposal='', candidate_hash='', error='candidate_validation_failed')
    return result


def run(site: Path, editorial: Path, job: Path, workers: int, retry_uncertain: bool = False) -> dict:
    key = os.environ.get('DEEPSEEK_API_KEY', '').strip()
    if not key or not 1 <= workers <= 3:
        raise ValueError('Configured DeepSeek key and 1 to 3 workers required')
    with closing(sqlite3.connect(job.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
        if (db.execute('SELECT model,prompt_version FROM manifest').fetchall() != [(MODEL, VERSION)] or
                db.execute('SELECT sha256 FROM renderer_manifest').fetchall() != [(renderer_sha256(),)]):
            raise ValueError('Job or renderer changed')
        states = ['pending'] + (['uncertain', 'inflight'] if retry_uncertain else [])
        rows = db.execute('SELECT uid,source_hash,revision,draft_sha256,state FROM tasks WHERE state IN (' +
                          ','.join('?' for _ in states) + ') ORDER BY uid', states).fetchall()
        todo = []
        for uid, sha, revision, old_hash, state in rows:
            if state == 'inflight':
                db.execute("UPDATE tasks SET unknown_usage=unknown_usage+1,state='pending' WHERE uid=?", (uid,))
            try:
                item = eligible(site, editorial, uid)
                if (item['source_hash'], item['revision'], item['draft_sha256']) != (sha, revision, old_hash):
                    raise ValueError('input_changed')
                todo.append(item)
            except ValueError:
                db.execute("UPDATE tasks SET state='invalid',error='input_changed' WHERE uid=?", (uid,))
        db.commit()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for i in range(0, len(todo), workers):
                batch = todo[i:i + workers]
                db.executemany("UPDATE tasks SET state='inflight',attempts=attempts+1 WHERE uid=?", [(x['uid'],) for x in batch])
                db.commit()
                futures = {pool.submit(request, x, key): x['uid'] for x in batch}
                for future in as_completed(futures):
                    uid = futures[future]
                    try:
                        result = future.result()
                    except Exception:
                        result = {'state': 'uncertain', 'usage': {}, 'unknown_usage': True, 'elapsed_ms': 0,
                                  'proposal': '', 'candidate_hash': '', 'error': 'worker_failed'}
                    usage = result['usage']
                    db.execute('''UPDATE tasks SET state=?,input_tokens=input_tokens+?,output_tokens=output_tokens+?,
                        unknown_usage=unknown_usage+?,elapsed_ms=elapsed_ms+?,breaks_json=?,candidate_sha256=?,error=?,updated_at=?
                        WHERE uid=?''', (result['state'], int(usage.get('prompt_tokens', 0) or 0),
                        int(usage.get('completion_tokens', 0) or 0), int(result['unknown_usage']), result['elapsed_ms'],
                        result['proposal'], result['candidate_hash'], result['error'], datetime.now(timezone.utc).isoformat(), uid))
                    db.commit()
                if db.execute("SELECT count(*) FROM tasks WHERE state='uncertain'").fetchone()[0] >= 3:
                    break
        return {'states': dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')),
                'usage': db.execute('SELECT sum(attempts),sum(input_tokens),sum(output_tokens),sum(unknown_usage) FROM tasks').fetchone(),
                'inflight_unaccounted': db.execute("SELECT count(*) FROM tasks WHERE state='inflight'").fetchone()[0]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create', 'run'))
    for name in ('site', 'editorial', 'job'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--sample', type=Path)
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--retry-uncertain', action='store_true')
    args = parser.parse_args()
    if args.action == 'create':
        if not args.sample:
            parser.error('create requires --sample')
        result = create(args.site, args.editorial, args.sample, args.job)
    else:
        result = run(args.site, args.editorial, args.job, args.workers, args.retry_uncertain)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
