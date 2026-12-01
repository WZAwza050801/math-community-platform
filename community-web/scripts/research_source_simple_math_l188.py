"""Add delimiters to isolated source-exact single-character math notation."""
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

from scripts.research_card_draft_math_l188 import SIMPLE,OPERATORS,ADJACENT_VARIABLE
from scripts.research_damaged_source_reformat_l188 import OLD_KINDS,KIND as SOURCE_KIND
from scripts.research_source_paragraphs_l188 import KIND as PARAGRAPH_KIND
from scripts.research_review_source_baseline_l188 import KIND as BASE_KIND, PARAGRAPH_KIND as BASE_PARAGRAPH_KIND
from scripts.research_format_pilot_l188 import _math_spans
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER,digest,readonly
from site_app.research_aux_math_l188 import renderer_sha256,has_damaging_control,has_suspected_tex_tab
from site_app.research_backup_l188 import backup

FORMAT='research-source-simple-math-l188-v1'
REPAIR='l188_source_isolated_simple_math_v1'
RELATION_FORMAT='research-source-relation-math-l188-v1'
RELATION_REPAIR='l188_source_isolated_relation_math_v1'
SCRIPTED_RELATION_FORMAT='research-source-scripted-relation-math-l188-v1'
SCRIPTED_RELATION_REPAIR='l188_source_scripted_relation_math_v1'
PAREN_FORMAT='research-source-parenthesized-simple-math-l188-v1'
PAREN_REPAIR='l188_source_parenthesized_simple_math_v1'
MACHINE_SIMPLE_FORMAT='research-machine-simple-math-l188-v1'
MACHINE_SIMPLE_REPAIR='l188_machine_isolated_simple_math_v1'
MACHINE_KINDS={'machine_rewrite','machine_draft'}
SCAN_FORMAT='research-body-math-scan-l188-v1'


def _kind(raw: str) -> str | None:
    try:
        value=json.loads(raw)
        return value.get('kind') if isinstance(value,dict) else None
    except (TypeError,ValueError):return None


def delimit(markdown: str) -> tuple[str,list[str]]:
    if not markdown.startswith(MARKER+'\n## ') or '\n\n' not in markdown:raise ValueError('Unsupported draft')
    spans=_math_spans(markdown);body_start=markdown.index('\n\n')+2;body=markdown[body_start:]
    if '://' in body or re.search(r'<[A-Za-z!/][^>]*>',body):raise ValueError('Link or markup')
    outside=''.join(ch if not any(a<=i<b for a,b in spans) else ' ' for i,ch in enumerate(body,body_start))
    depths={};stack=[]
    for position,char in enumerate(outside,body_start):
        depths[position]=len(stack)
        if char in '{([':stack.append(char)
        elif char in '})]':
            if not stack or (char=='}')!=(stack[-1]=='{'):raise ValueError('Unbalanced brackets')
            stack.pop()
    if stack:raise ValueError('Unbalanced brackets')
    matches=[]
    for match in SIMPLE.finditer(markdown):
        start,end=match.span()
        if start<body_start or depths.get(start,0) or any(a<=start<b for a,b in spans):continue
        before=markdown[body_start:start].rstrip();left=before[-1:];rest=markdown[end:].lstrip();right=rest[:1]
        if ((left and left in OPERATORS) or (right and right in OPERATORS) or re.match(r'[)\]]\s*[_^]',rest)
                or re.search(r'(?:^|[^\w])(?:'+ADJACENT_VARIABLE+r'|epsilon|kappa)\s*$',before)
                or re.match(ADJACENT_VARIABLE+r'(?=\s|[,.;:)]|$)',rest)):continue
        matches.append(match)
    revised=markdown
    for match in reversed(matches):revised=revised[:match.start()]+'$'+match.group()+'$'+revised[match.end():]
    return revised,[match.group() for match in matches]


def delimit_parenthesized(markdown: str) -> tuple[str,list[str]]:
    if not markdown.startswith(MARKER+'\n## ') or '\n\n' not in markdown:raise ValueError('Unsupported draft')
    spans=_math_spans(markdown);body_start=markdown.index('\n\n')+2;body=markdown[body_start:]
    if '://' in body or re.search(r'<[A-Za-z!/][^>]*>',body):raise ValueError('Link or markup')
    outside=list(body)
    for start,end in spans:
        a=max(start,body_start)-body_start;b=max(end,body_start)-body_start
        outside[a:b]=' '*(b-a)
    outside=''.join(outside);stack=[];parents={}
    pairs={')':'(',']':'[','}':'{'}
    for position,char in enumerate(outside):
        parents[position]=stack[-1] if stack else None
        if char in '([{':stack.append(char)
        elif char in ')]}':
            if not stack or stack.pop()!=pairs[char]:raise ValueError('Unbalanced brackets')
    if stack:raise ValueError('Unbalanced brackets')
    matches=[]
    for match in SIMPLE.finditer(outside):
        start,end=match.span()
        if parents.get(start)!='(':continue
        left=body[:start].rstrip()[-1:];right=body[end:].lstrip()[:1]
        if left not in ('(', ',') or right not in (',', ')'):continue
        matches.append(match)
    revised=markdown
    for match in reversed(matches):
        start,end=match.span();start+=body_start;end+=body_start
        revised=revised[:start]+'$'+revised[start:end]+'$'+revised[end:]
    return revised,[match.group() for match in matches]


