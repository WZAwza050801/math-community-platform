"""Rebuild damaged machine drafts from source, adding only source-exact math delimiters."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from scripts import research_canonical_math_pilot_l188 as pilot
from scripts.research_canonical_math_pilot_l188 import build_candidate
from scripts.research_card_existing_ascii_math_l188 import filter_source_exact
from scripts.research_format_pilot_l188 import MODEL, _math_spans
from scripts.research_raw_math_pilot_l188 import ASCII_HINT, validate_render
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import has_damaging_control, has_suspected_tex_tab, has_suspicious_control, renderer_sha256
from site_app.research_backup_l188 import backup

VERSION='l188-damaged-source-exact-math-v1'
REVIEW_VERSION='l188-review-source-exact-math-v1'
WARNING_VERSION='l188-warning-source-exact-math-v1'
FOLLOWUP_VERSION='l188-source-followup-ascii-math-v1'
MACHINE_FOLLOWUP_VERSION='l188-machine-followup-source-math-v1'
PROFILE='damaged'
FORMAT='research-damaged-source-exact-math-l188-v1'
FOLLOWUP_FORMAT='research-source-followup-ascii-math-l188-v1'
MACHINE_FOLLOWUP_FORMAT='research-machine-followup-source-math-l188-v1'
KIND='l188_source_exact_partial_math_v1'
OLD_KINDS={'machine_rewrite','json_escape_recovery','inline_double_escape_l187','json_math_opener_l187'}
FOLLOWUP_KINDS={KIND,'l188_source_exact_partial_paragraphs_v1','l188_source_exact_unformatted_v1','l188_source_exact_unformatted_paragraphs_v1'}
MACHINE_KINDS={'machine_rewrite','machine_draft'}
ID=re.compile(r'[A-Za-z0-9_-]{1,100}\Z')
pilot_request=pilot.request


def _kind(raw: str) -> str | None:
    try:
        value=json.loads(raw)
        return value.get('kind') if isinstance(value,dict) else None
    except (TypeError,ValueError): return None


def _damaged(value: str | None) -> bool:
    return has_damaging_control(value) or has_suspected_tex_tab(value)


def _inputs(db: sqlite3.Connection,uid: str,revision: int) -> dict:
    source=db.execute('SELECT statement,title FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
    old=db.execute('''SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?''',
                   (uid,revision)).fetchone()
    current=db.execute('''SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance
                          FROM editorial WHERE uid=?''',(uid,)).fetchone()
    histories=db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?',(uid,)).fetchall()
    if PROFILE=='machine-followup':
        selected=bool(old and revision==1 and _kind(old[4]) in MACHINE_KINDS and not (_damaged(old[1]) or _damaged(old[2])))
    elif PROFILE=='source-followup':
        selected=bool(old and _kind(old[4]) in FOLLOWUP_KINDS)
    elif PROFILE=='needs-revision':
        selected=bool(old and _kind(old[4])=='machine_rewrite' and not (_damaged(old[1]) or _damaged(old[2]))
            and db.execute("SELECT 1 FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision' LIMIT 1",(uid,revision)).fetchone())
    elif PROFILE=='formula-warning':
        audits=db.execute('SELECT fallbacks,warning FROM editorial_math_audit WHERE uid=? AND revision=?',(uid,revision)).fetchall()
        selected=bool(old and _kind(old[4])=='machine_rewrite' and not (_damaged(old[1]) or _damaged(old[2]))
            and len(audits)==1 and (audits[0][0] or audits[0][1]))
    else:
        selected=bool(old and (_damaged(old[1]) or _damaged(old[2])))
    if (not source or not isinstance(source[0],str) or not source[0] or len(source[0])>25000 or _damaged(source[0])
            or not old or not current or not histories or any(status!='pending_review' or _kind(provenance) not in (MACHINE_KINDS if PROFILE=='machine-followup' else OLD_KINDS|(FOLLOWUP_KINDS if PROFILE=='source-followup' else {KIND}))
                                                             for status,provenance in histories)
            or old[0]!=digest(source[0]) or old[3]!='pending_review' or _kind(old[4]) not in (MACHINE_KINDS if PROFILE=='machine-followup' else FOLLOWUP_KINDS if PROFILE=='source-followup' else OLD_KINDS)
            or not selected
            or current[1]!=old[0] or current[2]!=old[0] or current[5]!='pending_review' or not current[6]):
        raise ValueError('Source or machine history changed: '+uid)
    title=old[1]; title_origin='machine';result_kind=KIND
    if PROFILE=='machine-followup':
        if not isinstance(title,str) or not isinstance(old[2],str) or not old[2].startswith(MARKER+'\n## '+title+'\n\n'):
            raise ValueError('Unsupported machine draft: '+uid)
        base=old[2];result_kind=_kind(old[4])
    elif PROFILE=='source-followup':
        try:title_origin=json.loads(old[4]).get('title_origin')
        except (ValueError,TypeError,AttributeError):raise ValueError('Invalid provenance: '+uid)
        if (title_origin not in ('machine','source') or any(x in source[0] for x in ('$','\\','\n','\r','://'))
                or not isinstance(title,str) or not isinstance(old[2],str) or not old[2].startswith(MARKER+'\n## '+title+'\n\n')
                or old[2].split('\n\n',1)[1].replace('$','').replace('\n\n',' ')!=source[0]):
            raise ValueError('Draft is not source exact: '+uid)
        base=old[2];result_kind=_kind(old[4])
    else:
        if not title or has_suspicious_control(title) or '\n' in title:
            title=source[1];title_origin='source'
        base=MARKER+'\n## '+str(title)+'\n\n'+source[0]
    if not isinstance(title,str) or not title or has_suspicious_control(title) or '\n' in title or len(title)>250:
        raise ValueError('No safe source title: '+uid)
    _math_spans(base)
    return {'uid':uid,'source':source[0],'source_hash':old[0],'revision':revision,'title':title,'title_origin':title_origin,
            'base':base,'old':old,'current':current,'draft_sha256':digest(old[2]),'result_kind':result_kind}


def eligible(site: Path,editorial: Path,uid: str) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        row=db.execute('SELECT revision FROM editorial WHERE uid=?',(uid,)).fetchone()
        if not row:raise ValueError('Missing draft')
        item=_inputs(db,uid,row[0])
    old,current=item['old'],item['current']
    if current!=(item['revision'],item['source_hash'],item['source_hash'],old[1],old[2],'pending_review',1,old[4]):
        raise ValueError('Current draft changed')
    spans=_math_spans(item['base']);body=item['base'].find('\n\n')+2
    if not any(not any(a<=match.start()<b for a,b in spans) for match in ASCII_HINT.finditer(item['base'],body)):
        raise ValueError('No selected math clue')
    if PROFILE=='formula-warning':
        audits=render_many([('old',item['revision'],old[2]),('source',item['revision'],item['base'])])
        if not (audits['old']['fallbacks'] or audits['old']['warning']):raise ValueError('Current draft has no renderer warning')
        if audits['source']['fallbacks'] or audits['source']['warning']:raise ValueError('Source has renderer warning')
    if PROFILE=='machine-followup':
        audit=render_many([('old',item['revision'],item['base'])])['old']
        if audit['fallbacks'] or audit['warning']:raise ValueError('Machine draft has renderer warning')
    return {**item,'kind':'canonical','markdown':item['base']}


def create(site: Path,editorial: Path,job: Path,limit: int=50,exclude_jobs: tuple[Path,...]=(),exclude_source_jobs: tuple[Path,...]=(),reviews: Path|None=None) -> dict:
    if not 1<=limit<=50:raise ValueError('Batch limit must be 1 to 50')
    completed=set();completed_sources=set()
    reviewed=set()
    if reviews is not None:
        with closing(readonly(reviews)) as db:reviewed={row[0] for row in db.execute('SELECT DISTINCT uid FROM research_reviews')}
    for previous in exclude_jobs:
        with closing(readonly(previous)) as receipt:
            renderers=receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()
            if (receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                    or len(renderers)!=1 or not isinstance(renderers[0][0],str)
                    or not re.fullmatch(r'[0-9a-f]{64}',renderers[0][0])):
                raise ValueError('Excluded job or renderer changed')
            completed.update(receipt.execute("SELECT uid,source_hash,revision,draft_sha256 FROM tasks WHERE attempts>0"))
    for previous in exclude_source_jobs:
        with closing(readonly(previous)) as receipt:
            manifest=receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()
            renderers=receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()
            if (len(manifest)!=1 or manifest[0][0]!=MODEL or manifest[0][1] not in (VERSION,REVIEW_VERSION,'l188-damaged-source-exact-math-v1')
                    or len(renderers)!=1 or not isinstance(renderers[0][0],str)
                    or not re.fullmatch(r'[0-9a-f]{64}',renderers[0][0])):
                raise ValueError('Excluded source job or renderer changed')
            completed_sources.update(receipt.execute('SELECT uid,source_hash FROM tasks WHERE attempts>0'))
    with closing(readonly(editorial)) as db:
        if PROFILE=='needs-revision':
            rows=db.execute("""SELECT e.uid,e.title,e.markdown,e.provenance FROM editorial e
                WHERE e.in_source=1 AND e.status='pending_review' AND EXISTS
                (SELECT 1 FROM editorial_machine_review r WHERE r.uid=e.uid AND r.revision=e.revision AND r.verdict='needs_revision')
                ORDER BY e.uid""").fetchall()
        elif PROFILE=='formula-warning':
            rows=db.execute("""SELECT e.uid,e.title,e.markdown,e.provenance FROM editorial e
                WHERE e.in_source=1 AND e.status='pending_review' AND EXISTS
                (SELECT 1 FROM editorial_math_audit a WHERE a.uid=e.uid AND a.revision=e.revision
                 AND (a.fallbacks>0 OR a.warning=1)) ORDER BY e.uid""").fetchall()
        else:
            rows=db.execute("SELECT uid,title,markdown,provenance FROM editorial WHERE in_source=1 AND status='pending_review' ORDER BY uid").fetchall()
    items=[]
    for uid,title,markdown,provenance in rows:
        if not isinstance(uid,str) or not ID.fullmatch(uid) or uid in reviewed or _kind(provenance) not in (MACHINE_KINDS if PROFILE=='machine-followup' else FOLLOWUP_KINDS if PROFILE=='source-followup' else OLD_KINDS):continue
        if PROFILE=='damaged' and not (_damaged(title) or _damaged(markdown)):continue
        if PROFILE in ('needs-revision','formula-warning') and (_kind(provenance)!='machine_rewrite' or _damaged(title) or _damaged(markdown)):continue
        try:item=eligible(site,editorial,uid)
        except (ValueError,sqlite3.Error):continue
        if (uid,item['source_hash'],item['revision'],item['draft_sha256']) in completed or (uid,item['source_hash']) in completed_sources:continue
        items.append(item)
        if len(items)==limit:break
    fd=os.open(job,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    with closing(sqlite3.connect(job)) as db,db:
        db.execute('''CREATE TABLE tasks(kind TEXT NOT NULL,uid TEXT NOT NULL,source_hash TEXT NOT NULL,
            revision INTEGER NOT NULL,draft_sha256 TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,input_tokens INTEGER NOT NULL DEFAULT 0,output_tokens INTEGER NOT NULL DEFAULT 0,
            unknown_usage INTEGER NOT NULL DEFAULT 0,elapsed_ms INTEGER NOT NULL DEFAULT 0,breaks_json TEXT NOT NULL DEFAULT '',
            candidate_sha256 TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(kind,uid))''')
        db.executemany('INSERT INTO tasks(kind,uid,source_hash,revision,draft_sha256) VALUES(?,?,?,?,?)',
                       [('canonical',x['uid'],x['source_hash'],x['revision'],x['draft_sha256']) for x in items])
        db.execute('CREATE TABLE manifest(model TEXT NOT NULL,prompt_version TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)',(MODEL,VERSION,datetime.now(timezone.utc).isoformat()))
        db.execute('CREATE TABLE renderer_manifest(sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO renderer_manifest VALUES(?)',(renderer_sha256(),))
    return {'prepared':len(items)}


def source_proposal(source: str,base: str,proposal: dict) -> dict:
    result=filter_source_exact(source,base,proposal)
    # Reject notation whose raw TeX interpretation changes its visible meaning.
    result={'math':[x for x in result['math'] if not re.search(
        r'[_^]\(|\s+o\s+|<[A-Za-z]>|~|[_^](?:[0-9]{2,}|[+-][0-9]|[0-9]+\.[0-9]+)',x['text'])]}
    if PROFILE in ('source-followup','machine-followup'):
        result={'math':[x for x in result['math'] if '*' not in x['text'] and not re.search(r'Σ\s*[_^]|(?<![\w^_])[A-Za-z]\d+(?!\w)|[\u0300-\u036f\u2070-\u209f\u00b9\u00b2\u00b3]',x['text'])]}
    return result


def _request(item: dict,key: str) -> dict:
    result=pilot_request(item,key)
    if result['state']!='ready':return result
    try:
        proposed=json.loads(result['proposal']); safe=source_proposal(item['source'],item['base'],proposed)
        revised,expressions=build_candidate(item['base'],safe)
        validate_render(item['base'],revised,expressions)
        result.update(state='ready' if expressions else 'no_change',proposal=json.dumps(safe,ensure_ascii=False),
                      candidate_hash=digest(revised),error='source_filtered_'+str(len(proposed['math'])-len(safe['math'])))
    except (ValueError,TypeError,KeyError):
        result.update(state='invalid',proposal='',candidate_hash='',error='source_validation_failed')
    return result


@contextmanager
def pilot_mode():
    old=(pilot.VERSION,pilot.eligible,pilot.request)
    pilot.VERSION,pilot.eligible,pilot.request=VERSION,eligible,_request
    try:yield
    finally:pilot.VERSION,pilot.eligible,pilot.request=old


@contextmanager
def profile_mode(profile: str):
    global PROFILE,VERSION
    if profile not in ('damaged','needs-revision','formula-warning','source-followup','machine-followup'):raise ValueError('Unknown profile')
    old=PROFILE,VERSION
    PROFILE=profile
    VERSION=REVIEW_VERSION if profile=='needs-revision' else WARNING_VERSION if profile=='formula-warning' else FOLLOWUP_VERSION if profile=='source-followup' else MACHINE_FOLLOWUP_VERSION if profile=='machine-followup' else 'l188-damaged-source-exact-math-v1'
    try:yield
    finally:PROFILE,VERSION=old


def run(site: Path,editorial: Path,job: Path,workers: int=3) -> dict:
    with pilot_mode():return pilot.run(site,editorial,job,workers)


def revalidate(site: Path,editorial: Path,job: Path,output: Path) -> dict:
    with closing(readonly(job)) as source:
        if (source.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                or source.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(renderer_sha256(),)]):
            raise ValueError('Job or renderer changed')
        fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
        with closing(sqlite3.connect(output)) as dest:source.backup(dest)
    with closing(sqlite3.connect(output)) as db:
        rows=db.execute("SELECT uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256 FROM tasks WHERE state='ready' ORDER BY uid").fetchall()
        filtered=0
        for uid,sha,revision,old_hash,raw,candidate_hash in rows:
            item=eligible(site,editorial,uid)
            if (item['source_hash'],item['revision'],item['draft_sha256'])!=(sha,revision,old_hash):raise ValueError('Input changed: '+uid)
            proposal=json.loads(raw)
            original,expressions=build_candidate(item['base'],proposal)
            if digest(original)!=candidate_hash:raise ValueError('Original candidate changed: '+uid)
            safe=source_proposal(item['source'],item['base'],proposal)
            revised,accepted=build_candidate(item['base'],safe)
            validate_render(item['base'],revised,accepted)
            filtered+=len(expressions)-len(accepted)
            db.execute("UPDATE tasks SET state=?,breaks_json=?,candidate_sha256=?,error=? WHERE uid=?",
                       ('ready' if accepted else 'no_change',json.dumps(safe,ensure_ascii=False),digest(revised),'revalidated',uid))
        db.commit()
        return {'states':dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')),'filtered_expressions':filtered}


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    if not jobs or len(jobs)>20:raise ValueError('Invalid job count')
    identity=renderer_sha256();records=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as receipt:
            if (receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                    or receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(identity,)]):
                raise ValueError('Job or renderer changed')
            for row in receipt.execute('''SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,
                                          input_tokens,output_tokens FROM tasks WHERE state='ready' ORDER BY uid'''):
                if row[0]!='canonical' or not isinstance(row[1],str) or not ID.fullmatch(row[1]) or row[1] in seen:
                    raise ValueError('Invalid or duplicate candidate')
                seen.add(row[1]);records.append(row)
    has_reviews=any(row[1]=='reviews' for row in db.execute('PRAGMA database_list'))
    items=[]
    for _,uid,sha,rev,old_hash,raw,new_hash,tin,tout in records:
        x=_inputs(db,uid,rev);old=x['old'];current=x['current']
        if x['source_hash']!=sha or x['draft_sha256']!=old_hash:raise ValueError('Source or draft changed: '+uid)
        try:proposal=json.loads(raw)
        except (ValueError,TypeError) as exc:raise ValueError('Invalid proposal: '+uid) from exc
        if source_proposal(x['source'],x['base'],proposal)!=proposal:raise ValueError('Expression not source exact: '+uid)
        revised,expressions=build_candidate(x['base'],proposal)
        if not expressions or digest(revised)!=new_hash:raise ValueError('Candidate changed: '+uid)
        already=False
        if current==(rev,sha,sha,old[1],old[2],'pending_review',1,old[4]):pass
        elif (current[0]==rev+1 and current[3]==x['title'] and current[4]==revised):
            try:provenance=json.loads(current[7])
            except (TypeError,ValueError) as exc:raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(provenance,dict) or provenance.get('kind')!=x['result_kind'] or provenance.get('previous_revision')!=rev
                    or (PROFILE in ('source-followup','machine-followup') and provenance.get('prompt_version')!=VERSION)
                    or provenance.get('title_origin')!=x['title_origin']):raise ValueError('Current provenance changed: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        if not already and has_reviews and db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1',(uid,)).fetchone():continue
        x.update(new=revised,expressions=expressions,proposal=raw,input_tokens=tin,output_tokens=tout,already=already)
        items.append(x)
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        if PROFILE=='formula-warning':
            old_audits=render_many([(x['uid'],x['revision'],x['old'][2]) for x in batch])
            if any(not (old_audits[x['uid']]['fallbacks'] or old_audits[x['uid']]['warning']) for x in batch):
                raise ValueError('Original draft warning changed')
        before=render_many([(x['uid'],x['revision'],x['base']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']];remaining=list(b['observed_formulas'])
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning']
                    or b['rendered']!=a['rendered']+len(x['expressions'])):raise ValueError('Rendering changed: '+x['uid'])
            for expression in x['expressions']:
                if expression not in remaining:raise ValueError('Formula not rendered: '+x['uid'])
                remaining.remove(expression)
            if sorted(remaining)!=sorted(a['observed_formulas']):raise ValueError('Existing formulas changed: '+x['uid'])
            x['audit']=b
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':MACHINE_FOLLOWUP_FORMAT if PROFILE=='machine-followup' else FOLLOWUP_FORMAT if PROFILE=='source-followup' else FORMAT,'renderer_sha256':identity,'items':items}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':x['draft_sha256'],
         'old_title_hash':digest(x['old'][1]),'old_provenance_hash':digest(x['old'][4]),'new_title_hash':digest(x['title']),
         'base_hash':digest(x['base']),'new_hash':digest(x['new']),'proposal_hash':digest(x['proposal']),
         'expressions':len(x['expressions']),'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path],reviews: Path|None=None) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        if reviews is not None:db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path],reviews: Path|None=None) -> dict:return report_for(_read(site,editorial,jobs,reviews))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs,reviews)
    if report_for(initial)!=report or not initial['items']:raise ValueError('Preview inputs changed or no candidates')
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
                provenance=json.dumps({'kind':x['result_kind'],'model':MODEL,'prompt_version':VERSION,'previous_revision':x['revision'],
                    'title_origin':x['title_origin'],'proposal_hash':digest(x['proposal']),'expressions':len(x['expressions']),
                    'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],'renderer_sha256':plan['renderer_sha256'],
                    'math_review':'pending'},sort_keys=True)
                db.execute('UPDATE editorial SET title=?,markdown=?,revision=?,provenance=? WHERE uid=?',
                           (x['title'],x['new'],rev,provenance,x['uid']))
                db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                              VALUES(?,?,?,?,?,'pending_review',?)''',(x['uid'],rev,x['source_hash'],x['title'],x['new'],provenance))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                                        (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                previous=db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(x['uid'],x['revision'])).fetchall()
                for model,notes,when in previous:
                    action='仅为来源可对应的片段补充公式定界符' if PROFILE=='machine-followup' else '从原始陈述重排'
                    note=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版{action}，旧疑点是否解决仍需核查。\n{notes}'
                    db.execute('''INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage)
                                  VALUES(?,?,?,?,'needs_revision',?,?)''',
                               (x['uid'],rev,x['source_hash'],'l188-carried:'+model,note,json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('create','run','revalidate','preview','apply'))
    for name in ('site','editorial'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--job',type=Path,action='append',required=True)
    parser.add_argument('--exclude-job',type=Path,action='append',default=[])
    parser.add_argument('--exclude-source-job',type=Path,action='append',default=[])
    parser.add_argument('--profile',choices=('damaged','needs-revision','formula-warning','source-followup','machine-followup'),default='damaged')
    parser.add_argument('--output-job',type=Path)
    for name in ('report','metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    parser.add_argument('--limit',type=int,default=50);parser.add_argument('--workers',type=int,default=3)
    args=parser.parse_args()
    if args.action in ('create','run','revalidate') and len(args.job)!=1:parser.error('Action requires one job')
    with profile_mode(args.profile):
        if args.action=='create':result=create(args.site,args.editorial,args.job[0],args.limit,tuple(args.exclude_job),tuple(args.exclude_source_job),args.reviews)
        elif args.action=='run':result=run(args.site,args.editorial,args.job[0],args.workers)
        elif args.action=='revalidate':
            if not args.output_job:parser.error('revalidate requires --output-job')
            result=revalidate(args.site,args.editorial,args.job[0],args.output_job)
        elif args.action=='preview':
            if not args.report:parser.error('preview requires --report')
            report=preview(args.site,args.editorial,args.job,args.reviews)
            fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
            result={'ready':len(report['items']),'expressions':sum(x['expressions'] for x in report['items'])}
        else:
            if not all((args.report,args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires report, metadata, reviews and backup')
            result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,
                         args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
