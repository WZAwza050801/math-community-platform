"""Repair explicitly source-verified symbols in private machine drafts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

KIND = 'l188_paper_symbol_repair_v1'
FORMAT = 'research-source-pictograph-repair-l188-v1'
PAPER_EVIDENCE = {
    '1403.7247': r'\varphi_{\theta,\delta}=2\delta\log(|z_{1}\cos\theta+z_{2}\sin\theta|)' + '\n' + r'\theta(t):=(\frac{1}{(t-1)(2t-1)})^{\frac{1}{t}}',
    '1608.08301': r'\newcommand{\T}[0]{\mathbb{T}}',
    '1504.05258': r'\mathrm{vol}(P \varphi(B),\omega_0^k|_V) \geq \pi^k',
}
CASES = {
    'op-2026-008093': ('1403.7247', {'🔍varphi': 'φ', '🌀': 'θ'}),
    'op-2026-009581': ('1403.7247', {'🔍varphi': 'φ', '🌌': 'θ'}),
    'op-2026-010788': ('1608.08301', {'🕃': '𝕋'}),
    'op-2026-011099': ('1403.7247', {'🔍varphi': 'φ', '🌀': 'θ'}),
    'op-2026-000381': ('1504.05258', {r'P^*\phi(B)': r'P \phi(B)'}),
    'op-2026-003919': ('1504.05258', {r'P^*\phi(B)': r'P \phi(B)'}),
}
SOURCE_ANCHORS = {'op-2026-000381': 'vol(P*phi(B), omega_0',
                  'op-2026-003919': 'vol(P*phi(B), omega_0'}
MACHINE_KINDS = {'machine_rewrite', 'l188_source_exact_partial_math_v1', 'l188_source_exact_partial_paragraphs_v1'}


def replace_verified(uid: str, value: str) -> str:
    for old, new in CASES[uid][1].items():
        value = value.replace(old, new)
    return value


def _evidence(papers: dict[str, Path]) -> dict[str, str]:
    hashes = {}
    for arxiv, path in sorted(papers.items()):
        raw = path.resolve(strict=True).read_bytes()
        text = raw.decode('utf-8')
        if arxiv not in PAPER_EVIDENCE or any(part not in text for part in PAPER_EVIDENCE[arxiv].splitlines()):
            raise ValueError('Paper evidence does not match ' + arxiv)
        hashes[arxiv] = hashlib.sha256(raw).hexdigest()
    return hashes


def _attach(db: sqlite3.Connection, site: Path, reviews: Path) -> None:
    db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri() + '?mode=ro',))
    db.execute('ATTACH DATABASE ? AS reviews', (reviews.resolve(strict=True).as_uri() + '?mode=ro',))


def _plan(db: sqlite3.Connection, papers: dict[str, Path], revisions: dict[str, int] | None = None) -> dict:
    hashes = _evidence(papers)
    items = []
    for uid, (arxiv, substitutions) in CASES.items():
        if arxiv not in hashes or (revisions is not None and uid not in revisions):
            continue
        current = db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?', (uid,)).fetchone()
        source = db.execute('SELECT statement FROM source.problems WHERE problem_uid=?', (uid,)).fetchone()
        if not current or not source or not isinstance(source[0], str):
            continue
        revision = revisions[uid] if revisions is not None else current[0]
        old = db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?', (uid, revision)).fetchone()
        history = db.execute('SELECT status,provenance FROM editorial_history WHERE uid=? AND revision<=?', (uid, revision)).fetchall()
        try:
            safe_history = all(status == 'pending_review' and json.loads(provenance).get('kind') in MACHINE_KINDS for status, provenance in history)
        except (ValueError, AttributeError, TypeError):
            safe_history = False
        if (not old or not safe_history or not history or old[3] != 'pending_review'
                or digest(source[0]) != old[0] or current[1] != old[0] or current[2] != old[0]
                or not current[6] or current[5] != 'pending_review'
                or db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1', (uid,)).fetchone()
                or not db.execute('SELECT 1 FROM source.sources WHERE problem_uid=? AND href=?', (uid, 'https://arxiv.org/abs/' + arxiv)).fetchone()
                or not old[2].startswith(MARKER + '\n## ' + old[1] + '\n\n')):
            continue
        if uid in SOURCE_ANCHORS:
            if source[0].count(SOURCE_ANCHORS[uid]) != 1 or any(old[2].count(symbol) != 1 for symbol in substitutions):
                continue
        elif any(old[2].count(symbol) == 0 or source[0].count(symbol) != old[2].count(symbol) for symbol in substitutions):
            continue
        updated = replace_verified(uid, old[2])
        if any(0x1F000 <= ord(char) <= 0x1FAFF for char in updated):
            continue
        already = current[0] == revision + 1 and current[3] == old[1] and current[4] == updated
        if already:
            try:
                p = json.loads(current[7])
                already = p.get('kind') == KIND and p.get('previous_revision') == revision and p.get('paper_sha256') == hashes[arxiv]
            except (TypeError, ValueError, AttributeError):
                already = False
        if not already and current != (revision, old[0], old[0], old[1], old[2], old[3], 1, old[4]):
            continue
        results = render_many([(uid, revision, old[2]), (uid + ':new', revision + 1, updated)])
        a, b = results[uid], results[uid + ':new']
        if b['rendered'] != a['rendered'] or b['fallbacks'] > a['fallbacks'] or (b['warning'] and not a['warning']):
            continue
        items.append({'uid': uid, 'revision': revision, 'source_hash': old[0], 'title': old[1],
                      'old': old[2], 'old_provenance': old[4], 'new': updated, 'arxiv': arxiv,
                      'paper_sha256': hashes[arxiv], 'already': already, 'audit': b})
    return {'format': FORMAT, 'renderer_sha256': renderer_sha256(), 'items': items}


def _report(plan: dict) -> dict:
    return {'format': FORMAT, 'renderer_sha256': plan['renderer_sha256'], 'items': [
        {'uid': x['uid'], 'revision': x['revision'], 'source_hash': x['source_hash'], 'old_hash': digest(x['old']),
         'old_provenance_hash': digest(x['old_provenance']), 'title_hash': digest(x['title']), 'new_hash': digest(x['new']),
         'arxiv': x['arxiv'], 'paper_sha256': x['paper_sha256']} for x in plan['items']]}


def _read(site: Path, editorial: Path, reviews: Path, papers: dict[str, Path], revisions=None) -> dict:
    with closing(readonly(editorial)) as db:
        _attach(db, site, reviews)
        db.execute('BEGIN')
        return _plan(db, papers, revisions)


def preview(site: Path, editorial: Path, reviews: Path, papers: dict[str, Path]) -> dict:
    return _report(_read(site, editorial, reviews, papers))


def apply(report: dict, site: Path, editorial: Path, metadata: Path, reviews: Path,
          papers: dict[str, Path], backup_dir: Path) -> dict:
    revisions = {x['uid']: x['revision'] for x in report['items']}
    plan = _read(site, editorial, reviews, papers, revisions)
    if not report['items'] or _report(plan) != report:
        raise ValueError('Preview, evidence or inputs changed')
    if all(x['already'] for x in plan['items']):
        return {'applied': 0, 'already_applied': len(plan['items'])}
    backup(site, editorial, metadata, reviews, backup_dir)
    lock = site.resolve(strict=True).with_name('.' + site.name + '.l188-refresh.lock')
    token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.resolve(strict=True).as_uri() + '?mode=rw', uri=True)) as db:
            _attach(db, site, reviews)
            db.execute('BEGIN IMMEDIATE')
            plan = _plan(db, papers, revisions)
            if _report(plan) != report:
                raise ValueError('Inputs changed after backup')
            db.execute('''CREATE TABLE IF NOT EXISTS editorial_source_findings (
                uid TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL, arxiv TEXT NOT NULL,
                paper_sha256 TEXT NOT NULL, location TEXT NOT NULL, summary TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
                PRIMARY KEY(uid,revision,arxiv,paper_sha256))''')
            for x in plan['items']:
                if x['already']:
                    continue
                revision = x['revision'] + 1
                provenance = json.dumps({'kind': KIND, 'previous_revision': x['revision'], 'previous_provenance': json.loads(x['old_provenance']),
                    'paper_sha256': x['paper_sha256'], 'arxiv': x['arxiv']}, ensure_ascii=True, sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?', (x['new'], revision, provenance, x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)", (x['uid'], revision, x['source_hash'], x['title'], x['new'], provenance))
                a = x['audit']
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)', (x['uid'], revision, a['rendered'], a['fallbacks'], int(a['warning'])))
                for model, notes, when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'", (x['uid'], x['revision'])).fetchall():
                    note = f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版仅按论文恢复部分符号，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)", (x['uid'], revision, x['source_hash'], 'l188-carried:' + model, note, json.dumps({'original_revision': x['revision']})))
                if x['arxiv'] == '1504.05258':
                    location = '引言 Middle dimensional non-squeezing，猜想与推论'
                    summary = '旧机器稿将投影复合误写为 P 的上标星号；已参照论文修正，其他内容和数学结论仍需核对。'
                else:
                    location = '§1.2、式 (1.3)' if x['arxiv'] == '1403.7247' else '摘要、引言与记号定义'
                    summary = '原文图形字符已参照论文替换为相应符号；其他内容和数学结论仍需核对。'
                db.execute('INSERT INTO editorial_source_findings(uid,revision,source_hash,arxiv,paper_sha256,location,summary) VALUES(?,?,?,?,?,?,?)', (x['uid'], revision, x['source_hash'], x['arxiv'], x['paper_sha256'], location, summary))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied': sum(not x['already'] for x in plan['items']), 'already_applied': sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'apply'))
    for name in ('site', 'editorial', 'reviews', 'report'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('metadata', 'backup-dir', 'paper-1403', 'paper-1608', 'paper-1504'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    papers = {key: path for key, path in [('1403.7247', args.paper_1403), ('1608.08301', args.paper_1608),
                                          ('1504.05258', args.paper_1504)] if path}
    if not papers:
        parser.error('At least one paper is required')
    if args.action == 'preview':
        report = preview(args.site, args.editorial, args.reviews, papers)
        fd = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=True, indent=2)
        result = {'ready': len(report['items'])}
    else:
        if not args.metadata or not args.backup_dir:
            parser.error('apply requires metadata and backup directory')
        result = apply(json.loads(args.report.read_text(encoding='utf-8')), args.site, args.editorial, args.metadata, args.reviews, papers, args.backup_dir)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
