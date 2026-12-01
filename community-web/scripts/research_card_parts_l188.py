"""Preserve explicit source subproblem labels as separate reading paragraphs."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_format_pilot_l188 import _math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

KIND = 'l188_explicit_subproblem_paragraphs_v1'
FORMAT = 'research-card-parts-l188-v1'


def separate_parts(markdown: str) -> str:
    if not markdown.startswith(MARKER+'\n## ') or '\n\n' not in markdown:
        raise ValueError('unsupported_draft')
    spans = _math_spans(markdown)
    matches = list(re.finditer(r'(?m)^\(([a-z])\)[ \t]+', markdown))
    if len(matches) < 2 or [m.group(1) for m in matches] != list('abcdefghijklmnopqrstuvwxyz'[:len(matches)]):
        return markdown
    positions=[]
    for match in matches:
        pos=match.start()
        if any(start <= pos < end for start,end in spans):
            raise ValueError('label_in_formula')
        if pos and markdown[pos-1]=='\n' and (pos < 2 or markdown[pos-2]!='\n'):
            positions.append(pos)
    revised=markdown
    for pos in reversed(positions):
        revised=revised[:pos]+'\n'+revised[pos:]
    return revised


def _prepare(db: sqlite3.Connection) -> dict:
    identity=renderer_sha256()
    rows=db.execute('''SELECT c.id,c.statement,h.revision,h.source_hash,h.title,h.markdown,h.origin
        FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
        AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
        WHERE c.canonical_uid IS NULL AND h.origin='machine'
        AND NOT EXISTS(SELECT 1 FROM card_editorial_history m WHERE m.card_id=c.id AND m.origin='manual')
        ORDER BY c.id''').fetchall()
    candidates=[]
    for uid,source,revision,source_hash,title,markdown,origin in rows:
        if not isinstance(source,str) or source_hash!=digest(source) or not isinstance(markdown,str):
            continue
        try:
            revised=separate_parts(markdown)
        except ValueError:
            continue
        if revised!=markdown:
            candidates.append({'uid':uid,'revision':revision,'source_hash':source_hash,'title':title,
                               'old':markdown,'new':revised,'source':source})
    safe=[]
    for start in range(0,len(candidates),100):
        batch=candidates[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for item in batch:
            a,b=before[item['uid']],after[item['uid']]
            if (not a['fallbacks'] and not a['warning'] and not b['fallbacks'] and not b['warning']
                    and a['rendered']==b['rendered'] and a['observed_formulas']==b['observed_formulas']):
                safe.append(item)
    if identity!=renderer_sha256():
        raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'candidates':safe}


def report_for(plan: dict) -> dict:
    return {'format':plan['format'],'renderer_sha256':plan['renderer_sha256'],
            'items':[{'uid':x['uid'],'revision':x['revision'],'source_hash':x['source_hash'],
                      'old_hash':digest(x['old']),'new_hash':digest(x['new'])} for x in plan['candidates']]}


def preview(site: Path, editorial: Path) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return report_for(_prepare(db))


def _already_applied(report: dict, site: Path, editorial: Path) -> bool:
    if report.get('format') != FORMAT or report.get('renderer_sha256') != renderer_sha256() or not report.get('items'):
        return False
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        for item in report['items']:
            row=db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.markdown,h.origin,h.provenance,
                old.markdown FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
                JOIN card_editorial_history old ON old.card_id=c.id AND old.revision=? WHERE c.id=?''',
                (item['revision'],item['uid'])).fetchone()
            if not row:
                return False
            try:
                provenance=json.loads(row[6])
            except (ValueError,TypeError):
                return False
            if (row[1] is not None or digest(row[0] or '')!=item['source_hash'] or row[2]!=item['revision']+1
                    or row[3]!=item['source_hash'] or digest(row[4])!=item['new_hash'] or row[5]!='machine'
                    or digest(row[7])!=item['old_hash'] or provenance.get('kind')!=KIND
                    or provenance.get('previous_revision')!=item['revision']):
                return False
    return True


def apply(report: dict, site: Path, editorial: Path, metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    if _already_applied(report,site,editorial):
        return {'applied':0,'already_applied':len(report['items'])}
    if preview(site,editorial)!=report:
        raise ValueError('Input changed since preview')
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock')
    token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:
            stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db)
            if report_for(plan)!=report:
                raise ValueError('Input changed after backup')
            for item in plan['candidates']:
                provenance=json.dumps({'kind':KIND,'previous_revision':item['revision'],
                                       'renderer_sha256':plan['renderer_sha256']},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,?,?,?,?,?,'machine',?)''',(item['uid'],item['revision']+1,item['source_hash'],item['source'],
                    item['title'],item['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:
            lock.unlink()
    return {'applied':len(report['items']),'backup_dir':str(backup_dir)}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','report'):
        parser.add_argument('--'+name,type=Path,required=True)
    for name in ('metadata','reviews','backup-dir'):
        parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        report=preview(args.site,args.editorial)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(report,stream,ensure_ascii=False,indent=2)
        result={'ready':len(report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):
            parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':
    main()
