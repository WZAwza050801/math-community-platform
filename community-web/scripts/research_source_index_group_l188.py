"""Group multi-digit subscripts in source-exact machine formulas, with receipt evidence."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_canonical_math_pilot_l188 import build_candidate
from scripts.research_damaged_source_reformat_l188 import OLD_KINDS,KIND as SOURCE_KIND
from scripts.research_format_pilot_l188 import MODEL
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER,digest,readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-source-index-group-l188-v1'
REPAIR='l188_multidigit_subscript_group_v1'
VERSION='l188-review-source-exact-math-v1'
INDEX=re.compile(r'_([0-9]{2,})(?![0-9]|\.[0-9])')
ID=re.compile(r'[A-Za-z0-9_-]{1,100}\Z')


def group(expression: str) -> str:
    return INDEX.sub(lambda m:'_{'+m.group(1)+'}',expression)


def _kind(raw: str) -> str | None:
    try:
        value=json.loads(raw)
        return value.get('kind') if isinstance(value,dict) else None
    except (TypeError,ValueError):return None


def _prepare(db: sqlite3.Connection,jobs: list[Path]) -> dict:
    if not jobs or len(jobs)>20:raise ValueError('Invalid job count')
    identity=renderer_sha256();rows=[];seen=set()
    for job in jobs:
        with closing(readonly(job)) as receipt:
            if (receipt.execute('SELECT model,prompt_version FROM manifest').fetchall()!=[(MODEL,VERSION)]
                    or receipt.execute('SELECT sha256 FROM renderer_manifest').fetchall()!=[(identity,)]):raise ValueError('Receipt changed')
            for kind,uid,sha,revision,old_hash,raw,new_hash in receipt.execute("SELECT kind,uid,source_hash,revision,draft_sha256,breaks_json,candidate_sha256 FROM tasks WHERE state='ready' ORDER BY uid"):
                proposal=json.loads(raw)
                if not any(INDEX.search(x['text']) for x in proposal['math']):continue
                if kind!='canonical' or not isinstance(uid,str) or not ID.fullmatch(uid) or uid in seen:raise ValueError('Invalid candidate')
                seen.add(uid);rows.append((uid,sha,revision,old_hash,raw,new_hash,proposal))
    items=[]
    for uid,sha,revision,old_hash,raw,new_hash,proposal in rows:
        source=db.execute('SELECT statement FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
        previous=db.execute('SELECT source_hash,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?',(uid,revision)).fetchone()
        old=db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?',(uid,revision+1)).fetchone()
        current=db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?',(uid,)).fetchone()
        histories=db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?',(uid,)).fetchall()
        if (not source or not isinstance(source[0],str) or digest(source[0])!=sha or not previous or not old or not current or not histories
                or any(status!='pending_review' or _kind(provenance) not in OLD_KINDS|{SOURCE_KIND} for status,provenance in histories)
                or previous[0]!=sha or digest(previous[1])!=old_hash or previous[2]!='pending_review' or _kind(previous[3]) not in OLD_KINDS
                or old[0]!=sha or old[3]!='pending_review' or _kind(old[4])!=SOURCE_KIND
                or current[1]!=sha or current[2]!=sha or current[5]!='pending_review' or not current[6]):raise ValueError('Source or history changed: '+uid)
        provenance=json.loads(old[4]);origin=provenance.get('title_origin')
        if origin not in ('source','machine') or provenance.get('previous_revision')!=revision or provenance.get('proposal_hash')!=digest(raw):
            raise ValueError('Source draft provenance changed: '+uid)
        base=MARKER+'\n## '+old[1]+'\n\n'+source[0]
        original,_=build_candidate(base,proposal)
        if digest(original)!=new_hash or original!=old[2]:raise ValueError('Original candidate changed: '+uid)
        positions=[]
        for entry in proposal['math']:
            text,context=entry['text'],entry['context']
            position=base.index(context)+context.index(text)
            positions.append((position,position+len(text),text))
        revised=base
        for start,end,text in reversed(positions):revised=revised[:start]+'$'+group(text)+'$'+revised[end:]
        count=sum(len(INDEX.findall(text)) for _,_,text in positions)
        if not count or revised==old[2]:raise ValueError('No repair: '+uid)
        already=False
        if current==(revision+1,sha,sha,old[1],old[2],'pending_review',1,old[4]):pass
        elif current[0]==revision+2 and current[3]==old[1] and current[4]==revised:
            try:p=json.loads(current[7])
            except (TypeError,ValueError) as exc:raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(p,dict) or p.get('kind')!=SOURCE_KIND or p.get('notation_repair')!=REPAIR
                    or p.get('previous_revision')!=revision+1 or p.get('original_proposal_hash')!=digest(raw)
                    or p.get('title_origin')!=origin):raise ValueError('Current provenance changed: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        items.append({'uid':uid,'source_hash':sha,'revision':revision+1,'old':old,'new':revised,'raw':raw,
                      'count':count,'origin':origin,'already':already})
    if items:
        before=render_many([(x['uid'],x['revision'],x['old'][2]) for x in items])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in items])
        for x in items:
            a,b=before[x['uid']],after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or a['rendered']!=b['rendered']
                    or len(a['observed_formulas'])!=len(b['observed_formulas'])):raise ValueError('Rendering changed: '+x['uid'])
            changes=0
            for old_formula,new_formula in zip(a['observed_formulas'],b['observed_formulas']):
                if old_formula!=new_formula:
                    if group(old_formula)!=new_formula:raise ValueError('Unexpected formula change: '+x['uid'])
                    changes+=len(INDEX.findall(old_formula))
            if changes!=x['count']:raise ValueError('Missing formula repair: '+x['uid'])
            x['audit']=b
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':items}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old'][2]),
         'old_title_hash':digest(x['old'][1]),'old_provenance_hash':digest(x['old'][4]),'new_hash':digest(x['new']),
         'proposal_hash':digest(x['raw']),'groups':x['count']} for x in plan['items']]}


def _read(site: Path,editorial: Path,jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,jobs)


def preview(site: Path,editorial: Path,jobs: list[Path]) -> dict:return report_for(_read(site,editorial,jobs))


def apply(report: dict,site: Path,editorial: Path,jobs: list[Path],metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    initial=_read(site,editorial,jobs)
    if report_for(initial)!=report or not initial['items']:raise ValueError('Preview changed or no candidates')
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
                rev=x['revision']+1
                provenance=json.dumps({'kind':SOURCE_KIND,'notation_repair':REPAIR,'previous_revision':x['revision'],
                    'original_proposal_hash':digest(x['raw']),'title_origin':x['origin'],'groups':x['count'],'math_review':'pending'},sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',(x['new'],rev,provenance,x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (x['uid'],rev,x['source_hash'],x['old'][1],x['new'],provenance))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                                        (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                for model,notes,when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(x['uid'],x['revision'])).fetchall():
                    note=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版仅调整数字下标分组，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)",
                               (x['uid'],rev,x['source_hash'],'l188-carried:'+model,note,json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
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
        with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'groups':sum(x['groups'] for x in report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
