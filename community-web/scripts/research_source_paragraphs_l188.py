"""Add source-bound sentence breaks to existing source-exact machine drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts import research_format_pilot_l188 as pilot
from scripts.research_card_paragraph_apply_l188 import filtered_candidate
from scripts.research_damaged_source_reformat_l188 import OLD_KINDS, KIND as SOURCE_KIND
from scripts.research_review_source_baseline_l188 import KIND as BASE_KIND, PARAGRAPH_KIND as BASE_PARAGRAPH_KIND
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-source-paragraphs-l188-v1'
KIND='l188_source_exact_partial_paragraphs_v1'
ID=re.compile(r'[A-Za-z0-9_-]{1,100}\Z')


def _kind(raw: str) -> str | None:
    try:
        data=json.loads(raw)
        return data.get('kind') if isinstance(data,dict) else None
    except (TypeError,ValueError):return None


def _inputs(db: sqlite3.Connection,uid: str,revision: int) -> dict:
    source=db.execute('SELECT statement FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
    old=db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?',(uid,revision)).fetchone()
    current=db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?',(uid,)).fetchone()
    histories=db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?',(uid,)).fetchall()
    if (not source or not isinstance(source[0],str) or not source[0] or not old or not current or not histories
            or any(status!='pending_review' or _kind(provenance) not in OLD_KINDS|{SOURCE_KIND,KIND,BASE_KIND,BASE_PARAGRAPH_KIND} for status,provenance in histories)
            or old[0]!=digest(source[0]) or old[3]!='pending_review' or _kind(old[4]) not in (SOURCE_KIND,BASE_KIND)
            or current[1]!=old[0] or current[2]!=old[0] or current[5]!='pending_review' or not current[6]):
        raise ValueError('Source or history changed: '+uid)
    try:provenance=json.loads(old[4])
    except (TypeError,ValueError) as exc:raise ValueError('Invalid provenance: '+uid) from exc
    title_origin=provenance.get('title_origin')
    if title_origin not in ('machine','source') or not old[2].startswith(MARKER+'\n## '+old[1]+'\n\n'):
        raise ValueError('Invalid source draft: '+uid)
    body=old[2].split('\n\n',1)[1]
    if len(body)<450 or '\n\n' in body:raise ValueError('Not a single long paragraph: '+uid)
    pilot._math_spans(old[2])
    return {'uid':uid,'source':source[0],'source_hash':old[0],'revision':revision,'old':old,'current':current,
            'title_origin':title_origin,'previous_kind':_kind(old[4]),'result_kind':BASE_PARAGRAPH_KIND if _kind(old[4])==BASE_KIND else KIND,
            'draft_sha256':digest(old[2])}


def create(site: Path,editorial: Path,sample: Path,job: Path,limit: int=50,exclude_jobs: tuple[Path,...]=(),exclude_source_jobs: tuple[Path,...]=(),only_baseline: bool=False,reviews: Path|None=None) -> dict:
    if not 1<=limit<=50:raise ValueError('Batch limit must be 1 to 50')
    excluded=set();excluded_sources=set();identity=renderer_sha256()
    for previous in (*exclude_jobs,*exclude_source_jobs):
        with closing(readonly(previous)) as db:
            renderers=db.execute('SELECT sha256 FROM renderer_manifest').fetchall()
            if (db.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(pilot.MODEL,pilot.PROMPT_VERSION)]
                    or len(renderers)!=1 or not isinstance(renderers[0][0],str)
                    or not re.fullmatch(r'[0-9a-f]{64}',renderers[0][0])):raise ValueError('Excluded job changed')
            rows=db.execute('SELECT uid,source_hash,revision,draft_sha256 FROM tasks WHERE attempts>0').fetchall()
            if previous in exclude_source_jobs:excluded_sources.update((uid,sha) for uid,sha,_,_ in rows)
            else:excluded.update(rows)
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        if reviews is not None:db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        rows=db.execute("SELECT uid,revision,provenance FROM editorial WHERE in_source=1 AND status='pending_review' ORDER BY uid").fetchall()
        items=[];expected=[]
        for uid,revision,provenance in rows:
            if not isinstance(uid,str) or not ID.fullmatch(uid) or _kind(provenance) not in ((BASE_KIND,) if only_baseline else (SOURCE_KIND,BASE_KIND)):continue
            if reviews is not None and db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1',(uid,)).fetchone():continue
            try:x=_inputs(db,uid,revision)
            except (ValueError,sqlite3.Error):continue
            if x['current']!=(revision,x['source_hash'],x['source_hash'],x['old'][1],x['old'][2],'pending_review',1,x['old'][4]):continue
            if (uid,x['source_hash']) in excluded_sources or (uid,x['source_hash'],revision,x['draft_sha256']) in excluded:continue
            items.append({'kind':'canonical','uid':uid})
            expected.append((uid,x['source_hash'],revision,x['draft_sha256']))
            if len(items)==limit:break
    if not items:return {'prepared':0}
    fd=os.open(sample,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(items,out)
    result=pilot.create_job(site,editorial,sample,job)
    with closing(sqlite3.connect(job)) as db,db:
        if db.execute('SELECT uid,source_hash,revision,draft_sha256 FROM tasks ORDER BY uid').fetchall()!=expected:
            raise ValueError('Input changed while creating job')
        db.execute('CREATE TABLE renderer_manifest(sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO renderer_manifest VALUES(?)',(identity,))
    return result


def run(site: Path,editorial: Path,job: Path,workers: int=3) -> dict:
    with closing(readonly(job)) as db:
        if db.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(renderer_sha256(),)]:raise ValueError('Renderer changed')
    return pilot.run_job(site,editorial,job,workers,False,False)


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    if not jobs or len(jobs)>20:raise ValueError('Invalid job count')
    identity=renderer_sha256();rows=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as receipt:
            if (receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(pilot.MODEL,pilot.PROMPT_VERSION)]
                    or receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(identity,)]):raise ValueError('Job or renderer changed')
            for row in receipt.execute("SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,input_tokens,output_tokens,updated_at FROM tasks WHERE state='ready' ORDER BY uid"):
                if row[0]!='canonical' or not isinstance(row[1],str) or not ID.fullmatch(row[1]) or row[1] in seen:raise ValueError('Invalid or duplicate candidate')
                seen.add(row[1]);rows.append(row)
    has_reviews=any(row[1]=='reviews' for row in db.execute('PRAGMA database_list'))
    items=[]
    for _,uid,sha,revision,old_hash,raw,new_hash,tin,tout,when in rows:
        x=_inputs(db,uid,revision);old=x['old'];current=x['current']
        if x['source_hash']!=sha or x['draft_sha256']!=old_hash:raise ValueError('Source or draft changed: '+uid)
        result=filtered_candidate(old[2],raw,new_hash)
        if not result:continue
        revised,count=result;already=False
        if current==(revision,sha,sha,old[1],old[2],'pending_review',1,old[4]):pass
        elif current[0]==revision+1 and current[3]==old[1] and current[4]==revised:
            try:provenance=json.loads(current[7])
            except (TypeError,ValueError) as exc:raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(provenance,dict) or provenance.get('kind')!=x['result_kind'] or provenance.get('previous_revision')!=revision
                    or provenance.get('title_origin')!=x['title_origin']):raise ValueError('Current provenance changed: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        if not already and has_reviews and db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1',(uid,)).fetchone():continue
        x.update(new=revised,raw=raw,breaks=count,input_tokens=tin,output_tokens=tout,when=when,already=already)
        items.append(x)
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old'][2]) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or a['rendered']!=b['rendered']
                    or a['observed_formulas']!=b['observed_formulas']):raise ValueError('Math changed: '+x['uid'])
            x['audit']=b
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':items}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':x['draft_sha256'],
         'old_title_hash':digest(x['old'][1]),'old_provenance_hash':digest(x['old'][4]),'new_hash':digest(x['new']),
         'proposal_hash':digest(x['raw']),'breaks':x['breaks'],'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path],reviews: Path|None=None) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        if reviews is not None:db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path],reviews: Path|None=None) -> dict:return report_for(_read(site,editorial,jobs,reviews))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs,reviews)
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
            plan=_prepare(db,jobs)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:continue
                rev=x['revision']+1
                provenance=json.dumps({'kind':x['result_kind'],'model':pilot.MODEL,'prompt_version':pilot.PROMPT_VERSION,
                    'previous_revision':x['revision'],'previous_kind':x['previous_kind'],'title_origin':x['title_origin'],
                    'breaks_hash':digest(x['raw']),'breaks':x['breaks'],'model_time':x['when'],
                    'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],'math_review':'pending'},sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',(x['new'],rev,provenance,x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (x['uid'],rev,x['source_hash'],x['old'][1],x['new'],provenance))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                                        (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                for model,notes,when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(x['uid'],x['revision'])).fetchall():
                    note=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版只调整分段，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)",
                               (x['uid'],rev,x['source_hash'],'l188-carried:'+model,note,json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('create','run','preview','apply'))
    for name in ('site','editorial'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--job',type=Path,action='append',required=True);parser.add_argument('--exclude-job',type=Path,action='append',default=[])
    parser.add_argument('--exclude-source-job',type=Path,action='append',default=[])
    parser.add_argument('--only-baseline',action='store_true')
    for name in ('sample','report','metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    parser.add_argument('--limit',type=int,default=50);parser.add_argument('--workers',type=int,default=3)
    args=parser.parse_args()
    if args.action in ('create','run') and len(args.job)!=1:parser.error('Action requires one job')
    if args.action=='create':
        if not args.sample:parser.error('create requires sample')
        result=create(args.site,args.editorial,args.sample,args.job[0],args.limit,tuple(args.exclude_job),tuple(args.exclude_source_job),args.only_baseline,args.reviews)
    elif args.action=='run':result=run(args.site,args.editorial,args.job[0],args.workers)
    elif args.action=='preview':
        if not args.report:parser.error('preview requires report')
        report=preview(args.site,args.editorial,args.job,args.reviews)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'breaks':sum(x['breaks'] for x in report['items'])}
    else:
        if not all((args.report,args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires report, metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