def _prepare(db: sqlite3.Connection,audit: Path,profile: str='simple') -> dict:
    if profile not in ('simple','relation','relation-scripted','simple-paren','machine-simple'):raise ValueError('Unsupported profile')
    if profile=='relation':
        from scripts.research_source_relation_math_l188 import delimit as formatter
        result_format,repair=RELATION_FORMAT,RELATION_REPAIR
    elif profile=='relation-scripted':
        from scripts.research_source_relation_math_l188 import delimit_scripted as formatter
        result_format,repair=SCRIPTED_RELATION_FORMAT,SCRIPTED_RELATION_REPAIR
    elif profile=='simple-paren':
        formatter=delimit_parenthesized;result_format,repair=PAREN_FORMAT,PAREN_REPAIR
    elif profile=='machine-simple':
        formatter=delimit;result_format,repair=MACHINE_SIMPLE_FORMAT,MACHINE_SIMPLE_REPAIR
    else:
        formatter=delimit;result_format,repair=FORMAT,REPAIR
    has_reviews=any(row[1]=='reviews' for row in db.execute('PRAGMA database_list'))
    identity=renderer_sha256()
    with closing(readonly(audit)) as scan:
        if scan.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall()!=[(SCAN_FORMAT,identity)]:raise ValueError('Scan or renderer changed')
        rows=scan.execute('SELECT uid,revision,source_hash,draft_sha256 FROM body_math_scan WHERE fallbacks=0 AND warning=0 ORDER BY uid').fetchall()
    items=[]
    for uid,revision,sha,old_hash in rows:
        source=db.execute('SELECT statement FROM source.problems WHERE problem_uid=?',(uid,)).fetchone()
        old=db.execute('SELECT source_hash,title,markdown,status,provenance FROM editorial_history WHERE uid=? AND revision=?',(uid,revision)).fetchone()
        current=db.execute('SELECT revision,source_hash,draft_source_hash,title,markdown,status,in_source,provenance FROM editorial WHERE uid=?',(uid,)).fetchone()
        histories=db.execute('SELECT status,provenance FROM editorial_history WHERE uid=?',(uid,)).fetchall()
        allowed=MACHINE_KINDS if profile=='machine-simple' else {SOURCE_KIND,PARAGRAPH_KIND,BASE_KIND,BASE_PARAGRAPH_KIND}
        history_allowed=MACHINE_KINDS if profile=='machine-simple' else OLD_KINDS|allowed
        if (not source or not isinstance(source[0],str) or not source[0]
                or (profile=='machine-simple' and (revision!=1 or has_damaging_control(source[0]) or has_suspected_tex_tab(source[0])))
                or (profile!='machine-simple' and any(x in source[0] for x in ('$','\n','\r','\\','://')))
                or not old or not current or not histories or _kind(old[4]) not in allowed
                or any(status!='pending_review' or _kind(provenance) not in history_allowed for status,provenance in histories)
                or old[0]!=sha or digest(source[0])!=sha or digest(old[2])!=old_hash or old[3]!='pending_review'
                or current[1]!=sha or current[2]!=sha or current[5]!='pending_review' or not current[6]
                or (has_reviews and db.execute('SELECT 1 FROM reviews.research_reviews WHERE uid=? LIMIT 1',(uid,)).fetchone())):continue
        try:origin='machine' if profile=='machine-simple' else json.loads(old[4]).get('title_origin')
        except (TypeError,ValueError,AttributeError):continue
        if origin not in ('machine','source') or not old[2].startswith(MARKER+'\n## '+old[1]+'\n\n'):continue
        body=old[2].split('\n\n',1)[1]
        if profile!='machine-simple' and body.replace('$','').replace('\n\n',' ')!=source[0]:continue
        try:revised,added=formatter(old[2])
        except ValueError:continue
        if not added:continue
        if profile=='machine-simple':
            if revised.replace('$','')!=old[2].replace('$',''):raise ValueError('Draft changed: '+uid)
            if any(len(re.findall(r'(?<![\w\\_^])'+re.escape(expr)+r'(?![\w\\_^])',source[0]))<count for expr,count in Counter(added).items()):continue
        elif revised.split('\n\n',1)[1].replace('$','').replace('\n\n',' ')!=source[0]:raise ValueError('Source changed: '+uid)
        already=False
        if current==(revision,sha,sha,old[1],old[2],'pending_review',1,old[4]):pass
        elif current[0]==revision+1 and current[3]==old[1] and current[4]==revised:
            try:provenance=json.loads(current[7])
            except (TypeError,ValueError) as exc:raise ValueError('Current provenance changed: '+uid) from exc
            if (not isinstance(provenance,dict) or provenance.get('kind')!=_kind(old[4]) or provenance.get('notation_repair')!=repair
                    or provenance.get('previous_revision')!=revision or provenance.get('title_origin')!=origin):raise ValueError('Current provenance changed: '+uid)
            already=True
        else:raise ValueError('Current draft changed: '+uid)
        items.append({'uid':uid,'source_hash':sha,'revision':revision,'old':old,'new':revised,'added':added,'origin':origin,'already':already})
    safe=[]
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        before=render_many([(x['uid'],x['revision'],x['old'][2]) for x in batch]);after=render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a,b=before[x['uid']],after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning'] or b['rendered']!=a['rendered']+len(x['added'])
                    or Counter(b['observed_formulas'])!=Counter(a['observed_formulas'])+Counter(x['added'])):continue
            x['audit']=b;safe.append(x)
    if identity!=renderer_sha256():raise ValueError('Renderer changed')
    return {'format':result_format,'renderer_sha256':identity,'items':safe}


