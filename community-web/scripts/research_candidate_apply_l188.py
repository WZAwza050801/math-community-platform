"""Apply explicitly selected, source-compared AI drafts as unreviewed revisions."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_rewrite import validate_proposal
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import has_suspicious_control
from site_app.research_backup_l188 import backup

SHA = re.compile(r'[0-9a-f]{64}\Z')
KIND = 'l188_deepseek_source_compared_candidate'


def _prepare(bundle: dict, source: sqlite3.Connection, db: sqlite3.Connection) -> list[dict]:
    if not isinstance(bundle, dict) or bundle.get('format') != 'research-candidate-drafts-l188-v1':
        raise ValueError('Invalid candidate bundle')
    items = bundle.get('items')
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError('Invalid candidate list')
    prepared, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Invalid candidate')
        uid, revision = item.get('uid'), item.get('revision')
        if (not isinstance(uid, str) or not uid or len(uid) > 128 or uid in seen
                or not isinstance(revision, int) or isinstance(revision, bool) or revision < 0
                or any(not isinstance(item.get(k), str) or not SHA.fullmatch(item[k]) for k in ('source_hash', 'draft_sha256', 'candidate_sha256'))
                or item.get('model') != 'deepseek-flash'
                or item.get('source_check') != 'source_summary_compared_not_expert_review'
                or not isinstance(item.get('manual_changes'), list) or len(item['manual_changes']) > 20
                or any(not isinstance(value, str) or len(value) > 200 for value in item['manual_changes'])
                or any(not isinstance(item.get(k), dict) or len(json.dumps(item[k])) > 10000 for k in ('generation_usage', 'review_usage'))):
            raise ValueError('Invalid candidate fields')
        seen.add(uid)
        original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        if not original or digest(original[0] or '') != item['source_hash']:
            raise ValueError('Source changed: ' + uid)
        proposal = {'title': item.get('title'), 'markdown': item.get('markdown')}
        validate_proposal(original[0], proposal)
        if (has_suspicious_control(proposal['title']) or has_suspicious_control(proposal['markdown'])
                or digest(proposal['markdown']) != item['candidate_sha256'] or item['candidate_sha256'] == item['draft_sha256']):
            raise ValueError('Candidate changed or contains control characters: ' + uid)
        old = db.execute('SELECT markdown,source_hash,title,provenance FROM editorial_history WHERE uid=? AND revision=?', (uid, revision)).fetchone()
        current = db.execute('''SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance
                                FROM editorial WHERE uid=?''', (uid,)).fetchone()
        if not old or digest(old[0] or '') != item['draft_sha256'] or old[1] != item['source_hash']:
            raise ValueError('Draft history changed: ' + uid)
        if not current or current[1] != item['source_hash'] or current[2] != item['source_hash'] or not current[6]:
            raise ValueError('Current source changed: ' + uid)
        already = False
        if (current[0] == revision and current[5] == 'pending_review' and current[3] == old[2] and current[7] == old[3]
                and digest(current[4] or '') == item['draft_sha256']):
            pass
        elif (current[0] == revision + 1 and current[5] == 'pending_review' and current[3] == proposal['title']
              and digest(current[4] or '') == item['candidate_sha256']):
            try:
                provenance = json.loads(current[7])
            except (ValueError, TypeError) as exc:
                raise ValueError('Candidate provenance changed: ' + uid) from exc
            if not isinstance(provenance, dict) or provenance.get('kind') != KIND or provenance.get('previous_revision') != revision:
                raise ValueError('Candidate provenance changed: ' + uid)
            already = True
        else:
            raise ValueError('Current draft changed: ' + uid)
        prepared.append({'item': item, 'already': already})
    audits = render_many([(p['item']['uid'], p['item']['revision'] + 1, p['item']['markdown']) for p in prepared]) if prepared else {}
    for p in prepared:
        audit = audits[p['item']['uid']]
        if audit['fallbacks'] or audit['warning']:
            raise ValueError('Candidate formula requires review: ' + p['item']['uid'])
        p['audit'] = audit
    return prepared


def preview(bundle: dict, site: Path, editorial: Path) -> dict:
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db:
        source.execute('BEGIN')
        db.execute('BEGIN')
        rows = _prepare(bundle, source, db)
    return {'ready': sum(not p['already'] for p in rows), 'already_applied': sum(p['already'] for p in rows)}


def apply(bundle: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    preview(bundle, site, editorial)
    backup(site, editorial, metadata, reviews, backup_dir)
    if site.is_symlink() or editorial.is_symlink() or site.resolve(strict=True) == editorial.resolve(strict=True):
        raise ValueError('Invalid inputs')
    lock = site.resolve().with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True))) as db:
            source.execute('BEGIN')
            db.execute('BEGIN IMMEDIATE')
            rows = _prepare(bundle, source, db)
            for row in rows:
                if row['already']:
                    continue
                item, audit = row['item'], row['audit']
                uid, old_revision, revision = item['uid'], item['revision'], item['revision'] + 1
                provenance = json.dumps({'kind': KIND, 'model': item['model'], 'previous_revision': old_revision,
                    'source_check': item['source_check'], 'manual_changes': item['manual_changes'],
                    'generation_usage': item['generation_usage'], 'review_usage': item['review_usage']}, ensure_ascii=True, sort_keys=True)
                db.execute('''UPDATE editorial SET title=?,markdown=?,revision=?,provenance=? WHERE uid=?''',
                           (item['title'], item['markdown'], revision, provenance, uid))
                db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                              VALUES(?,?,?,?,?,'pending_review',?)''', (uid, revision, item['source_hash'], item['title'], item['markdown'], provenance))
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                           (uid, revision, audit['rendered'], audit['fallbacks'], int(audit['warning'])))
                previous = db.execute('''SELECT model,notes,reviewed_at FROM editorial_machine_review
                                         WHERE uid=? AND revision=? AND verdict='needs_revision' ''', (uid, old_revision)).fetchall()
                for model, notes, when in previous:
                    inherited = f'沿用第 {old_revision} 版的机器疑点（{when}）；新稿未重新核对，需继续核查。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                                  VALUES(?,?,?,?,?,?,?)''', (uid, revision, item['source_hash'], 'l188-carried:' + model,
                                  'needs_revision', inherited, json.dumps({'kind': 'carried_forward', 'original_revision': old_revision})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not p['already'] for p in rows), 'already_applied': sum(p['already'] for p in rows)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bundle', 'site', 'editorial'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    for name in ('metadata', 'reviews', 'backup-dir'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    with args.bundle.open(encoding='utf-8') as stream:
        bundle = json.load(stream)
    if args.apply:
        if not (args.metadata and args.reviews and args.backup_dir):
            parser.error('--apply requires --metadata, --reviews and --backup-dir')
        result = apply(bundle, args.site, args.editorial, args.metadata, args.reviews, args.backup_dir)
    else:
        result = preview(bundle, args.site, args.editorial)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
