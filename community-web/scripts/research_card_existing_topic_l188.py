"""Add reviewed machine topic labels to source-bound, ID-titled machine card drafts."""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from scripts import research_card_excerpt_pilot_l188 as base
from scripts import research_card_topic_pilot_l188 as topic
from scripts import research_card_topic_review_l188 as review
from scripts.research_card_draft_scan_l188 import FORMAT as SCAN_FORMAT
from scripts.research_format_pilot_l188 import MODEL
from site_app.problem_editorial_latex import render_many
from site_app.problem_editorial_store import MARKER, digest, readonly
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_backup_l188 import backup

KIND = 'l188_existing_machine_topic_label_v1'
FORMAT = 'research-card-existing-topic-l188-v1'
REVIEW_PROMPT = review.REVIEW_PROMPT
OLD_KINDS = {'l188_raw_math_boundaries_v1', 'l188_isolated_greek_math_v1',
             'l188_machine_card_paragraph_boundaries_v1'}
IDENTITY = re.compile(r'[A-Za-z0-9_-]{1,100}\Z')
UNRENDERED_TITLE_MATH = re.compile(r'[\^={}%]|\b[A-Z][0-9]\b')


def _source(db: sqlite3.Connection, uid: str) -> tuple:
    row = db.execute('SELECT statement,canonical_uid,label,paper_status FROM source.research_cards WHERE id=?', (uid,)).fetchone()
    if not row or row[1] is not None or not isinstance(row[0], str) or not 50 <= len(row[0]) <= 25000:
        raise ValueError('Source is missing, linked or invalid: ' + uid)
    return row


def _old(db: sqlite3.Connection, uid: str, revision: int, source: str) -> tuple:
    row = db.execute('''SELECT source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                        WHERE card_id=? AND revision=?''', (uid, revision)).fetchone()
    manual = db.execute("SELECT 1 FROM card_editorial_history WHERE card_id=? AND origin<>'machine' LIMIT 1", (uid,)).fetchone()
    if not row or manual or row[0] != digest(source) or row[1] != source or row[2] != uid or row[4] != 'machine':
        raise ValueError('Old source or machine draft changed: ' + uid)
    try:
        kind = json.loads(row[5]).get('kind')
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError('Invalid old draft provenance: ' + uid) from exc
    if kind not in OLD_KINDS or not row[3].startswith(MARKER + '\n## ' + uid + '\n\n'):
        raise ValueError('Unsupported machine draft: ' + uid)
    return row


def create(site: Path, editorial: Path, audit: Path, job: Path, limit: int = 50, exclude_jobs: tuple[Path, ...] = ()) -> dict:
    if not 1 <= limit <= 50:
        raise ValueError('Batch limit must be 1 to 50')
    excluded = set()
    for path in exclude_jobs:
        with closing(readonly(path)) as prior:
            excluded.update(uid for (uid,) in prior.execute('SELECT uid FROM tasks WHERE attempts>0'))
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('ATTACH DATABASE ? AS audit', (audit.resolve(strict=True).as_uri()+'?mode=ro',))
        if db.execute('SELECT format,renderer_sha256 FROM audit.scan_manifest').fetchall() != [(SCAN_FORMAT, renderer_sha256())]:
            raise ValueError('Audit or renderer changed')
        rows = db.execute('''SELECT h.card_id,h.revision,h.source_hash,h.markdown,a.source_hash,a.revision,a.content_hash
            FROM card_editorial_history h JOIN audit.card_draft_scan a ON a.card_id=h.card_id
            WHERE h.revision=(SELECT max(revision) FROM card_editorial_history WHERE card_id=h.card_id)
              AND h.title=h.card_id AND h.origin='machine' AND a.kind='draft' AND a.origin='machine'
              AND a.fallbacks=0 AND a.warning=0 AND a.format_issue=0 AND a.controls=0 AND a.syntax_flag=0 AND a.bare_macro_flag=0
            ORDER BY h.card_id''').fetchall()
        selected = []
        for uid, rev, sha, markdown, asha, arev, ahash in rows:
            if uid in excluded or not IDENTITY.fullmatch(uid) or (sha, rev, digest(markdown)) != (asha, arev, ahash):
                continue
            try:
                source = _source(db, uid)[0]
                old = _old(db, uid, rev, source)
            except ValueError:
                continue
            if re.search(r'(?m)^#{2,3} ', source) or len(old[3]) > 25000:
                continue
            selected.append((uid, sha, rev, digest(markdown)))
            if len(selected) == limit:
                break
    fd = os.open(job, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(job)) as db, db:
        db.execute('''CREATE TABLE tasks(uid TEXT PRIMARY KEY,source_hash TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,input_tokens INTEGER NOT NULL DEFAULT 0,output_tokens INTEGER NOT NULL DEFAULT 0,
            unknown_usage INTEGER NOT NULL DEFAULT 0,elapsed_ms INTEGER NOT NULL DEFAULT 0,title TEXT NOT NULL DEFAULT '',
            candidate_hash TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '')''')
        db.executemany('INSERT INTO tasks(uid,source_hash) VALUES(?,?)', [(x[0], x[1]) for x in selected])
        db.execute('CREATE TABLE binding(uid TEXT PRIMARY KEY,source_hash TEXT NOT NULL,revision INTEGER NOT NULL,draft_hash TEXT NOT NULL)')
        db.executemany('INSERT INTO binding VALUES(?,?,?,?)', selected)
        db.execute('CREATE TABLE manifest(model TEXT NOT NULL,prompt TEXT NOT NULL,renderer_sha256 TEXT NOT NULL)')
        db.execute('INSERT INTO manifest VALUES(?,?,?)', (MODEL, topic.PROMPT, renderer_sha256()))
    return {'prepared': len(selected)}


