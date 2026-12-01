"""Resolve one standard math-mode ensuremath form using verified upstream cards."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_card_external_titles_l188 import DATASET,URL,load_upstream
from scripts.research_format_pilot_l188 import _escaped,_math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER,digest,readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-card-ensuremath-l188-v1'
KIND='l188_standard_ensuremath_mathmode_v1'
SAFE=re.compile(r'\\ensuremath\{\\operatorname\{[A-Za-z]{1,20}\}\}')
TOKEN=re.compile(r'\\ensuremath(?![A-Za-z])')
TEXT_MODE=re.compile(r'\\(?:text|textrm|textsf|textnormal|mbox|operatorname)(?![A-Za-z])')


def normalize(source: str) -> tuple[str,int]:
    spans=_math_spans(source);all_tokens=[m for m in TOKEN.finditer(source) if not _escaped(source,m.start())]
    if not all_tokens:return source,0
    for match in all_tokens:
        enclosing=next(((a,b) for a,b in spans if a<match.start()<b),None)
        if not enclosing or not SAFE.match(source,match.start()):raise ValueError('unsafe_ensuremath_context')
        formula=source[enclosing[0]:enclosing[1]]
        stripped=SAFE.sub('SAFE',formula)
        if TOKEN.search(stripped) or TEXT_MODE.search(stripped):raise ValueError('possible_text_mode')
    result=source
    for m in reversed(all_tokens):result=result[:m.start()]+result[m.end():]
    return result,len(all_tokens)


def _prepare(db: sqlite3.Connection,upstream: Path,sha: str) -> dict:
    records=load_upstream(upstream,sha);identity=renderer_sha256();prepared=[];skipped=0
    rows=db.execute('''SELECT c.id,c.statement,c.source_id,c.source_url,c.label,c.paper_status
        FROM source.research_cards c WHERE c.canonical_uid IS NULL AND c.source_dataset=? AND instr(c.statement,?)>0 ORDER BY c.id''',
        (DATASET,r'\ensuremath')).fetchall()
    for uid,text,source_id,url,label,status in rows:
        if (not isinstance(text,str) or not isinstance(source_id,str) or not re.fullmatch(r'UM-[1-9][0-9]*',source_id)
                or url!=URL or label!='open_problem' or status!='external_open'
                or db.execute('SELECT 1 FROM card_editorial_history WHERE card_id=? LIMIT 1',(uid,)).fetchone()):
            skipped+=1;continue
        record=records.get(int(source_id[3:])) or {};title=record.get('title');body=record.get('statement')
        if (not isinstance(title,str) or not title.strip() or len(title)>180 or '\n' in title or '\r' in title
                or not isinstance(body,str) or not text.startswith(title+'. ')):
            skipped+=1;continue
        actual=text[len(title)+2:]
        if not (actual==body or actual==body.rstrip('.') or actual.strip()==body.strip()):skipped+=1;continue
        try:revised,count=normalize(actual)
        except ValueError:skipped+=1;continue
        if count:
            prepared.append({'uid':uid,'source':text,'source_hash':digest(text),'source_id':source_id,'title':title,
                             'new':MARKER+'\n## '+title+'\n\n'+revised+'\n','edits':count})
    safe=[]
    if prepared:
        before=render_many([(x['uid'],0,x['source']) for x in prepared])
        after=render_many([(x['uid'],1,x['new']) for x in prepared])
        for x in prepared:
            a,b=before[x['uid']],after[x['uid']]
            if (not a['fallbacks'] or b['fallbacks'] or b['warning'] or b['rendered']!=a['rendered']+a['fallbacks']
                    or [s.replace(r'\ensuremath','') for s in a['observed_formulas']]!=b['observed_formulas']):
                skipped+=1;continue
            x['before_fallbacks']=a['fallbacks'];safe.append(x)
    if renderer_sha256()!=identity:raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'upstream_sha256':sha,'examined':len(rows),'skipped':skipped,'items':safe}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'upstream_sha256':plan['upstream_sha256'],
        'examined':plan['examined'],'skipped':plan['skipped'],'items':[{'uid':x['uid'],'source_hash':x['source_hash'],
        'new_hash':digest(x['new']),'edits':x['edits'],'before_fallbacks':x['before_fallbacks']} for x in plan['items']]}


def _read(site: Path,editorial: Path,upstream: Path,sha: str) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,upstream,sha)


def _already(report: dict,site: Path,editorial: Path) -> bool:
    if report.get('format')!=FORMAT or report.get('renderer_sha256')!=renderer_sha256() or not report.get('items'):return False
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        for item in report['items']:
            row=db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.markdown,h.origin,h.provenance
                FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id) WHERE c.id=?''',(item['uid'],)).fetchone()
            if not row:return False
            try:provenance=json.loads(row[6])
            except (TypeError,ValueError):return False
            if (row[1] is not None or digest(row[0] or '')!=item['source_hash'] or row[2]!=1 or row[3]!=item['source_hash']
                    or digest(row[4])!=item['new_hash'] or row[5]!='machine' or provenance.get('kind')!=KIND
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
                provenance=json.dumps({'kind':KIND,'dataset':DATASET,'source_id':x['source_id'],
                    'upstream_sha256':sha,'edits':x['edits']},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,1,?,?,?,?,'machine',?)''',(x['uid'],x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':len(report['items']),'edits':sum(x['edits'] for x in report['items']),
            'resolved_fallbacks':sum(x['before_fallbacks'] for x in report['items'])}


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
        result={'examined':report['examined'],'ready':len(report['items']),'skipped':report['skipped'],
                'edits':sum(x['edits'] for x in report['items']),'fallbacks':sum(x['before_fallbacks'] for x in report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.upstream,args.upstream_sha256,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
