"""Wrap isolated standard Greek TeX commands outside math in existing card drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.research_card_draft_scan_l188 import FORMAT as SCAN_FORMAT
from scripts.research_format_pilot_l188 import _escaped, _math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

FORMAT='research-card-draft-isolated-greek-l188-v1'
KIND='l188_isolated_greek_math_v1'
TOPIC_FORMAT='research-card-topic-simple-math-l188-v1'
TOPIC_KIND='l188_topic_simple_math_v1'
EXISTING_FORMAT='research-card-existing-simple-math-l188-v1'
EXISTING_KIND='l188_existing_card_simple_math_v1'
EXISTING_KINDS={'l188_existing_machine_topic_label_v1','l188_raw_math_boundaries_v1',
                'l188_machine_card_paragraph_boundaries_v1','l188_external_exact_title_v1'}
COMMAND=re.compile(r'\\(?:alpha|beta|gamma|delta|epsilon|varepsilon|zeta|eta|theta|vartheta|iota|kappa|lambda|mu|nu|xi|pi|varpi|rho|varrho|sigma|varsigma|tau|upsilon|phi|varphi|chi|psi|omega|Gamma|Delta|Theta|Lambda|Xi|Pi|Sigma|Upsilon|Phi|Psi|Omega)(?![A-Za-z0-9_^{])')
LETTERS=r'A-Za-z\u0391-\u03a9\u03b1-\u03c9'
SIMPLE=re.compile(r'(?<![\w\\$^_])(['+LETTERS+r'][_^]['+LETTERS+r'0-9](?:\(['+LETTERS+r']\))?)(?![\w\\_^({])(?!\.\d)')
OPERATORS='=<>+*/^_\\-−×÷≤≥∈∉∩∪⊂⊆|↦→←'
ADJACENT_VARIABLE=r'['+LETTERS+r'](?:[_^]['+LETTERS+r'0-9])?'


def delimit_isolated(markdown: str) -> tuple[str,list[str]]:
    if not markdown.startswith(MARKER+'\n## ') or '\n\n' not in markdown:raise ValueError('unsupported_draft')
    body_start=markdown.index('\n\n')+2
    spans=_math_spans(markdown);matches=[]
    for match in COMMAND.finditer(markdown):
        start,end=match.span()
        if (start<body_start or _escaped(markdown,start) or any(a<=start<b for a,b in spans)
                or start and (markdown[start-1].isalnum() or markdown[start-1] in '_^\\$')):
            continue
        matches.append(match)
    revised=markdown
    for m in reversed(matches):revised=revised[:m.start()]+'$'+m.group()+'$'+revised[m.end():]
    return revised,[m.group() for m in matches]


def delimit_topic_simple(markdown: str) -> tuple[str,list[str]]:
    """Wrap standalone one-letter subscripts/superscripts, leaving all source bytes intact."""
    if not markdown.startswith(MARKER+'\n## ') or '\n\n' not in markdown:
        raise ValueError('unsupported_draft')
    body_start=markdown.index('\n\n')+2
    spans=_math_spans(markdown)
    body=markdown[body_start:]
    if '://' in body or re.search(r'<[A-Za-z!/][^>]*>',body):
        raise ValueError('link_or_markup')
    outside=''.join(ch if not any(a<=i<b for a,b in spans) else ' ' for i,ch in enumerate(body,body_start))
    if '{' in outside or '}' in outside:
        raise ValueError('unmarked_braces')
    depths={};stack=[]
    for position,char in enumerate(outside,body_start):
        depths[position]=len(stack)
        if char in '([':stack.append(char)
        elif char in ')]' and stack and (stack[-1],char) in (('(',')'),('[',']')):stack.pop()
    matches=[]
    for match in SIMPLE.finditer(markdown):
        start,end=match.span()
        if start<body_start or depths.get(start,0) or any(a<=start<b for a,b in spans):continue
        before=markdown[body_start:start].rstrip();left=before[-1:];rest=markdown[end:].lstrip();right=rest[:1]
        if ((left and left in OPERATORS) or (right and right in OPERATORS)
                or re.match(r'[)\]]\s*[_^]',rest)
                or re.search(r'(?:^|[^\w])(?:'+ADJACENT_VARIABLE+r'|epsilon|kappa)\s*$',before)
                or re.match(ADJACENT_VARIABLE+r'(?=\s|[,.;:)]|$)',rest)):
            continue
        matches.append(match)
    revised=markdown
    for match in reversed(matches):
        revised=revised[:match.start()]+'$'+match.group()+'$'+revised[match.end():]
    return revised,[match.group() for match in matches]


def _prepare(db: sqlite3.Connection,audit: Path,profile: str = 'greek') -> dict:
    if profile not in ('greek','topic-simple','existing-simple'):raise ValueError('Unknown math profile')
    identity=renderer_sha256()
    with closing(readonly(audit)) as scan:
        if scan.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()!=[(SCAN_FORMAT,identity)]:
            raise ValueError('Audit or renderer changed')
        bare=1 if profile=='greek' else 0
        rows=scan.execute('''SELECT card_id,source_hash,revision,content_hash FROM card_draft_scan
            WHERE kind='draft' AND syntax_flag=0 AND bare_macro_flag=? AND fallbacks=0 AND warning=0 ORDER BY card_id''',(bare,)).fetchall()
    candidates=[];skipped=0
    for uid,source_hash,revision,content_hash in rows:
        source=db.execute('SELECT statement,canonical_uid FROM source.research_cards WHERE id=?',(uid,)).fetchone()
        draft=db.execute('''SELECT revision,source_hash,title,markdown,origin,provenance,source_text FROM card_editorial_history
            WHERE card_id=? ORDER BY revision DESC LIMIT 1''',(uid,)).fetchone()
        manual=db.execute("SELECT 1 FROM card_editorial_history WHERE card_id=? AND origin='manual' LIMIT 1",(uid,)).fetchone()
        if (not source or source[1] is not None or digest(source[0] or '')!=source_hash or not draft or manual
                or draft[0]!=revision or draft[1]!=source_hash or digest(draft[3])!=content_hash or draft[4]!='machine'):
            skipped+=1;continue
        if profile=='topic-simple':
            try:kind=json.loads(draft[5]).get('kind')
            except (TypeError,ValueError,AttributeError):continue
            if (kind!='l188_machine_topic_label_v1' or revision!=1 or
                    draft[3]!=MARKER+'\n## '+draft[2]+'\n\n'+(source[0] or '')):continue
        if profile=='existing-simple':
            try:kind=json.loads(draft[5]).get('kind')
            except (TypeError,ValueError,AttributeError):continue
            if (kind not in EXISTING_KINDS or draft[6]!=(source[0] or '')
                    or not draft[3].startswith(MARKER+'\n## '+draft[2]+'\n\n')):continue
        try:revised,added=(delimit_topic_simple(draft[3]) if profile in ('topic-simple','existing-simple') else delimit_isolated(draft[3]))
        except ValueError:skipped+=1;continue
        if profile=='existing-simple' and any((source[0] or '').count(value)<added.count(value) for value in set(added)):
            skipped+=1;continue
        if added:candidates.append({'uid':uid,'source':source[0] or '','source_hash':source_hash,'revision':revision,
                                   'title':draft[2],'old':draft[3],'new':revised,'added':added,
                                   'previous_kind':kind if profile=='existing-simple' else '',
                                   'old_provenance':draft[5]})
    safe=[]
    if candidates:
        before=render_many([(x['uid'],x['revision'],x['old']) for x in candidates])
        after=render_many([(x['uid'],x['revision']+1,x['new']) for x in candidates])
        for x in candidates:
            a,b=before[x['uid']],after[x['uid']];observed=list(b['observed_formulas'])
            if a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or b['rendered']!=a['rendered']+len(x['added']):
                skipped+=1;continue
            try:
                for formula in x['added']:observed.remove(formula)
            except ValueError:
                skipped+=1;continue
            if sorted(observed)!=sorted(a['observed_formulas']):skipped+=1;continue
            safe.append(x)
    if renderer_sha256()!=identity:raise ValueError('Renderer changed')
    result_format=TOPIC_FORMAT if profile=='topic-simple' else EXISTING_FORMAT if profile=='existing-simple' else FORMAT
    return {'format':result_format,'renderer_sha256':identity,'examined':len(rows),'skipped':skipped,'items':safe}


def report_for(plan: dict) -> dict:
    return {'format':plan['format'],'renderer_sha256':plan['renderer_sha256'],'examined':plan['examined'],'skipped':plan['skipped'],
        'items':[{'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old']),
                  'new_hash':digest(x['new']),'edits':len(x['added']),
                  **({'title_hash':digest(x['title']),'previous_kind':x['previous_kind'],
                      'old_provenance_hash':digest(x['old_provenance'])} if plan['format']==EXISTING_FORMAT else {})}
                 for x in plan['items']]}


def _read(site: Path,editorial: Path,audit: Path,profile: str = 'greek') -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        return _prepare(db,audit,profile)


def _already(report: dict,site: Path,editorial: Path) -> bool:
    if report.get('format') not in (FORMAT,TOPIC_FORMAT,EXISTING_FORMAT) or report.get('renderer_sha256')!=renderer_sha256() or not report.get('items'):return False
    kind=TOPIC_KIND if report['format']==TOPIC_FORMAT else EXISTING_KIND if report['format']==EXISTING_FORMAT else KIND
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',));db.execute('BEGIN')
        for item in report['items']:
            row=db.execute('''SELECT c.statement,c.canonical_uid,h.revision,h.source_hash,h.markdown,h.origin,h.provenance,old.markdown,
                                     h.title,old.title,old.provenance
                FROM source.research_cards c JOIN card_editorial_history h ON h.card_id=c.id
                AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=c.id)
                JOIN card_editorial_history old ON old.card_id=c.id AND old.revision=? WHERE c.id=?''',(item['revision'],item['uid'])).fetchone()
            if not row:return False
            try:provenance=json.loads(row[6])
            except (TypeError,ValueError):return False
            if (row[1] is not None or digest(row[0] or '')!=item['source_hash'] or row[2]!=item['revision']+1
                    or row[3]!=item['source_hash'] or digest(row[4])!=item['new_hash'] or row[5]!='machine'
                    or digest(row[7])!=item['old_hash'] or provenance.get('kind')!=kind):return False
            if report['format']==EXISTING_FORMAT and (digest(row[8])!=item.get('title_hash') or row[9]!=row[8]
                    or digest(row[10])!=item.get('old_provenance_hash')
                    or provenance.get('previous_kind')!=item.get('previous_kind')):return False
    return True


def apply(report: dict,site: Path,editorial: Path,audit: Path,metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    if report.get('format') not in (FORMAT,TOPIC_FORMAT,EXISTING_FORMAT):raise ValueError('Invalid report format')
    profile='topic-simple' if report['format']==TOPIC_FORMAT else 'existing-simple' if report['format']==EXISTING_FORMAT else 'greek'
    if _already(report,site,editorial):return {'applied':0,'already_applied':len(report['items'])}
    if report_for(_read(site,editorial,audit,profile))!=report:raise ValueError('Preview inputs changed')
    backup(site,editorial,metadata,reviews,backup_dir)
    site,editorial=site.resolve(strict=True),editorial.resolve(strict=True)
    lock=site.with_name('.'+site.name+'.l188-refresh.lock');token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',));db.execute('BEGIN IMMEDIATE')
            plan=_prepare(db,audit,profile)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                provenance=json.dumps({'kind':TOPIC_KIND if profile=='topic-simple' else EXISTING_KIND if profile=='existing-simple' else KIND,
                                       'previous_kind':x['previous_kind'],'previous_revision':x['revision'],'edits':len(x['added']),
                                       'renderer_sha256':plan['renderer_sha256']},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                    VALUES(?,?,?,?,?,?,'machine',?)''',(x['uid'],x['revision']+1,x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':len(report['items']),'edits':sum(x['edits'] for x in report['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    parser.add_argument('--profile',choices=('greek','topic-simple','existing-simple'),default='greek')
    for name in ('site','editorial','audit','report'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        report=report_for(_read(args.site,args.editorial,args.audit,args.profile))
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        result={'examined':report['examined'],'ready':len(report['items']),'edits':sum(x['edits'] for x in report['items']),'skipped':report['skipped']}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup-dir')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.audit,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result))


if __name__=='__main__':main()