@contextmanager
def bound_loader(job: Path):
    with closing(readonly(job)) as db:
        bindings = {uid: (sha, rev, h) for uid, sha, rev, h in db.execute('SELECT uid,source_hash,revision,draft_hash FROM binding')}
    previous = base._load
    def load(site: Path, editorial: Path, uid: str, sha: str):
        if uid not in bindings or bindings[uid][0] != sha:
            raise ValueError('Missing task binding')
        with closing(readonly(editorial)) as db:
            db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri()+'?mode=ro',))
            source = _source(db, uid)
            old = _old(db, uid, bindings[uid][1], source[0])
            latest = db.execute('SELECT max(revision) FROM card_editorial_history WHERE card_id=?', (uid,)).fetchone()[0]
            if latest != bindings[uid][1] or digest(old[3]) != bindings[uid][2] or digest(source[0]) != sha:
                raise ValueError('Draft or source changed')
            return source[0], source[2] or '', source[3] or ''
    base._load = load
    try:
        yield
    finally:
        base._load = previous


def run(site: Path, editorial: Path, job: Path, workers: int = 3) -> dict:
    with bound_loader(job), topic.topic_mode():
        prior = base.candidate
        def candidate(source: str, proposal: dict):
            title, markdown = prior(source, proposal)
            if UNRENDERED_TITLE_MATH.search(title):
                raise ValueError('unrendered_title_formula')
            return title, markdown
        base.candidate = candidate
        try:
            return base.run(site, editorial, job, workers)
        finally:
            base.candidate = prior


def run_review(site: Path, editorial: Path, job: Path, workers: int = 3) -> dict:
    with bound_loader(job):
        return review.run(site, editorial, job, workers)


