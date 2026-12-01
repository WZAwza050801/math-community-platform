"""Apply source-exact, model-proposed math delimiters as unreviewed card drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_format_pilot_l188 import MODEL
from scripts.research_raw_math_pilot_l188 import add_delimiters, ASCII_PROMPT_VERSION, PROMPT_VERSION
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-raw-math-candidates-l188-v1'
KIND='l188_raw_math_boundaries_v1'


def _prepare(db: sqlite3.Connection, job: Path) -> dict:
    identity=renderer_sha256()
    with closing(readonly(job)) as receipts:
        if receipts.execute('SELECT model,renderer_sha256 FROM manifest').fetchall()!=[(MODEL,identity)]:
            raise ValueError('Job or renderer changed')
        rows=receipts.execute("SELECT uid,source_hash,proposal,candidate_hash,input_tokens,output_tokens FROM tasks WHERE state='ready' ORDER BY uid").fetchall()
        has_prompt=receipts.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='prompt_manifest'").fetchone()
        prompt_version=receipts.execute('SELECT version FROM prompt_manifest').fetchone()[0] if has_prompt else 'l188-raw-math-string-v1'
        if prompt_version not in ('l188-raw-math-string-v1',PROMPT_VERSION,ASCII_PROMPT_VERSION):raise ValueError('Unknown prompt version')
    prepared=[]
    for uid,source_hash,proposal,candidate_hash,input_tokens,output_tokens in rows:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',uid):raise ValueError('Invalid uid')
        source=db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?',(uid,)).fetchone()
        old=db.execute('SELECT 1 FROM card_editorial_history WHERE card_id=? LIMIT 1',(uid,)).fetchone()
        if not source or source[1] is not None or old or digest(source[0] or '')!=source_hash:
            raise ValueError('Source or existing draft changed: '+uid)
        text=source[0] or ''
        if re.search(r'(?m)^#{2,3} ',text) or text.startswith(MARKER):raise ValueError('Ambiguous source structure: '+uid)
        revised,expressions=add_delimiters(text,json.loads(proposal),prompt_version==ASCII_PROMPT_VERSION)
        if not expressions or digest(revised)!=candidate_hash:raise ValueError('Candidate changed: '+uid)
        markdown=MARKER+'\n## '+uid+'\n\n'+revised
        prepared.append({'uid':uid,'source':text,'source_hash':source_hash,'title':uid,'markdown':markdown,
                         'proposal':proposal,'revised':revised,'expressions':expressions,
                         'input_tokens':input_tokens,'output_tokens':output_tokens,'prompt_version':prompt_version})
    if prepared:
        before=render_many([(x['uid'],0,x['source']) for x in prepared])
        after=render_many([(x['uid'],1,x['markdown']) for x in prepared])
        for x in prepared:
            a,b=before[x['uid']],after[x['uid']]
            observed=list(b['observed_formulas'])
            if a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or b['rendered']!=a['rendered']+len(x['expressions']):
                raise ValueError('Render check failed: '+x['uid'])
            for formula in a['observed_formulas']:
                if formula not in observed:raise ValueError('Existing formula changed: '+x['uid'])
                observed.remove(formula)
            if sorted(observed)!=sorted(x['expressions']):raise ValueError('Unexpected math: '+x['uid'])
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'items':prepared}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'draft_hash':digest(x['markdown']),
         'proposal_hash':digest(x['proposal']),'prompt_version':x['prompt_version'],
         'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens']} for x in plan['items']]}


def preview(site: Path,editorial: Path,job: Path) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return report_for(_prepare(db,job))


def _already(report: dict,site: Path,editorial: Path) -> bool:
    if report.get('format')!=FORMAT or report.get('renderer_sha256')!=renderer_sha256() or not report.get('items'):return False
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        for item in report['items']:
            row=db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.markdown,h.origin,h.provenance
                FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id) WHERE c.id=?''',(item['uid'],)).fetchone()
            if not row:return False
            try:provenance=json.loads(row[6])
            except (TypeError,ValueError):return False
            if (row[1] is not None or digest(row[0] or '')!=item['source_hash'] or row[2]!=1 or row[3]!=item['source_hash']
                    or digest(row[4])!=item['draft_hash'] or row[5]!='machine' or provenance.get('kind')!=KIND
                    or provenance.get('proposal_hash')!=item['proposal_hash']):return False
    return True


def apply(report: dict,site: Path,editorial: Path,job: Path,metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    if _already(report,site,editorial):return {'applied':0,'already_applied':len(report['items'])}
    if preview(site,editorial,job)!=report:raise ValueError('Inputs changed since preview')
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,job)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                provenance=json.dumps({'kind':KIND,'model':MODEL,'proposal_hash':digest(x['proposal']),
                    'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],'prompt_version':x['prompt_version'],
                    'renderer_sha256':plan['renderer_sha256']},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,1,?,?,?,?, 'machine',?)''',(x['uid'],x['source_hash'],x['source'],x['title'],x['markdown'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':len(report['items']),'backup_dir':str(backup_dir)}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','job','report'):parser.add_argument('--'+name,type=Path,required=True)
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
