"""Restore drafts whose source macro evidence lost active paper inputs."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import secrets
import sqlite3
import tarfile
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_l187 import expand_recorded_macros
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup
from site_app.research_source_macro_l188 import _without_comments
from scripts.research_macro_scan_l188 import failed_definitions

KIND = 'l188_incomplete_macro_restore_v1'
MACRO_KIND = 'source_macro_exact_l188_batch_v1'
PROOFS = {
    '0709.0287': {'version': 1, 'member': 'cdi.tex',
        'archive_sha256': '48f0562be091e5ee53280eb128cf3978ee0b7d62c442d2a45d6556b1fa5c1312',
        'main_sha256': '17ece07ba896874c5c80b82ac99e76195b00a691b9630222a69230339bcc1221',
        'cache_sha256': '391a1e3d4c3748c68bbc864fd8f465c998d873da46fa1536742e7f768ab9ffd1',
        'removed': [r'\include{diagram}', r'\input{epsf.sty}']},
    '1710.08929': {'version': 2, 'member': 'meta.tex',
        'archive_sha256': '24f5faa8a365a8abf0acdde23a85337e7dd3572793a4c79feccf5769ec731137',
        'main_sha256': 'fde77708beefa58dda931612859f0dc94240bad6cc42a4c614f7f16ba2ade77b',
        'cache_sha256': '01b28231e94b34edd8e1294d50c454572749ccc754e70e50e82321408e20f1f6',
        'removed': [r'\input{epsf.sty}']},
}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read(path: Path, expected: str, limit: int = 20_000_000) -> bytes:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('Missing or unsafe source evidence')
    raw = path.read_bytes()
    if _sha(raw) != expected:
        raise ValueError('Source evidence changed: ' + str(path))
    return raw


def verify_evidence(cache: Path, evidence: Path) -> None:
    for arxiv, proof in PROOFS.items():
        archive = _read(evidence / (arxiv + 'v' + str(proof['version']) + '.archive'), proof['archive_sha256'])
        cached = _read(cache / (arxiv + '.tex'), proof['cache_sha256'])
        with tarfile.open(fileobj=io.BytesIO(archive), mode='r:*') as tar:
            matches = [m for m in tar.getmembers() if m.name == proof['member'] and m.isfile()]
            if len(matches) != 1 or matches[0].size > 20_000_000:
                raise ValueError('Original paper file missing')
            main = tar.extractfile(matches[0]).read()
        if _sha(main) != proof['main_sha256']:
            raise ValueError('Original paper changed')
        original = _without_comments(main.decode('utf-8'))
        for removed in proof['removed']:
            if original.count(removed) != 1:
                raise ValueError('Expected source input missing or ambiguous')
            original = original.replace(removed, '')
        if original.splitlines() != _without_comments(cached.decode('utf-8')).splitlines():
            raise ValueError('Cache differs beyond missing inputs')


def _kind(value: str) -> str | None:
    try:
        x = json.loads(value)
        return x.get('kind') if isinstance(x, dict) else None
    except (TypeError, ValueError):
        return None


def _reproduce(uid: str, old: str, new: str, provenance: dict) -> bool:
    definitions = provenance.get('definitions')
    if not isinstance(definitions, dict) or not definitions:
        return False
    value = old
    for _ in range(20):
        audit = render_many([(uid, 1, value)])[uid]
        changed = expand_recorded_macros(value, audit['errors'], failed_definitions(audit, definitions))
        if changed == value:
            break
        value = changed
    return value == new


def _candidate(source, db, reviews, uid, *, allow_review=False):
    current = db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?', (uid,)).fetchone()
    original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
    if not current or not original or current[1] != digest(original[0] or '') or current[2] != current[1] or current[5:7] != ('pending_review', 1):
        return None
    if not allow_review and reviews.execute('SELECT 1 FROM research_reviews WHERE uid=? LIMIT 1', (uid,)).fetchone():
        return None
    rows = db.execute('SELECT revision,source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision<=? ORDER BY revision', (uid, current[0])).fetchall()
    if len(rows) < 2 or rows[-1] != (current[0],current[1],current[3],current[4],current[5],current[7]):
        return None
    if rows[0][0] != 1 or _kind(rows[0][5]) != 'machine_rewrite' or any(r[0] != i + 1 or r[1] != current[1] or r[2] != current[3] or r[4] != 'pending_review' for i,r in enumerate(rows)):
        return None
    arxiv = None
    for before, after in zip(rows, rows[1:]):
        try:
            p = json.loads(after[5])
        except (TypeError, ValueError):
            return None
        paper = p.get('arxiv') if isinstance(p, dict) else None
        if (paper not in PROOFS or (arxiv and arxiv != paper) or p.get('kind') != MACRO_KIND
                or p.get('paper_sha256') != PROOFS[paper]['cache_sha256'] or p.get('previous_revision') != before[0]
                or not _reproduce(uid, before[3], after[3], p)):
            return None
        arxiv = paper
    hrefs = {x[0] for x in source.execute('SELECT href FROM sources WHERE problem_uid=?', (uid,))}
    if 'https://arxiv.org/abs/' + arxiv not in hrefs:
        return None
    return {'uid': uid, 'revision': current[0], 'source_hash': current[1], 'title_sha256': digest(current[3]),
            'draft_sha256': digest(current[4]), 'base_sha256': digest(rows[0][3]), 'arxiv': arxiv,
            'history_sha256': digest(json.dumps(rows, ensure_ascii=True)), 'base': rows[0][3], 'title': current[3]}


def preview(site: Path, editorial: Path, reviews: Path, cache: Path, evidence: Path) -> dict:
    verify_evidence(cache, evidence)
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db, closing(readonly(reviews)) as review_db:
        for connection in (source, db, review_db): connection.execute('BEGIN')
        ids = [r[0] for r in db.execute("SELECT uid FROM editorial WHERE provenance LIKE '%source_macro_exact_l188_batch_v1%' ORDER BY uid")]
        candidates = [_candidate(source, db, review_db, uid) for uid in ids]
    items = [{k:v for k,v in x.items() if k not in ('base','title')} for x in candidates if x]
    return {'format':'research-incomplete-macro-restore-v1','renderer_sha256':renderer_sha256(),'items':items}


def _prepare(report, source, db, reviews):
    if not isinstance(report,dict) or report.get('format') != 'research-incomplete-macro-restore-v1' or report.get('renderer_sha256') != renderer_sha256() or not isinstance(report.get('items'),list) or len(report['items']) > 100:
        raise ValueError('Invalid or stale report')
    result, seen = [], set()
    for item in report['items']:
        uid = item.get('uid') if isinstance(item,dict) else None
        if not isinstance(uid,str) or uid in seen: raise ValueError('Invalid UID')
        seen.add(uid)
        current = db.execute('SELECT revision,markdown,provenance FROM editorial WHERE uid=?',(uid,)).fetchone()
        try: provenance = json.loads(current[2]) if current else {}
        except (TypeError,ValueError): provenance = {}
        if current and current[0] == item.get('revision',-2)+1 and provenance.get('kind') == KIND and provenance.get('previous_revision') == item.get('revision') and digest(current[1]) == item.get('base_sha256'):
            result.append({'already':True,'uid':uid}); continue
        x = _candidate(source,db,reviews,uid)
        if not x or {k:v for k,v in x.items() if k not in ('base','title')} != item:
            raise ValueError('Draft, source, history or human review changed: '+uid)
        x['already'] = False
        result.append(x)
    return result


def apply(report: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, cache: Path, evidence: Path, backup_dir: Path) -> dict:
    verify_evidence(cache,evidence)
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db, closing(readonly(reviews)) as review_db:
        _prepare(report,source,db,review_db)
    backup(site,editorial,metadata,reviews,backup_dir)
    if site.is_symlink() or editorial.is_symlink() or site.resolve(strict=True) == editorial.resolve(strict=True): raise ValueError('Invalid paths')
    target=site.resolve(strict=True); lock=target.with_name('.'+target.name+'.l188-refresh.lock'); token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream: stream.write(token)
        verify_evidence(cache,evidence)
        with closing(readonly(site)) as source, closing(sqlite3.connect(editorial.resolve(strict=True).as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
            source.execute('BEGIN'); db.execute('BEGIN IMMEDIATE')
            class Reviews:
                def execute(self, query, args): return db.execute(query.replace('FROM research_reviews','FROM reviews.research_reviews'),args)
            rows=_prepare(report,source,db,Reviews())
            db.execute('''CREATE TABLE IF NOT EXISTS editorial_source_findings (uid TEXT NOT NULL, revision INTEGER NOT NULL, source_hash TEXT NOT NULL, arxiv TEXT NOT NULL, paper_sha256 TEXT NOT NULL, location TEXT NOT NULL, summary TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')), PRIMARY KEY(uid,revision,arxiv,paper_sha256))''')
            for row in rows:
                if row['already']: continue
                uid,oldrev,rev=row['uid'],row['revision'],row['revision']+1
                proof=PROOFS[row['arxiv']]
                prov=json.dumps({'kind':KIND,'previous_revision':oldrev,'restored_revision':1,'arxiv':row['arxiv'],'paper_sha256':proof['cache_sha256'],'archive_sha256':proof['archive_sha256'],'source_version':proof['version']},sort_keys=True)
                audit=render_many([(uid,rev,row['base'])])[uid]
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',(row['base'],rev,prov,uid))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",(uid,rev,row['source_hash'],row['title'],row['base'],prov))
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',(uid,rev,audit['rendered'],audit['fallbacks'],int(audit['warning'])))
                old_reviews=db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(uid,oldrev)).fetchall()
                for model,notes,when in old_reviews:
                    db.execute('INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,?,?,?)',(uid,rev,row['source_hash'],'l188-carried:'+model,'needs_revision',f'沿用第 {oldrev} 版的机器疑点（{when}）；恢复后仍需核查。\n{notes}',json.dumps({'kind':'carried_forward','original_revision':oldrev})))
                db.execute('INSERT INTO editorial_source_findings(uid,revision,source_hash,arxiv,paper_sha256,location,summary) VALUES(?,?,?,?,?,?,?)',(uid,rev,row['source_hash'],row['arxiv'],proof['cache_sha256'],'固定版本源码与本地缓存','来源缓存缺少论文外部输入，宏含义无法完整核实；已恢复宏展开前的机器稿，公式及数学内容仍需对照原始资料核查。'))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token: lock.unlink()
    return {'applied':sum(not x['already'] for x in rows),'already_applied':sum(x['already'] for x in rows)}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','reviews','cache','evidence','report'): p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--metadata',type=Path); p.add_argument('--backup-dir',type=Path); a=p.parse_args()
    if a.action == 'preview':
        report=preview(a.site,a.editorial,a.reviews,a.cache,a.evidence)
        with a.report.open('x',encoding='utf-8') as out: json.dump(report,out,indent=2)
        print(json.dumps({'eligible':len(report['items'])}))
    else:
        if not a.metadata or not a.backup_dir: p.error('apply requires --metadata and --backup-dir')
        print(json.dumps(apply(json.loads(a.report.read_text(encoding='utf-8')),a.site,a.editorial,a.metadata,a.reviews,a.cache,a.evidence,a.backup_dir)))


if __name__ == '__main__': main()
