"""Repair source-exact field letters in one independently identified draft."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

UID='op-2026-000020'
SOURCE_SHA='74220da7328de1c7e9128e0ec86e788b16b60592b2330702158ccc473494e146'
DRAFT_SHA='02e4edde5302e86ddb4cf09e4d2e582ac3b51601c2086baef6a4daeb3831671f'
KIND='l188_source_field_letter_repair_v1'
FORMAT='l188-source-field-letter-repair-v1'
REPLACEMENTS={r'$\r$':r'$R$',r'$\c$':r'$C$',r'$\c^n$':r'$C^n$'}


def candidate(source: str, markdown: str) -> str:
    if (digest(source)!=SOURCE_SHA or digest(markdown)!=DRAFT_SHA
            or source.count('let K denote R or C')!=1 or source.count('subset of C^n')!=1
            or any(markdown.count(old)!=1 for old in REPLACEMENTS)):
        raise ValueError('Source or exact draft does not match')
    updated=markdown
    for old,new in REPLACEMENTS.items():updated=updated.replace(old,new)
    return updated


def _plan(source,db,reviews):
    source_row=source.execute('SELECT statement FROM problems WHERE problem_uid=?',(UID,)).fetchone()
    old=db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=1',(UID,)).fetchone()
    now=db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?',(UID,)).fetchone()
    if not source_row or not old or not now or old[0]!=digest(source_row[0] or '') or old[0]!=now[1] or now[2]!=old[0] or not now[6] or old[3]!='pending_review':
        raise ValueError('Source, status or history changed')
    try: previous=json.loads(old[4])
    except (ValueError,TypeError) as exc:raise ValueError('Invalid draft provenance') from exc
    if not isinstance(previous,dict) or previous.get('kind')!='machine_rewrite':raise ValueError('Draft is not the original machine revision')
    updated=candidate(source_row[0],old[2])
    provenance=json.dumps({'kind':KIND,'previous_revision':1,'source_sha256':SOURCE_SHA,'operation':'restore_original_field_letters'},sort_keys=True)
    if now==(1,old[0],old[0],old[1],old[2],'pending_review',1,old[4]):already=False
    elif now==(2,old[0],old[0],old[1],updated,'pending_review',1,provenance):already=True
    else:raise ValueError('Current draft changed')
    if not already and reviews.execute('SELECT 1 FROM research_reviews WHERE uid=? LIMIT 1',(UID,)).fetchone():raise ValueError('Human review exists')
    result=render_many([(UID,1,old[2]),(UID+':new',2,updated)]); before,after=result[UID],result[UID+':new']
    if before['fallbacks']!=3 or after['fallbacks']!=0 or after['warning'] or after['rendered']!=before['rendered']+3:
        raise ValueError('Renderer results changed')
    return {'uid':UID,'source_hash':old[0],'title':old[1],'markdown':updated,'provenance':provenance,'already':already,'audit':after}


def _report(plan):
    return {'format':FORMAT,'renderer_sha256':renderer_sha256(),'uid':UID,'source_sha256':plan['source_hash'],
            'old_sha256':DRAFT_SHA,'new_sha256':digest(plan['markdown']),'title_sha256':digest(plan['title'])}


def preview(site:Path,editorial:Path,reviews:Path)->dict:
    with closing(readonly(site)) as source,closing(readonly(editorial)) as db,closing(readonly(reviews)) as review_db:
        for connection in (source,db,review_db):connection.execute('BEGIN')
        return _report(_plan(source,db,review_db))


def apply(report:dict,site:Path,editorial:Path,metadata:Path,reviews:Path,backup_dir:Path)->dict:
    if preview(site,editorial,reviews)!=report:raise ValueError('Preview changed')
    backup(site,editorial,metadata,reviews,backup_dir)
    target=site.resolve(strict=True);lock=target.with_name('.'+target.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(readonly(site)) as source,closing(sqlite3.connect(editorial.resolve(strict=True).as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',));source.execute('BEGIN');db.execute('BEGIN IMMEDIATE')
            class Reviews:
                def execute(self,query,args):return db.execute(query.replace('FROM research_reviews','FROM reviews.research_reviews'),args)
            x=_plan(source,db,Reviews())
            if _report(x)!=report:raise ValueError('Inputs changed after backup')
            if not x['already']:
                db.execute('UPDATE editorial SET markdown=?,revision=2,provenance=? WHERE uid=?',(x['markdown'],x['provenance'],UID))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,2,?,?,?,'pending_review',?)",(UID,x['source_hash'],x['title'],x['markdown'],x['provenance']))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',(UID,2,a['rendered'],a['fallbacks'],int(a['warning'])))
                for model,notes,when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=1 AND verdict='needs_revision'",(UID,)).fetchall():
                    db.execute('INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,?,?,?)',(UID,2,x['source_hash'],'l188-carried:'+model,'needs_revision',f'沿用第 1 版的机器疑点（{when}）；本次只恢复原文字母。\n{notes}',json.dumps({'kind':'carried_forward','original_revision':1})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':int(not x['already']),'already_applied':int(x['already'])}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','reviews','report'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--metadata',type=Path);parser.add_argument('--backup-dir',type=Path);a=parser.parse_args()
    if a.action=='preview':
        result=preview(a.site,a.editorial,a.reviews)
        with a.report.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2)
    else:
        if not a.metadata or not a.backup_dir:parser.error('apply requires metadata and backup directory')
        result=apply(json.loads(a.report.read_text(encoding='utf-8')),a.site,a.editorial,a.metadata,a.reviews,a.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
