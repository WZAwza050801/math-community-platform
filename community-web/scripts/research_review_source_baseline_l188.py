"""Replace flagged machine rewrites with clean, version-bound source text."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_damaged_source_reformat_l188 import OLD_KINDS,_damaged
from scripts.research_raw_math_pilot_l188 import ASCII_HINT
from scripts.research_format_pilot_l188 import _math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER,digest,readonly
from site_app.research_aux_math_l188 import has_suspicious_control,renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-review-source-baseline-l188-v1'
KIND='l188_source_exact_unformatted_v1'
PARAGRAPH_KIND='l188_source_exact_unformatted_paragraphs_v1'
SCAN_FORMAT='research-body-math-scan-l188-v1'


def _kind(raw: str) -> str | None:
    try:
        value=json.loads(raw)
        return value.get('kind') if isinstance(value,dict) else None
    except (TypeError,ValueError):return None


def _prepare(db: sqlite3.Connection,audit: Path) -> dict:
    identity=renderer_sha256()
    with closing(readonly(audit)) as scan:
        if scan.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()!=[(SCAN_FORMAT,identity)]:raise ValueError('Scan or renderer changed')
        rows=scan.execute('SELECT uid,revision,source_hash,draft_sha256 FROM body_math_scan ORDER BY uid').fetchall()
    has_reviews=any(row[1]=='reviews' for row in db.execute('PRAGMA database_list'))
    items=[]
    for uid,revision,sha,old_hash in rows:
        old=db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?',(uid,revision)).fetchone()
        if not old or _kind(old[4])!='machine_rewrite' or old[3]!='pending_review' or _damaged(old[1]) or _damaged(old[2]):continue
        if not db.execute("SELECT 1 FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision' LIMIT 1",(uid,revision)).fetchone():continue
        source=db.execute('SELECT statement,title FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
        current=db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?',(uid,)).fetchone()
        histories=db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?',(uid,)).fetchall()
        if (not source or not isinstance(source[0],str) or not source[0] or len(source[0])>25000 or _damaged(source[0])
                or not current or not histories or any(status!='pending_review' or _kind(provenance) not in OLD_KINDS|{KIND} for status,provenance in histories)
                or old[0]!=sha or digest(source[0])!=sha or digest(old[2])!=old_hash
                or current[1]!=sha or current[2]!=sha or current[5]!='pending_review' or not current[6]):continue
        title=old[1];origin='machine'
        if not title or has_suspicious_control(title) or '\n' in title:title=source[1];origin='source'
        if not isinstance(title,str) or not title or has_suspicious_control(title) or '\n' in title or len(title)>250:continue
        base=MARKER+'\n## '+title+'\n\n'+source[0]
        try:spans=_math_spans(base)
        except ValueError:continue
        body_start=base.find('\n\n')+2
        if any(not any(a<=match.start()<b for a,b in spans) for match in ASCII_HINT.finditer(base,body_start)):continue
        if base==old[2] and title==old[1]:continue
        already=False
        if current==(revision,sha,sha,old[1],old[2],'pending_review',1,old[4]):pass
        elif current[0]==revision+1 and current[3]==title and current[4]==base:
            try:provenance=json.loads(current[7])
            except (TypeError,ValueError) as exc:raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(provenance,dict) or provenance.get('kind')!=KIND or provenance.get('previous_revision')!=revision
                    or provenance.get('title_origin')!=origin):raise ValueError('Current provenance changed: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        if not already and has_reviews and db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1',(uid,)).fetchone():continue
        items.append({'uid':uid,'source':source[0],'source_hash':sha,'revision':revision,'old':old,'new':base,'title':title,'origin':origin,'already':already})
    safe=[]
    for start in range(0,len(items),100):
        batch=items[start:start+100];audits=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a=audits[x['uid']]
            if a['fallbacks'] or a['warning']:continue
            x['audit']=a;safe.append(x)
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':safe}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old'][2]),
         'old_title_hash':digest(x['old'][1]),'old_provenance_hash':digest(x['old'][4]),'new_hash':digest(x['new']),
         'new_title_hash':digest(x['title']),'rendered':x['audit']['rendered']} for x in plan['items']]}


def _read(site: Path,editorial: Path,audit: Path,reviews: Path|None=None) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        if reviews is not None:db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db,audit)


def preview(site: Path,editorial: Path,audit: Path,reviews: Path|None=None) -> dict:return report_for(_read(site,editorial,audit,reviews))


def apply(report: dict,site: Path,editorial: Path,audit: Path,metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,audit,reviews)
    if report_for(initial)!=report or not initial['items']:raise ValueError('Preview changed or no candidates')
    if all(x['already'] for x in initial['items']):return {'applied':0,'already_applied':len(initial['items'])}
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',))
            db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,audit)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:continue
                rev=x['revision']+1
                provenance=json.dumps({'kind':KIND,'previous_revision':x['revision'],'title_origin':x['origin'],
                    'source_format':'unchanged','math_review':'pending'},sort_keys=True)
                db.execute('UPDATE editorial SET title=?,markdown=?,revision=?,provenance=? WHERE uid=?',(x['title'],x['new'],rev,provenance,x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (x['uid'],rev,x['source_hash'],x['title'],x['new'],provenance))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                                        (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                for model,notes,when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(x['uid'],x['revision'])).fetchall():
                    note=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版显示原始陈述，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)",
                               (x['uid'],rev,x['source_hash'],'l188-carried:'+model,note,json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','audit','report'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        report=preview(args.site,args.editorial,args.audit,args.reviews)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'existing_formulas':sum(x['rendered'] for x in report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.audit,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