def _prepare(db: sqlite3.Connection, jobs: list[Path]) -> dict:
    identity = renderer_sha256()
    if not jobs or len(jobs) > 20:
        raise ValueError('Invalid job count')
    items, seen, unsafe = [], set(), 0
    for job in jobs:
        with closing(readonly(job)) as receipt:
            if receipt.execute('SELECT model,prompt,renderer_sha256 FROM manifest').fetchall() != [(MODEL, topic.PROMPT, identity)]:
                raise ValueError('Job manifest or renderer changed')
            rows = receipt.execute('''SELECT t.uid,t.source_hash,b.source_hash,b.revision,b.draft_hash,t.title,t.candidate_hash,
                t.input_tokens,t.output_tokens,r.source_hash,r.title,r.candidate_hash,r.model,r.prompt,r.reason,
                r.input_tokens,r.output_tokens,r.finished_at FROM tasks t JOIN binding b ON b.uid=t.uid
                JOIN topic_review r ON r.uid=t.uid WHERE t.state='ready' AND r.state='accept' ORDER BY t.uid''').fetchall()
        for uid, sha, bsha, rev, old_hash, title, proposal_hash, tin, tout, rsha, rtitle, rhash, model, prompt, reason, rin, rout, finished in rows:
            if (not isinstance(uid, str) or not IDENTITY.fullmatch(uid) or uid in seen or sha != bsha
                    or not isinstance(rev, int) or rev < 1 or (rsha, rtitle, rhash, model, prompt) != (sha, title, proposal_hash, MODEL, REVIEW_PROMPT)
                    or not isinstance(reason, str) or len(reason) > 500 or not isinstance(finished, str) or not finished):
                raise ValueError('Invalid or inconsistent review receipt')
            seen.add(uid)
            source = _source(db, uid)[0]
            old = _old(db, uid, rev, source)
            if digest(source) != sha or digest(old[3]) != old_hash:
                raise ValueError('Source or draft binding changed: ' + uid)
            checked, proposed = topic.candidate(source, {'title':title})
            if not checked or digest(proposed) != proposal_hash:
                raise ValueError('Title proposal changed: ' + uid)
            if UNRENDERED_TITLE_MATH.search(title):
                unsafe += 1
                continue
            new = MARKER + '\n## ' + title + '\n\n' + old[3].split('\n\n', 1)[1]
            current = db.execute('''SELECT revision,source_hash,source_text,title,markdown,origin,provenance FROM card_editorial_history
                                    WHERE card_id=? ORDER BY revision DESC LIMIT 1''', (uid,)).fetchone()
            already = False
            if current == (rev, sha, source, uid, old[3], 'machine', old[5]):
                pass
            elif current and current[:6] == (rev+1, sha, source, title, new, 'machine'):
                try:
                    provenance = json.loads(current[6])
                except (TypeError, ValueError) as exc:
                    raise ValueError('Current provenance changed: ' + uid) from exc
                if (not isinstance(provenance, dict) or provenance.get('kind') != KIND
                        or provenance.get('previous_revision') != rev or provenance.get('reviewed_at') != finished):
                    raise ValueError('Current provenance changed: ' + uid)
                already = True
            else:
                raise ValueError('Current draft changed: ' + uid)
            items.append({'uid':uid,'source':source,'source_hash':sha,'revision':rev,'old':old[3],'title':title,'new':new,
                          'review_reason':reason,'reviewed_at':finished,'input_tokens':tin,'output_tokens':tout,
                          'review_input_tokens':rin,'review_output_tokens':rout,'already':already})
    for start in range(0, len(items), 100):
        batch = items[start:start+100]
        before = render_many([(x['uid'],x['revision'],x['old']) for x in batch])
        after = render_many([(x['uid'],x['revision']+1,x['new']) for x in batch])
        for x in batch:
            a, b = before[x['uid']], after[x['uid']]
            if (a['fallbacks'] or a['warning'] or b['fallbacks'] or b['warning']
                    or a['rendered'] != b['rendered'] or a['observed_formulas'] != b['observed_formulas']):
                raise ValueError('Rendering changed: ' + x['uid'])
    if identity != renderer_sha256():
        raise ValueError('Renderer changed')
    return {'format':FORMAT,'renderer_sha256':identity,'unsafe_titles':unsafe,'items':items}


def report_for(plan: dict) -> dict:
    return {'format':FORMAT,'renderer_sha256':plan['renderer_sha256'],'unsafe_titles':plan['unsafe_titles'],'items':[
        {'uid':x['uid'],'source_hash':x['source_hash'],'revision':x['revision'],'old_hash':digest(x['old']),
         'title_hash':digest(x['title']),'new_hash':digest(x['new']),'review_reason_hash':digest(x['review_reason']),
         'reviewed_at':x['reviewed_at'],'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],
         'review_input_tokens':x['review_input_tokens'],'review_output_tokens':x['review_output_tokens']} for x in plan['items']]}


