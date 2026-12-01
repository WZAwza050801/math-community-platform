"""Apply validated paragraph-only changes to existing machine reading drafts."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_format_pilot_l188 import MODEL, PROMPT_VERSION, build_candidate
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-paragraph-candidates-l188-v1'
KIND='l188_machine_paragraph_boundaries_v1'


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    identity=renderer_sha256();receipts=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as r:
            manifest=r.execute('SELECT model,prompt_version FROM manifest').fetchall()
            if manifest!=[(MODEL,PROMPT_VERSION)]:raise ValueError('Job manifest mismatch')
            rows=r.execute("""SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,input_tokens,output_tokens
                FROM tasks WHERE state='ready' ORDER BY uid""").fetchall()
            for row in rows:
                if row[0]!='canonical' or row[1] in seen:raise ValueError('Duplicate or non-canonical candidate')
                seen.add(row[1]);receipts.append(row)
    candidates=[]
    for _,uid,source_hash,revision,old_sha,breaks,new_sha,input_tokens,output_tokens in receipts:
        if revision!=1:raise ValueError('Only first-version machine drafts are eligible: '+uid)
        source=db.execute('SELECT statement FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
        current=db.execute('''SELECT source_hash,draft_source_hash,title,markdown,status,provenance,revision,in_source
                              FROM editorial WHERE uid=?''',(uid,)).fetchone()
        old=db.execute('''SELECT source_hash,title,markdown,status,provenance FROM editorial_history
                          WHERE uid=? AND revision=?''',(uid,revision)).fetchone()
        if not source or not current or not old or digest(source[0] or '')!=source_hash:
            raise ValueError('Source or draft missing: '+uid)
        try:old_provenance=json.loads(old[4])
        except (TypeError,ValueError):raise ValueError('Draft provenance is not machine-readable: '+uid)
        if (old_provenance.get('kind')!='machine_rewrite' or old[0]!=source_hash or old[3]!='pending_review'
                or digest(old[2])!=old_sha or current[0]!=source_hash or current[1]!=source_hash or not current[7]):
            raise ValueError('Old draft or source changed: '+uid)
        candidate=build_candidate(old[2],json.loads(breaks))
        if candidate==old[2] or digest(candidate)!=new_sha:raise ValueError('Candidate changed: '+uid)
        already=False
        if (current[6]==revision and current[4]=='pending_review' and current[2]==old[1]
                and current[3]==old[2] and current[5]==old[4]):
            pass
        elif current[6]==revision+1 and current[4]=='pending_review' and current[2]==old[1] and current[3]==candidate:
            try:provenance=json.loads(current[5])
            except (TypeError,ValueError):raise ValueError('Current provenance changed: '+uid)
            if provenance.get('kind')!=KIND or provenance.get('previous_revision')!=revision:
                raise ValueError('Current revision is unrelated: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        history=db.execute('''SELECT revision,source_hash,title,markdown,status,provenance FROM editorial_history
                              WHERE uid=? ORDER BY revision''',(uid,)).fetchall()
        expected=[(revision,*old)]
        if already:expected.append((revision+1,source_hash,old[1],candidate,'pending_review',current[5]))
        if history!=expected:raise ValueError('Additional draft history requires review: '+uid)
        candidates.append({'uid':uid,'source_hash':source_hash,'revision':revision,'title':old[1],'old':old[2],
            'new':candidate,'breaks':breaks,'input_tokens':input_tokens,'output_tokens':output_tokens,'already':already})
    for start in range(0,len(candidates),100):
        batch=candidates[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or a['rendered']!=b['rendered']
                    or a['observed_formulas']!=b['observed_formulas']):raise ValueError('Math changed: '+x['uid'])
            x['audit']=b
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':sorted(candidates,key=lambda x:x['uid'])}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old']),
         'new_hash':digest(x['new']),'breaks_hash':digest(x['breaks']),
         'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    return report_for(_read(site,editorial,jobs))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs)
    if report_for(initial)!=report:raise ValueError('Preview inputs changed')
    if initial['items'] and all(x['already'] for x in initial['items']):
        return {'applied':0,'already_applied':len(initial['items'])}
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,jobs)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:continue
                rev=x['revision']+1
                provenance=json.dumps({'kind':KIND,'model':MODEL,'prompt_version':PROMPT_VERSION,
                    'previous_revision':x['revision'],'breaks_hash':digest(x['breaks']),
                    'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']},sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',(x['new'],rev,provenance,x['uid']))
                db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                    VALUES(?,?,?,?,?,'pending_review',?)''',(x['uid'],rev,x['source_hash'],x['title'],x['new'],provenance))
                a=x['audit']
                db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                           (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                previous=db.execute('''SELECT model,notes,reviewed_at FROM editorial_machine_review
                    WHERE uid=? AND revision=? AND verdict='needs_revision' ''',(x['uid'],x['revision'])).fetchall()
                for model,notes,when in previous:
                    inherited=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；新稿未重新核对，需继续核查。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                        VALUES(?,?,?,?,?,?,?)''',(x['uid'],rev,x['source_hash'],'l188-carried:'+model,'needs_revision',inherited,
                        json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),
            'already_applied':sum(x['already'] for x in plan['items']),'backup_dir':str(backup_dir)}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','report'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--job',type=Path,action='append',required=True)
    for name in ('metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        report=preview(args.site,args.editorial,args.job)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        result={'ready':len(report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
