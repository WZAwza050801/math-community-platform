"""Source-exact model-suggested delimiters for existing unlinked machine card drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from scripts import research_canonical_math_pilot_l188 as pilot
from scripts.research_canonical_math_pilot_l188 import build_candidate
from scripts.research_card_draft_scan_l188 import FORMAT as SCAN_FORMAT
from scripts.research_format_pilot_l188 import MODEL, _math_spans, load_item
from scripts.research_raw_math_pilot_l188 import ASCII_HINT, validate_render
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly, snapshot
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

VERSION = 'l188-existing-card-ascii-math-v1'
FORMAT = 'research-existing-card-ascii-math-l188-v1'
KIND = 'l188_existing_card_ascii_math_v1'
ID = re.compile(r'[A-Za-z0-9_-]{1,100}\Z')
OLD_KINDS = {'l188_machine_topic_label_v1','l188_existing_machine_topic_label_v1',
    'l188_existing_card_simple_math_v1','l188_topic_simple_math_v1','l188_topic_paragraphs_v1',
    'l188_machine_card_paragraph_boundaries_v1','l188_raw_math_boundaries_v1','l188_external_exact_title_v1'}
TOPIC_KINDS = {'l188_machine_topic_label_v1','l188_existing_machine_topic_label_v1',
               'l188_topic_simple_math_v1','l188_topic_paragraphs_v1'}


def _old(db: sqlite3.Connection, uid: str, rev: int, source: str) -> tuple:
    old = db.execute('''SELECT source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                        WHERE card_id=? AND revision=?''',(uid,rev)).fetchone()
    manual = db.execute("SELECT 1 FROM card_editorial_history WHERE card_id=? AND origin<>'machine' LIMIT 1",(uid,)).fetchone()
    if not old or manual or old[0]!=digest(source) or old[1]!=source or old[4]!='machine':
        raise ValueError('Source or machine history changed: '+uid)
    try: provenance=json.loads(old[5]); kind=provenance.get('kind')
    except (TypeError,ValueError,AttributeError) as exc: raise ValueError('Invalid provenance: '+uid) from exc
    if kind not in OLD_KINDS or not old[3].startswith('<!-- problem-markdown-v1 -->\n## '+old[2]+'\n\n'):
        raise ValueError('Unsupported machine draft: '+uid)
    topic=(kind in TOPIC_KINDS or (kind=='l188_existing_card_simple_math_v1'
                                 and provenance.get('previous_kind')=='l188_existing_machine_topic_label_v1'))
    return old,kind,topic


def eligible(site: Path,editorial: Path,uid: str) -> dict:
    item=load_item(site,editorial,'card',uid)
    with closing(readonly(editorial)) as db:
        old,_,_=_old(db,uid,item['revision'],item['source'])
        latest=db.execute('SELECT max(revision) FROM card_editorial_history WHERE card_id=?',(uid,)).fetchone()[0]
    if latest!=item['revision'] or digest(old[3])!=item['draft_sha256']:
        raise ValueError('Draft changed')
    _math_spans(item['markdown'])
    return item


def create(site: Path,editorial: Path,audit: Path,job: Path,limit: int=50,exclude_jobs: tuple[Path,...]=()) -> dict:
    if not 1<=limit<=50: raise ValueError('Batch limit must be 1 to 50')
    excluded=set()
    for previous in exclude_jobs:
        with closing(readonly(previous)) as db: excluded.update(uid for (uid,) in db.execute('SELECT uid FROM tasks'))
    with closing(readonly(audit)) as scan:
        if scan.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()!=[(SCAN_FORMAT,renderer_sha256())]:
            raise ValueError('Audit or renderer changed')
        rows=scan.execute('''SELECT card_id,source_hash,revision,content_hash FROM card_draft_scan
            WHERE kind='draft' AND origin='machine' AND fallbacks=0 AND warning=0 AND format_issue=0
              AND controls=0 AND syntax_flag=0 AND bare_macro_flag=0 ORDER BY card_id''').fetchall()
    selected=[]
    for uid,sha,rev,old_hash in rows:
        if uid in excluded or not isinstance(uid,str) or not ID.fullmatch(uid): continue
        try:
            item=eligible(site,editorial,uid)
            spans=_math_spans(item['markdown']); body=item['markdown'].find('\n\n')+2
            if ((item['source_hash'],item['revision'],item['draft_sha256'])!=(sha,rev,old_hash)
                    or not any(not any(a<=match.start()<b for a,b in spans)
                               for match in ASCII_HINT.finditer(item['markdown'],body))): continue
        except (ValueError,sqlite3.Error): continue
        selected.append(item)
        if len(selected)==limit: break
    fd=os.open(job,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    with closing(sqlite3.connect(job)) as db,db:
        db.execute('''CREATE TABLE tasks(kind TEXT NOT NULL,uid TEXT NOT NULL,source_hash TEXT NOT NULL,
            revision INTEGER NOT NULL,draft_sha256 TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,input_tokens INTEGER NOT NULL DEFAULT 0,output_tokens INTEGER NOT NULL DEFAULT 0,
            unknown_usage INTEGER NOT NULL DEFAULT 0,elapsed_ms INTEGER NOT NULL DEFAULT 0,breaks_json TEXT NOT NULL DEFAULT '',
            candidate_sha256 TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(kind,uid))''')
        db.executemany('INSERT INTO tasks(kind,uid,source_hash,revision,draft_sha256) VALUES(?,?,?,?,?)',
                       [('card',x['uid'],x['source_hash'],x['revision'],x['draft_sha256']) for x in selected])
        db.execute('CREATE TABLE manifest(model TEXT NOT NULL,prompt_version TEXT NOT NULL,created_at TEXT NOT NULL)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)',(MODEL,VERSION,datetime.now(timezone.utc).isoformat()))
        db.execute('CREATE TABLE renderer_manifest(sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO renderer_manifest VALUES(?)',(renderer_sha256(),))
    return {'prepared':len(selected)}


def filter_source_exact(source: str,markdown: str,proposal: dict) -> dict:
    if not isinstance(proposal,dict) or set(proposal)!={'math'} or not isinstance(proposal['math'],list) or len(proposal['math'])>20:
        raise ValueError('Invalid proposal')
    accepted=[]
    for entry in proposal['math']:
        if (not isinstance(entry,dict) or set(entry)!={'text','context'} or not isinstance(entry['text'],str)
                or not isinstance(entry['context'],str) or source.count(entry['context'])!=1
                or entry['context'].count(entry['text'])!=1 or re.search(r'\s+x\s+',entry['text'])): continue
        try:
            _,expressions=build_candidate(markdown,{'math':accepted+[entry]})
        except (ValueError,TypeError,KeyError): continue
        counts=Counter(expressions)
        if any(source.count(value)<count for value,count in counts.items()): continue
        accepted.append(entry)
    return {'math':accepted}


def _request(item: dict,key: str) -> dict:
    result=pilot_request(item,key)
    if result['state']!='ready': return result
    try:
        proposed=json.loads(result['proposal'])
        safe=filter_source_exact(item['source'],item['markdown'],proposed)
        revised,expressions=build_candidate(item['markdown'],safe)
        validate_render(item['markdown'],revised,expressions)
        result.update(state='ready' if expressions else 'no_change',proposal=json.dumps(safe,ensure_ascii=False),
                      candidate_hash=digest(revised),error='source_filtered_'+str(len(proposed['math'])-len(safe['math'])))
    except (ValueError,TypeError,KeyError):
        result.update(state='invalid',proposal='',candidate_hash='',error='source_validation_failed')
    return result


pilot_request=pilot.request


@contextmanager
def pilot_mode():
    previous=(pilot.VERSION,pilot.eligible,pilot.request)
    pilot.VERSION,pilot.eligible,pilot.request=VERSION,eligible,_request
    try: yield
    finally: pilot.VERSION,pilot.eligible,pilot.request=previous


def run(site: Path,editorial: Path,job: Path,workers: int=3) -> dict:
    with pilot_mode(): return pilot.run(site,editorial,job,workers)


def revalidate(site: Path,editorial: Path,job: Path,output: Path) -> dict:
    with closing(readonly(job)) as db:
        if (db.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                or db.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(renderer_sha256(),)]):
            raise ValueError('Job or renderer changed')
    snapshot(job,output)
    with closing(sqlite3.connect(output)) as db:
        rows=db.execute("SELECT uid,source_hash,revision,draft_sha256,breaks_json FROM tasks WHERE state='ready' ORDER BY uid").fetchall()
        for uid,sha,rev,old_hash,raw in rows:
            try:
                item=eligible(site,editorial,uid)
                if (item['source_hash'],item['revision'],item['draft_sha256'])!=(sha,rev,old_hash):
                    raise ValueError('input_changed')
                safe=filter_source_exact(item['source'],item['markdown'],json.loads(raw))
                revised,expressions=build_candidate(item['markdown'],safe)
                validate_render(item['markdown'],revised,expressions)
                db.execute("UPDATE tasks SET state=?,breaks_json=?,candidate_sha256=?,error=? WHERE uid=?",
                    ('ready' if expressions else 'no_change',json.dumps(safe,ensure_ascii=False),digest(revised),'revalidated',uid))
            except (ValueError,TypeError,KeyError):
                db.execute("UPDATE tasks SET state='invalid',breaks_json='',candidate_sha256='',error='revalidation_failed' WHERE uid=?",(uid,))
        db.commit()
        return {'states':dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')),'revalidated':len(rows),'new_model_calls':0}


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    if not jobs or len(jobs)>20: raise ValueError('Invalid job count')
    identity=renderer_sha256();records=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as receipt:
            if (receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                    or receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(identity,)]):
                raise ValueError('Job or renderer changed')
            rows=receipt.execute('''SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256,
                                     input_tokens,output_tokens FROM tasks WHERE state='ready' ORDER BY uid''').fetchall()
            for row in rows:
                if row[0]!='card' or not isinstance(row[1],str) or not ID.fullmatch(row[1]) or row[1] in seen:
                    raise ValueError('Invalid or duplicate candidate')
                seen.add(row[1]);records.append(row)
    items=[]
    for _,uid,sha,rev,old_hash,raw,new_hash,tin,tout in records:
        source=db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?',(uid,)).fetchone()
        if not source or source[1] is not None or not isinstance(source[0],str) or digest(source[0])!=sha:
            raise ValueError('Source changed: '+uid)
        old,kind,topic=_old(db,uid,rev,source[0])
        if digest(old[3])!=old_hash: raise ValueError('Draft changed: '+uid)
        try: proposal=json.loads(raw)
        except (ValueError,TypeError) as exc: raise ValueError('Invalid proposal: '+uid) from exc
        if filter_source_exact(source[0],old[3],proposal)!=proposal:
            raise ValueError('Expression not source exact: '+uid)
        revised,expressions=build_candidate(old[3],proposal)
        if not expressions or digest(revised)!=new_hash: raise ValueError('Candidate changed: '+uid)
        current=db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                              WHERE card_id=? ORDER BY revision DESC LIMIT 1''',(uid,)).fetchone()
        already=False
        if current==(rev,sha,source[0],old[2],old[3],'machine',old[5]): pass
        elif current and current[:6]==(rev+1,sha,source[0],old[2],revised,'machine'):
            try: provenance=json.loads(current[6])
            except (TypeError,ValueError) as exc: raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(provenance,dict) or provenance.get('kind')!=KIND
                    or provenance.get('previous_revision')!=rev or provenance.get('previous_kind')!=kind
                    or provenance.get('machine_topic')!=topic): raise ValueError('Current provenance changed: '+uid)
            already=True
        else: raise ValueError('Current draft changed: '+uid)
        items.append({'uid':uid,'source':source[0],'source_hash':sha,'revision':rev,'title':old[2],'old':old[3],
                      'new':revised,'old_provenance':old[5],'previous_kind':kind,'machine_topic':topic,
                      'proposal':raw,'expressions':expressions,'input_tokens':tin,'output_tokens':tout,'already':already})
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']]; remaining=list(b['observed_formulas'])
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning']
                    or b['rendered']!=a['rendered']+len(x['expressions'])): raise ValueError('Rendering changed: '+x['uid'])
            for expression in x['expressions']:
                if expression not in remaining: raise ValueError('Formula not rendered: '+x['uid'])
                remaining.remove(expression)
            if sorted(remaining)!=sorted(a['observed_formulas']): raise ValueError('Existing formulas changed: '+x['uid'])
    if renderer_sha256()!=identity: raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':items}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'title_hash':digest(x['title']),
         'old_hash':digest(x['old']),'old_provenance_hash':digest(x['old_provenance']),'new_hash':digest(x['new']),
         'proposal_hash':digest(x['proposal']),'expressions':len(x['expressions']),'input_tokens':x['input_tokens'],
         'output_tokens':x['output_tokens']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    return report_for(_read(site,editorial,jobs))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs)
    if report_for(initial)!=report or not initial['items']: raise ValueError('Preview inputs changed or no candidates')
    if all(x['already'] for x in initial['items']): return {'applied':0,'already_applied':len(initial['items'])}
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,jobs)
            if report_for(plan)!=report: raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:continue
                provenance=json.dumps({'kind':KIND,'model':MODEL,'prompt_version':VERSION,'previous_revision':x['revision'],
                    'previous_kind':x['previous_kind'],'machine_topic':x['machine_topic'],'proposal_hash':digest(x['proposal']),
                    'expressions':len(x['expressions']),'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],
                    'renderer_sha256':plan['renderer_sha256'],'math_review':'pending'},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,?,?,?,?,?,'machine',?)''',(x['uid'],x['revision']+1,x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('create','run','revalidate','preview','apply'))
    for name in ('site','editorial'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--job',type=Path,action='append',required=True)
    for name in ('audit','report','metadata','reviews','backup-dir','output'):parser.add_argument('--'+name,type=Path)
    parser.add_argument('--exclude-job',type=Path,action='append',default=[])
    parser.add_argument('--limit',type=int,default=50);parser.add_argument('--workers',type=int,default=3)
    args=parser.parse_args()
    if args.action in ('create','run','revalidate') and len(args.job)!=1:parser.error('Action requires one job')
    if args.action=='create':
        if not args.audit:parser.error('create requires --audit')
        result=create(args.site,args.editorial,args.audit,args.job[0],args.limit,tuple(args.exclude_job))
    elif args.action=='run':result=run(args.site,args.editorial,args.job[0],args.workers)
    elif args.action=='revalidate':
        if not args.output:parser.error('revalidate requires --output')
        result=revalidate(args.site,args.editorial,args.job[0],args.output)
    elif args.action=='preview':
        if not args.report:parser.error('preview requires --report')
        report=preview(args.site,args.editorial,args.job)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'expressions':sum(x['expressions'] for x in report['items'])}
    else:
        if not all((args.report,args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires report, metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