def _read(site: Path, editorial: Path, jobs: list[Path]) -> dict:
    with closing(readonly(editorial)) as db:
        db.execute('ATTACH DATABASE ? AS source', (site.resolve(strict=True).as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        return _prepare(db, jobs)


def preview(site: Path, editorial: Path, jobs: list[Path]) -> dict:
    return report_for(_read(site, editorial, jobs))


def apply(report: dict, site: Path, editorial: Path, jobs: list[Path], metadata: Path, reviews: Path, backup_dir: Path) -> dict:
    initial = _read(site, editorial, jobs)
    if report_for(initial) != report or not initial['items']:
        raise ValueError('Preview inputs changed or no candidates')
    if all(x['already'] for x in initial['items']):
        return {'applied':0,'already_applied':len(initial['items'])}
    backup(site, editorial, metadata, reviews, backup_dir)
    site, editorial = site.resolve(strict=True), editorial.resolve(strict=True)
    lock = site.with_name('.'+site.name+'.l188-refresh.lock'); token = secrets.token_hex(16)
    fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd,'w',encoding='ascii') as out:
            out.write(token)
        with closing(sqlite3.connect(editorial.as_uri()+'?mode=rw',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS source',(site.as_uri()+'?mode=ro',))
            db.execute('BEGIN IMMEDIATE')
            plan = _prepare(db, jobs)
            if report_for(plan) != report:
                raise ValueError('Inputs changed after backup')
            for x in plan['items']:
                if x['already']:
                    continue
                provenance = json.dumps({'kind':KIND,'model':MODEL,'generation_prompt':topic.PROMPT,
                    'review_prompt':REVIEW_PROMPT,'previous_revision':x['revision'],'reviewed_at':x['reviewed_at'],
                    'review_reason':x['review_reason'],'input_tokens':x['input_tokens'],'output_tokens':x['output_tokens'],
                    'review_input_tokens':x['review_input_tokens'],'review_output_tokens':x['review_output_tokens'],
                    'renderer_sha256':plan['renderer_sha256'],'math_review':'pending'},sort_keys=True)
                db.execute('''INSERT INTO card_editorial_history(card_id,revision,source_hash,source_text,title,markdown,origin,provenance)
                              VALUES(?,?,?,?,?,?,'machine',?)''',
                           (x['uid'],x['revision']+1,x['source_hash'],x['source'],x['title'],x['new'],provenance))
            db.commit()
    finally:
        if lock.is_file() and lock.read_text(encoding='ascii') == token:
            lock.unlink()
    return {'applied':sum(not x['already'] for x in plan['items']),
            'already_applied':sum(x['already'] for x in plan['items'])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create','run','review','preview','apply'))
    for name in ('site','editorial'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--job',type=Path,action='append',required=True)
    for name in ('audit','report','metadata','reviews','backup-dir'):
        parser.add_argument('--'+name,type=Path)
    parser.add_argument('--exclude-job',type=Path,action='append',default=[])
    parser.add_argument('--limit',type=int,default=50)
    parser.add_argument('--workers',type=int,default=3)
    args = parser.parse_args()
    if args.action in ('create','run','review') and len(args.job) != 1:
        parser.error('This action requires one job')
    if args.action == 'create':
        if not args.audit: parser.error('create requires --audit')
        result=create(args.site,args.editorial,args.audit,args.job[0],args.limit,tuple(args.exclude_job))
    elif args.action == 'run':
        result=run(args.site,args.editorial,args.job[0],args.workers)
    elif args.action == 'review':
        result=run_review(args.site,args.editorial,args.job[0],args.workers)
    elif args.action == 'preview':
        if not args.report: parser.error('preview requires --report')
        result=preview(args.site,args.editorial,args.job)
        fd=os.open(args.report,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as out: json.dump(result,out,ensure_ascii=False,indent=2)
        result={'ready':len(result['items']),'unsafe_titles':result['unsafe_titles']}
    else:
        if not all((args.report,args.metadata,args.reviews,args.backup_dir)): parser.error('apply requires report, metadata, reviews and backup')
        result=apply(json.loads(args.report.read_text(encoding='utf-8')),args.site,args.editorial,args.job,
                     args.metadata,args.reviews,args.backup_dir)
    print(json.dumps(result,ensure_ascii=False))


if __name__ == '__main__':
    main()