def report_for(plan: dict) -> dict:
    return {'format':plan['format'],'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old'][2]),
         'old_title_hash':digest(x['old'][1]),'old_provenance_hash':digest(x['old'][4]),'new_hash':digest(x['new']),'expressions':len(x['added'])} for x in plan['items']]}


def _read(site: Path,editorial: Path,audit: Path,reviews: Path|None=None,profile: str='simple') -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source',(site.resolve(strict=True).as_uri()+'?mode=ro',))
        if reviews is not None:db.execute('ATTACH DATABASE ? AS reviews',(reviews.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db,audit,profile)


def preview(site: Path,editorial: Path,audit: Path,reviews: Path|None=None,profile: str='simple') -> dict:
    return report_for(_read(site,editorial,audit,reviews,profile))


def apply(report: dict,site: Path,editorial: Path,audit: Path,metadata: Path,reviews: Path,backup_dir: Path) -> dict:
    profiles={FORMAT:('simple',REPAIR),RELATION_FORMAT:('relation',RELATION_REPAIR),
              SCRIPTED_RELATION_FORMAT:('relation-scripted',SCRIPTED_RELATION_REPAIR),
              PAREN_FORMAT:('simple-paren',PAREN_REPAIR),MACHINE_SIMPLE_FORMAT:('machine-simple',MACHINE_SIMPLE_REPAIR)}
    if report.get('format') not in profiles:raise ValueError('Unsupported report')
    profile,repair=profiles[report['format']]
    initial=_read(site,editorial,audit,reviews,profile)
    if report_for(initial)!=report or not initial['items']:raise ValueError('Preview changed or no candidates')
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
            plan=_prepare(db,audit,profile)
            if report_for(plan)!=report:raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:continue
                rev=x['revision']+1
                provenance=json.dumps({'kind':_kind(x['old'][4]),'notation_repair':repair,'previous_revision':x['revision'],
                    'title_origin':x['origin'],'expressions':len(x['added']),'math_review':'pending'},sort_keys=True)
                db.execute('UPDATE editorial SET markdown=?,revision=?,provenance=? WHERE uid=?',(x['new'],rev,provenance,x['uid']))
                db.execute("INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance) VALUES(?,?,?,?,?,'pending_review',?)",
                           (x['uid'],rev,x['source_hash'],x['old'][1],x['new'],provenance))
                a=x['audit'];db.execute('INSERT INTO editorial_math_audit(uid,revision,rendered,fallbacks,warning) VALUES(?,?,?,?,?)',
                                        (x['uid'],rev,a['rendered'],a['fallbacks'],int(a['warning'])))
                for model,notes,when in db.execute("SELECT model,notes,reviewed_at FROM editorial_machine_review WHERE uid=? AND revision=? AND verdict='needs_revision'",(x['uid'],x['revision'])).fetchall():
                    note=f'沿用第 {x["revision"]} 版的机器疑点（{when}）；本版仅为孤立数学表达补定界符，旧疑点仍需核查。\n{notes}'
                    db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES(?,?,?,?,'needs_revision',?,?)",
                               (x['uid'],rev,x['source_hash'],'l188-carried:'+model,note,json.dumps({'kind':'carried_forward','original_revision':x['revision']})))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','audit','report'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    parser.add_argument('--profile',choices=('simple','relation','relation-scripted','simple-paren','machine-simple'),default='simple')
    args=parser.parse_args()
    if args.action=='preview':
        report=preview(args.site,args.editorial,args.audit,args.reviews,args.profile)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as out:json.dump(report,out,ensure_ascii=False,indent=2)
        result={'ready':len(report['items']),'expressions':sum(x['expressions'] for x in report['items'])}
    else:
        if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.audit,args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
