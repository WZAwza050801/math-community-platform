"""Use macros verified in the fixed arXiv v2 source class of one paper."""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import io
import json
import os
import re
import tarfile
from contextlib import contextmanager
from pathlib import Path

from scripts import research_macro_apply_l188 as apply_worker
from scripts import research_macro_scan_l188 as scan_worker
from scripts.research_arxiv_source_recovery_l188 import parse_metadata,select_tex
from site_app.problem_macro_extract import normalize_body
from site_app.research_source_macro_l188 import _declarations,_global_positions,_without_comments

PAPER='2001.01792'
VERSION=2
FORMAT='research-pinned-class-evidence-v1'
ARCHIVE_SHA='28abb84a41243d802339e751aaaea66bfea7f04046b0a9b010f24c65ef45adcc'
MAIN_SHA='bc1f48cbedf7f445deef7fe0c05b736e182a9b6463c3a16e175ac29411094ece'
CLASS_SHA='49cb90fa9bb500ae508d054bff7a652d22a5d9319a1b434b4f019df8ea48d3e8'
EXPECTED={r'\D':r'\mathbb{D}',r'\Homeo':r'\mathrm{Homeo}',
          r'\FHomeo':r'\mathrm{FHomeo}',r'\Cal':r'\mathrm{Cal}',r'\S':r'{\mathbb{S}}'}
PROTECTED=set(EXPECTED)|{r'\mathbb',r'\mathrm',r'\newcommand',r'\renewcommand',r'\providecommand',r'\def',r'\let'}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def class_definitions(class_text: str,main_text: str,inputs: list[str]) -> dict[str,str]:
    cls=_without_comments(class_text); main=_without_comments(main_text)
    if re.search(r'\\(?:input|include|csname|expandafter|catcode|AtBeginDocument|if[A-Za-z]*|unless|else|fi)(?![A-Za-z])',cls):
        raise ValueError('Unsafe class constructs')
    class_declarations=_declarations(cls,set())
    targets=[x for x in class_declarations if x['name'] in EXPECTED]
    global_positions=_global_positions(cls,{x['pos'] for x in targets})
    packages=[x.start() for x in re.finditer(r'\\(?:RequirePackage|LoadClass)(?![A-Za-z])',cls)]
    last_package=max(packages,default=-1)
    for name,value in EXPECTED.items():
        matches=[x for x in targets if x['name']==name]
        kinds=('renewcommand',) if name==r'\S' else ('newcommand','def')
        if (len(matches)!=1 or matches[0]['kind'] not in kinds
                or matches[0]['pos'] not in global_positions or matches[0]['pos']<last_package
                or matches[0]['body'] is None or normalize_body(matches[0]['body'])!=normalize_body(value)):
            raise ValueError('Class declaration changed: '+name)
    if any(x['name'] in PROTECTED-set(EXPECTED) for x in class_declarations):
        raise ValueError('Protected primitive changed in class')
    for raw in [main,*inputs]:
        active=_without_comments(raw)
        if re.search(r'\\(?:csname|expandafter|catcode|AtBeginDocument|scantokens)(?![A-Za-z])',active):
            raise ValueError('Dynamic source constructs')
        if any(x['name'] in PROTECTED for x in _declarations(active,set())):
            raise ValueError('Protected declaration changed in source')
    return dict(EXPECTED)


