"""Apply source-bound sentence breaks to machine topic drafts, keeping their history."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_card_draft_math_l188 import delimit_topic_simple
from scripts.research_format_pilot_l188 import MODEL, PROMPT_VERSION, build_candidate
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-card-topic-paragraphs-l188-v1'
KIND='l188_topic_paragraphs_v1'
GENERAL_KIND='l188_machine_card_paragraph_boundaries_v1'
SUPPORTED_MACHINE_KINDS={'l188_external_exact_title_v1', 'l188_external_spaced_math_v1',
    'l188_external_spaced_notation_v1', 'l188_raw_math_boundaries_v1',
    'l188_existing_card_spacing_v1', 'l188_isolated_greek_math_v1'}


def filtered_candidate(markdown: str, raw: str, expected_hash: str) -> tuple[str,int] | None:
    proposal=json.loads(raw)
    original_candidate=build_candidate(markdown,proposal)
    if digest(original_candidate)!=expected_hash:raise ValueError('Model receipt changed')
    anchors=[anchor for anchor in proposal['break_before'] if markdown[markdown.index(anchor)-2] in '.?!']
    if not anchors:return None
    updated=build_candidate(markdown,{'break_before':anchors})
    body=updated.split('\n\n',1)[1]
    if min(len(part.strip()) for part in body.split('\n\n'))<45:return None
    return updated,len(anchors)


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    if not jobs or len(jobs)>20:raise ValueError('Invalid job count')
    identity=renderer_sha256();receipts=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as r:
            if r.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,PROMPT_VERSION)]:
                raise ValueError('Job manifest changed')
            for row in r.execute('''SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,
                input_tokens,output_tokens,updated_at FROM tasks WHERE state='ready' ORDER BY uid'''):
                if row[0]!='card' or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',row[1]) or row[1] in seen:
                    raise ValueError('Invalid or duplicate candidate')
                seen.add(row[1]);receipts.append(row)
    candidates=[]
    for _,uid,sha,rev,old_hash,breaks,candidate_hash,tokens_in,tokens_out,updated_at in receipts:
        source=db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?',(uid,)).fetchone()
        old=db.execute('''SELECT source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                          WHERE card_id=? AND revision=?''',(uid,rev)).fetchone()
        current=db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                              WHERE card_id=? ORDER BY revision DESC LIMIT 1''',(uid,)).fetchone()
        manual=db.execute("SELECT 1 FROM card_editorial_history WHERE card_id=? AND origin='manual' LIMIT 1",(uid,)).fetchone()
        if (not source or source[1] is not None or digest(source[0] or '')!=sha or not old or not current or manual
                or old[0]!=sha or old[1]!=(source[0] or '') or old[4]!='machine' or digest(old[3])!=old_hash):
            raise ValueError('Source or old draft changed: '+uid)
        try:old_kind=json.loads(old[5]).get('kind')
        except (ValueError,TypeError,AttributeError):raise ValueError('Invalid provenance: '+uid)
        baseline=MARKER+'\n## '+old[2]+'\n\n'+old[1]
        if old_kind=='l188_machine_topic_label_v1':
            valid=rev==1 and old[3]==baseline
        elif old_kind=='l188_topic_simple_math_v1':
            prev=db.execute('''SELECT source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                               WHERE card_id=? AND revision=?''',(uid,rev-1)).fetchone()
            try:prev_kind=json.loads(prev[5]).get('kind') if prev else ''
            except (ValueError,TypeError,AttributeError):prev_kind=''
            valid=(rev==2 and prev and prev[0]==sha and prev[1]==old[1] and prev[2]==old[2] and prev[3]==baseline
                   and prev[4]=='machine' and prev_kind=='l188_machine_topic_label_v1'
                   and delimit_topic_simple(prev[3])[0]==old[3])
        elif old_kind in SUPPORTED_MACHINE_KINDS:
            valid=old[3].startswith(MARKER+'\n## '+old[2]+'\n\n')
        else:valid=False
        if not valid:raise ValueError('Draft is not a supported machine topic: '+uid)
        result_kind = GENERAL_KIND if old_kind in SUPPORTED_MACHINE_KINDS else KIND
        body=old[3].split('\n\n',1)[1]
        if len(body)<450 or '\n\n' in body:raise ValueError('Draft no longer eligible: '+uid)
        result=filtered_candidate(old[3],breaks,candidate_hash)
        if not result:continue
        new,count=result
        already=False
        if current==(rev,sha,old[1],old[2],old[3],'machine',old[5]):pass
        elif current[:6]==(rev+1,sha,old[1],old[2],new,'machine'):
            try:provenance=json.loads(current[6])
            except (ValueError,TypeError):raise ValueError('Current provenance changed: '+uid)
            if provenance.get('kind')!=result_kind or provenance.get('previous_revision')!=rev:
                raise ValueError('Current revision is unrelated: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        candidates.append({'uid':uid,'source_hash':sha,'source':old[1],'revision':rev,'title':old[2],
            'old':old[3],'new':new,'raw':breaks,'breaks':count,'previous_kind':old_kind,'updated_at':updated_at,
            'input_tokens':tokens_in,'output_tokens':tokens_out,'already':already,'result_kind':result_kind})
    for start in range(0,len(candidates),100):
        batch=candidates[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or a['rendered']!=b['rendered']
                    or a['observed_formulas']!=b['observed_formulas']):raise ValueError('Math changed: '+x['uid'])
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':sorted(candidates,key=lambda x:x['uid'])}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old']),
         'new_hash':digest(x['new']),'breaks_hash':digest(x['raw']),'breaks':x['breaks'],'updated_at':x['updated_at'],
         'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    return report_for(_read(site,editorial,jobs))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs)
    if report_for(initial)!=report or not initial['items']:raise ValueError('Preview inputs changed or no candidates')
    if all(x['already'] for x in initial['items']):return {'applied':0,'already_applied':len(initial['items'])}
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
                provenance=json.dumps({'kind':x['result_kind'],'model':MODEL,'prompt_version':PROMPT_VERSION,
                    'previous_revision':x['revision'],'previous_kind':x['previous_kind'],'breaks_hash':digest(x['raw']),
                    'breaks':x['breaks'],'model_time':x['updated_at'],'input_tokens':x['input_tokens'],
                    'output_tokens':x['output_tokens'],'math_review':'pending'},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,?,?,?,?,?,'machine',?)''',(x['uid'],x['revision']+1,x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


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
        result={'ready':len(report['items']),'breaks':sum(x['breaks'] for x in report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
