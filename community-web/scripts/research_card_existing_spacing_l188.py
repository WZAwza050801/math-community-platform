"""Repair unambiguous inner delimiter spaces in source-bound existing card drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.research_card_external_titles_l188 import DATASET, URL, KIND as TITLE_KIND, load_upstream
from scripts.research_format_pilot_l188 import _escaped
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-existing-card-spacing-l188-v1'
KIND='l188_existing_card_spacing_v1'


def normalize_body(body: str) -> tuple[str,list[str],int]:
    if any(x in body for x in ('$$','`',r'\(',r'\[')) or re.search(r'[\x00-\x09\x0b-\x1f\x7f]',body):
        raise ValueError('mixed_delimiters_or_control')
    positions=[m.start() for m in re.finditer(r'\$',body) if not _escaped(body,m.start())]
    if len(positions)%2 or len(positions)>300:raise ValueError('unbalanced_dollars')
    parts=[];cursor=0;added=[];count=0
    for start,end in zip(positions[::2],positions[1::2]):
        raw=body[start+1:end];trimmed=raw.strip(' ')
        if not trimmed or '\n' in trimmed:raise ValueError('empty_or_multiline_math')
        if raw!=trimmed:
            plain=re.sub(r'\\[A-Za-z]+','',trimmed)
            if (not re.search(r'\\[A-Za-z]+|[_^=<>]',trimmed)
                    or re.search(r'(?<![A-Za-z])[A-Za-z]{4,}(?![A-Za-z])',plain)
                    or re.search(r'(?<![A-Za-z])(?:and|the|for|is|of|in|mod)(?![A-Za-z])',plain)):
                raise ValueError('ambiguous_spaced_expression')
            added.append(trimmed);count+=1
        parts.extend((body[cursor:start],'$',trimmed,'$'));cursor=end+1
    parts.append(body[cursor:])
    if not count:return body,[],0
    return ''.join(parts),added,count


def _prepare(db: sqlite3.Connection,upstream: Path,upstream_sha: str) -> dict:
    source_by_id=load_upstream(upstream,upstream_sha);identity=renderer_sha256();skipped=Counter();provisional=[]
    rows=db.execute('''SELECT c.id,c.statement,c.source_id,c.source_url,c.label,c.paper_status,h.revision,h.source_hash,
        h.title,h.markdown,h.origin,h.provenance FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
        AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
        WHERE c.canonical_uid IS NULL AND c.source_dataset=? AND h.origin='machine' ORDER BY c.id''',(DATASET,)).fetchall()
    for uid,text,source_id,url,label,status,revision,source_hash,title,markdown,origin,provenance in rows:
        try:kind=json.loads(provenance).get('kind')
        except (ValueError,TypeError,AttributeError):continue
        if kind!=TITLE_KIND or revision!=1:continue
        if (not isinstance(text,str) or not isinstance(source_id,str) or not re.fullmatch(r'UM-[1-9][0-9]*',source_id)
                or url!=URL or label!='open_problem' or status!='external_open' or digest(text)!=source_hash):
            skipped['source_mismatch']+=1;continue
        record=source_by_id.get(int(source_id[3:])) or {};upstream_title=record.get('title');upstream_body=record.get('statement')
        if (not isinstance(title,str) or title!=upstream_title or not isinstance(upstream_body,str)
                or not text.startswith(title+'. ') or not isinstance(markdown,str)):
            skipped['upstream_mismatch']+=1;continue
        body=text[len(title)+2:];prefix=MARKER+'\n## '+title+'\n\n'
        if (markdown!=prefix+body+'\n' or not (body==upstream_body or body==upstream_body.rstrip('.')
                or body.strip()==upstream_body.strip())):
            skipped['draft_or_upstream_mismatch']+=1;continue
        try:revised,added,count=normalize_body(body)
        except ValueError:
            skipped['ambiguous_math']+=1;continue
        if count:
            provisional.append({'uid':uid,'source':text,'source_hash':source_hash,'source_id':source_id,'revision':revision,
                'title':title,'old':markdown,'new':prefix+revised+'\n','added':added,'edits':count})
    safe=[]
    for start in range(0,len(provisional),100):
        batch=provisional[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']];observed=list(b['observed_formulas'])
            if a['fallbacks'] or b['fallbacks'] or b['warning'] or b['rendered']!=a['rendered']+x['edits']:
                skipped['render_mismatch']+=1;continue
            try:
                for formula in x['added']:observed.remove(formula)
            except ValueError:
                skipped['render_mismatch']+=1;continue
            if sorted(observed)!=sorted(a['observed_formulas']):skipped['render_mismatch']+=1;continue
            safe.append(x)
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'upstream_sha256':upstream_sha,'skipped':dict(skipped),'items':safe}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'upstream_sha256':plan['upstream_sha256'],
        'skipped':plan['skipped'],'items':[{'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],
        'old_hash':digest(x['old']),'new_hash':digest(x['new']),'edits':x['edits']} for x in plan['items']]}


def _read(site: Path,editorial: Path,upstream: Path,sha: str) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,upstream,sha)


def _already(report: dict,site: Path,editorial: Path) -> bool:
    if report.get('format')!=FORMAT or report.get('renderer_sha256')!=renderer_sha256() or not report.get('items'):return False
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        for item in report['items']:
            row=db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.markdown,h.origin,h.provenance,old.markdown
                FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
                JOIN card_editorial_history old ON old.card_id=c.id AND old.revision=? WHERE c.id=?''',(item['revision'],item['uid'])).fetchone()
            if not row:return False
            try:provenance=json.loads(row[6])
            except (TypeError,ValueError):return False
            if (row[1] is not None or digest(row[0] or '')!=item['source_hash'] or row[2]!=item['revision']+1
                    or row[3]!=item['source_hash'] or digest(row[4])!=item['new_hash'] or row[5]!='machine'
                    or digest(row[7])!=item['old_hash'] or provenance.get('kind')!=KIND
                    or provenance.get('upstream_sha256')!=report['upstream_sha256']):return False
    return True


def apply(report: dict,site: Path,editorial: Path,upstream: Path,sha: str,metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    if report.get('upstream_sha256')!=sha:raise ValueError('Upstream mismatch')
    load_upstream(upstream,sha)
    if _already(report,site,editorial):return {'applied':0,'already_applied':len(report['items'])}
    if report_for(_read(site,editorial,upstream,sha))!=report:raise ValueError('Preview inputs changed')
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,upstream,sha)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                provenance=json.dumps({'kind':KIND,'previous_revision':x['revision'],'dataset':DATASET,
                    'source_id':x['source_id'],'upstream_sha256':sha,'edits':x['edits']},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,?,?,?,?,?,'machine',?)''',(x['uid'],x['revision']+1,x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':len(report['items']),'edits':sum(x['edits'] for x in report['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','upstream','report'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--upstream-sha256',required=True)
    for name in ('metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        report=report_for(_read(args.site,args.editorial,args.upstream,args.upstream_sha256))
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'edits':sum(x['edits'] for x in report['items']),'skipped':report['skipped']}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.upstream,args.upstream_sha256,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