def verify_evidence(evidence: Path,cache: Path) -> tuple[dict[str,str],dict]:
    if evidence.is_symlink() or not evidence.is_file() or evidence.stat().st_size>2_000_000:
        raise ValueError('Evidence unavailable')
    raw=evidence.read_bytes()
    try:
        data=json.loads(raw)
        if set(data)!={'format','arxiv','version','archive_base64','metadata_base64'}:
            raise ValueError('Invalid evidence fields')
        if data['format']!=FORMAT or data['arxiv']!=PAPER or data['version']!=VERSION:
            raise ValueError('Wrong paper or version')
        archive=base64.b64decode(data['archive_base64'],validate=True)
        metadata=base64.b64decode(data['metadata_base64'],validate=True)
    except (TypeError,KeyError,binascii.Error,json.JSONDecodeError) as exc:
        raise ValueError('Malformed evidence') from exc
    if _sha(archive)!=ARCHIVE_SHA:raise ValueError('Archive checksum changed')
    record=parse_metadata(metadata,{PAPER})[PAPER]
    if record['version']!=VERSION:raise ValueError('Metadata version changed')
    main_name,main_bytes=select_tex(archive)
    if main_name!='c0PFH1.tex' or _sha(main_bytes)!=MAIN_SHA:raise ValueError('Main source changed')
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:*') as tar:
        members=tar.getmembers();names=[x.name for x in members]
        if len(names)!=len(set(names)) or 'c0PFH.cls' not in names:raise ValueError('Ambiguous archive members')
        cls_bytes=tar.extractfile('c0PFH.cls').read()
        if _sha(cls_bytes)!=CLASS_SHA:raise ValueError('Class source changed')
        main=main_bytes.decode('utf-8');cls=cls_bytes.decode('utf-8')
        if not re.match(r'\s*\\documentclass\s*\{\s*c0PFH\s*\}',main):
            raise ValueError('Document class changed')
        figures=re.findall(r'\\input\{([A-Za-z0-9_-]+\.pdf_tex)\}',main)
        if len(figures)!=8 or len(set(figures))!=8 or any(name not in names for name in figures):
            raise ValueError('Figure inputs changed')
        inputs=[tar.extractfile(name).read().decode('utf-8') for name in figures]
    paper=cache/'2001.01792.tex'
    if paper.is_symlink() or not paper.is_file() or paper.stat().st_size>20_000_000:
        raise ValueError('Cached source unavailable')
    cached=paper.read_bytes().decode('utf-8')
    normalized=re.sub(r'\\input\{[A-Za-z0-9_-]+\.pdf_tex\}','',main)
    if cached.splitlines()!=normalized.splitlines():raise ValueError('Cached source does not match pinned version')
    definitions=class_definitions(cls,main,inputs)
    info={'format':FORMAT,'arxiv_id':PAPER,'version':VERSION,
          'source_url':f'https://arxiv.org/src/{PAPER}v{VERSION}','source_updated':record['updated'],
          'archive_sha256':ARCHIVE_SHA,'tex_sha256':MAIN_SHA,'class_sha256':CLASS_SHA,'evidence_sha256':_sha(raw)}
    return definitions,info


@contextmanager
def pinned_mode(evidence: Path,cache: Path):
    if evidence.is_symlink():raise ValueError('Evidence must not be a symlink')
    cache=cache.resolve(strict=True);evidence=evidence.resolve(strict=True)
    verify_evidence(evidence,cache)
    original=(scan_worker.extract_definitions,scan_worker.cached_evidence,
              apply_worker.extract_definitions,apply_worker.cached_evidence)
    paper=cache/'2001.01792.tex'
    def extract(text):
        if hashlib.sha256(text.encode('utf-8')).hexdigest()==_sha(paper.read_bytes()):
            return verify_evidence(evidence,cache)[0]
        return original[0](text)
    def source_evidence(path,identity):
        if identity==PAPER and path.resolve()==paper.resolve():
            return verify_evidence(evidence,cache)[1]
        return original[1](path,identity)
    scan_worker.extract_definitions=apply_worker.extract_definitions=extract
    scan_worker.cached_evidence=apply_worker.cached_evidence=source_evidence
    try:yield
    finally:
        (scan_worker.extract_definitions,scan_worker.cached_evidence,
         apply_worker.extract_definitions,apply_worker.cached_evidence)=original


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('scan','preview','apply'))
    for name in ('site','editorial','cache','evidence','report'):parser.add_argument('--'+name,type=Path,required=True)
    for name in ('audit','metadata','reviews','backup-dir'):parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    with pinned_mode(args.evidence,args.cache):
        if args.action=='scan':
            if not args.audit:parser.error('scan requires --audit')
            report=scan_worker.analyze(args.site,args.editorial,args.cache,body_audit=args.audit)
            report['candidates']=[x for x in report['candidates'] if x['arxiv']==PAPER]
            fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
            result={'examined':report['examined'],'candidates':len(report['candidates'])}
        else:
            report=json.loads(args.report.read_text(encoding='utf-8'))
            if not report.get('candidates') or any(x.get('arxiv')!=PAPER for x in report['candidates']):
                raise ValueError('Unexpected candidate set')
            if args.action=='preview':
                result=apply_worker.preview(report,args.site,args.editorial,args.cache,args.reviews)
            else:
                if not all((args.metadata,args.reviews,args.backup_dir)):parser.error('apply requires metadata, reviews and backup')
                result=apply_worker.apply(report,args.site,args.editorial,args.metadata,args.reviews,args.cache,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
