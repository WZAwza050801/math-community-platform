"""Create source-bound card drafts by expanding paper-defined math macros."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from scripts.research_card_draft_scan_l188 import FORMAT as SCAN_FORMAT
from scripts.research_format_pilot_l188 import _math_spans
from scripts.research_macro_scan_l188 import ARXIV_URL
from scripts.research_arxiv_source_recovery_l188 import cached_evidence
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup
from site_app.research_source_macro_l188 import extract_definitions

FORMAT = 'l188-card-paper-macro-v1'
KIND = 'l188_card_source_macro_v1'


def source_title(source: str) -> str:
    match = re.match(r"^([\w '’\-]{12,110}?)\s+\(", source, flags=re.UNICODE)
    title = match.group(1).strip() if match else ''
    if (not title or len(title.split()) < 2
            or re.match(r'(?i)^(?:let|given|for|assume|if|then|we|consider)\b', title)):
        raise ValueError('No exact descriptive title')
    return title


def format_source(source: str, definitions: dict[str, str]) -> tuple[str, dict[str, str]]:
    spans = _math_spans(source)
    if not spans or not definitions:
        raise ValueError('Missing formula or definitions')
    result, outside, used, cursor = [], [], {}, 0
    for start, end in spans:
        outside.append(source[cursor:start])
        raw = source[start:end]
        found = set(re.findall(r'\\[A-Za-z]+', raw)) & definitions.keys()
        if found and re.search(r'\\(?:text|textnormal|textrm|operatorname|mbox)(?![A-Za-z])\s*\{', raw):
            raise ValueError('Text mode could change macro meaning')
        expanded = re.sub(r'\\[A-Za-z]+', lambda m: definitions.get(m.group(), m.group()), raw)
        used.update({key: definitions[key] for key in found})
        result.extend((source[cursor:start], expanded))
        cursor = end
    outside.append(source[cursor:])
    result.append(source[cursor:])
    if not used or re.search(r'\\[A-Za-z]+', ''.join(outside)):
        raise ValueError('Bare macro or no change')
    return ''.join(result), used


def _prepare(db: sqlite3.Connection, cache: Path) -> dict:
    identity = renderer_sha256()
    if db.execute('SELECT format,renderer_sha256 FROM audit.scan_manifest').fetchall() != [(SCAN_FORMAT, identity)]:
        raise ValueError('Card scan or renderer changed')
    review_tables = {x[0] for x in db.execute("SELECT name FROM reviews.sqlite_master WHERE type='table'")}
    if not {'research_card_reviews','research_card_draft_reviews'}.issubset(review_tables):
        raise ValueError('Card review tables unavailable')
    rows = db.execute('''SELECT c.id,c.statement,c.source_url,a.source_hash,a.revision,a.content_hash,a.kind,a.rendered
        FROM source.research_cards c JOIN audit.card_draft_scan a ON a.card_id=c.id
        WHERE c.canonical_uid IS NULL AND (a.fallbacks>0 OR a.warning>0) ORDER BY c.id''').fetchall()
    items, skipped = [], Counter()
    for uid, source, url, source_hash, revision, content_hash, kind, rendered in rows:
        if (not isinstance(source, str) or len(source)>25000 or kind!='raw' or revision!=0
                or source_hash!=digest(source) or content_hash!=digest(source)):
            skipped['source_or_scan_changed'] += 1
            continue
        link = ARXIV_URL.fullmatch(url or '')
        if not link or re.search(r'v\d+$',link.group(1),re.I):
            skipped['paper_link_unavailable_or_versioned'] += 1
            continue
        arxiv = link.group(1)
        paper = cache / (arxiv.replace('/','_')+'.tex')
        if paper.is_symlink() or not paper.is_file() or paper.stat().st_size>20_000_000:
            skipped['paper_unavailable'] += 1
            continue
        if any(db.execute(f'SELECT 1 FROM reviews.{table} WHERE card_id=? LIMIT 1',(uid,)).fetchone()
               for table in ('research_card_reviews','research_card_draft_reviews')):
            skipped['human_review'] += 1
            continue
        try:
            raw = paper.read_bytes()
            definitions = extract_definitions(raw.decode('utf8'))
            title = source_title(source)
            text, used = format_source(source,definitions)
            evidence = cached_evidence(paper,arxiv)
        except (ValueError,UnicodeError,OSError) as exc:
            skipped[str(exc)] += 1
            continue
        if not used:
            skipped['no_source_macro'] += 1
            continue
        markdown = MARKER+'\n## '+title+'\n\n'+text
        provenance_data = {'kind':KIND,'arxiv':arxiv,'paper_sha256':hashlib.sha256(raw).hexdigest(),
                           'definitions':used,'math_review':'pending'}
        if evidence is not None:
            provenance_data['paper_evidence'] = evidence
        provenance = json.dumps(provenance_data,sort_keys=True)
        expected = (1,digest(source),source,title,markdown,'machine',provenance)
        old = db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance
            FROM card_editorial_history WHERE card_id=? ORDER BY revision DESC LIMIT 1''',(uid,)).fetchone()
        if old and old!=expected:
            skipped['existing_draft'] += 1
            continue
        count = db.execute('SELECT count(*) FROM card_editorial_history WHERE card_id=?',(uid,)).fetchone()[0]
        if count != (1 if old==expected else 0):
            skipped['unexpected_history'] += 1
            continue
        items.append({'uid':uid,'source':source,'source_hash':digest(source),'title':title,'markdown':markdown,
                      'provenance':provenance,'definitions':used,'arxiv':arxiv,
                      'paper_sha256':hashlib.sha256(raw).hexdigest(),'before_rendered':rendered,'already':old==expected})
    safe=[]
    for start in range(0,len(items),100):
        batch=items[start:start+100]
        after=render_many([(x['uid'],1,x['markdown']) for x in batch])
        for item in batch:
            result=after[item['uid']]
            if (result['fallbacks'] or result['warning'] or result['rendered'] < item['before_rendered']
                    or result['rendered'] != len(_math_spans(item['markdown']))):
                skipped['render_failed'] += 1
            else:
                safe.append(item)
    if renderer_sha256()!=identity:
        raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'skipped':dict(skipped),'items':safe}


def _report(plan: dict) -> dict:
    return {'format':plan['format'],'renderer_sha256':plan['renderer_sha256'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'draft_hash':digest(x['markdown']),
         'arxiv':x['arxiv'],'paper_sha256':x['paper_sha256'],'definitions':x['definitions']} for x in plan['items']]}


def prepare(site: Path, editorial: Path, audit: Path, reviews: Path, cache: Path) -> dict:
    cache=cache.resolve(strict=True)
    with closing(readonly(editorial)) as db:
        for name,path in (('source',site),('audit',audit),('reviews',reviews)):
            db.execute(f'ATTACH DATABASE ? AS {name}',(path.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db,cache)


def apply(report: dict, site: Path, editorial: Path, audit: Path, reviews: Path, metadata: Path,
          cache: Path, backup_dir: Path) -> dict:
    initial=prepare(site,editorial,audit,reviews,cache)
    if not initial['items'] or _report(initial)!=report:
        raise ValueError('Preview changed or no candidates')
    if all(item['already'] for item in initial['items']):
        return {'inserted':0,'already_applied':len(initial['items'])}
    backup(site,editorial,metadata,reviews,backup_dir)
    lock=site.resolve(strict=True).with_name('.'+site.name+'.l188-refresh.lock')
    token=secrets.token_hex(16)
    fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as stream:stream.write(token)
        with closing(sqlite3.connect(editorial.resolve(strict=True).as_uri()+'?mode=rw',uri=True)) as db:
            for name,path in (('source',site),('audit',audit),('reviews',reviews)):
                db.execute(f'ATTACH DATABASE ? AS {name}',(path.resolve(strict=True).as_uri()+'?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            result=_prepare(db,cache.resolve(strict=True))
            if _report(result)!=report:
                raise ValueError('Inputs changed after backup')
            for x in result['items']:
                if not x['already']:
                    db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                        VALUES(?,1,?,?,?,?, 'machine',?)''',(x['uid'],x['source_hash'],x['source'],x['title'],x['markdown'],x['provenance']))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii')==token:lock.unlink()
    return {'inserted':sum(not x['already'] for x in result['items']),
            'already_applied':sum(x['already'] for x in result['items'])}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('preview','apply'))
    for name in ('site','editorial','audit','reviews','cache','report'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--metadata',type=Path)
    parser.add_argument('--backup-dir',type=Path)
    args=parser.parse_args()
    if args.action=='preview':
        result=prepare(args.site,args.editorial,args.audit,args.reviews,args.cache)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf8') as stream:json.dump(_report(result),stream,ensure_ascii=False,indent=2)
        print(json.dumps({'ready':sum(not x['already'] for x in result['items']),'skipped':result['skipped']}))
    else:
        if not args.metadata or not args.backup_dir:parser.error('apply requires metadata and backup-dir')
        report=json.loads(args.report.read_text(encoding='utf8'))
        print(json.dumps(apply(report,args.site,args.editorial,args.audit,args.reviews,args.metadata,args.cache,args.backup_dir)))


if __name__=='__main__':
    main()
