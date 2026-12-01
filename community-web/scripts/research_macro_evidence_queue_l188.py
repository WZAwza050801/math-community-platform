"""Create a read-only, source-bound queue for checking historical paper macros."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from scripts.research_arxiv_source_recovery_l188 import IDENTIFIER
from site_app.problem_editorial_store import digest, readonly
from site_app.research_source_findings_l188 import unpinned_macro_revisions
from site_app.research_source_macro_l188 import _without_comments


def _file_hash(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError('Input must be a regular non-symlink file')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _snapshot_hash(path: Path) -> str:
    wal = path.with_name(path.name + '-wal')
    if wal.exists() and (wal.is_symlink() or wal.stat().st_size):
        raise ValueError('Use an isolated SQLite snapshot without a live WAL')
    return _file_hash(path)


def analyze(site: Path, editorial: Path, cache: Path) -> dict:
    before = {'site': _snapshot_hash(site), 'editorial': _snapshot_hash(editorial)}
    if cache.is_symlink() or not cache.is_dir():
        raise ValueError('Invalid cache directory')
    grouped, invalid = {}, []
    with closing(readonly(site)) as source, closing(readonly(editorial)) as db:
        source.execute('BEGIN'); db.execute('BEGIN')
        ids = [row[0] for row in db.execute('''SELECT DISTINCT h.uid FROM editorial_history h
            JOIN editorial e ON e.uid=h.uid WHERE e.in_source=1 AND h.revision<=e.revision
            AND h.provenance LIKE '%source_macro_%' ORDER BY h.uid''')]
        missing = 0
        for uid in ids:
            row = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
            if not row:
                missing += 1
                continue
            links = {r[0] for r in source.execute('SELECT href FROM sources WHERE problem_uid=?', (uid,))}
            for item in unpinned_macro_revisions(editorial, uid, row[0] or ''):
                identity, checksum = item['arxiv'], item['paper_sha256']
                reference = {'uid':uid, 'revision':item['revision'], 'kind':item['kind'],
                             'source_sha256':digest(row[0] or '')}
                if (not isinstance(identity,str) or not re.fullmatch(IDENTIFIER,identity,re.I)
                        or not isinstance(checksum,str) or not re.fullmatch(r'[0-9a-f]{64}',checksum)):
                    invalid.append({**reference,'arxiv':identity,'paper_sha256':checksum})
                    continue
                reference['paper_link_matches'] = 'https://arxiv.org/abs/' + identity in links
                grouped.setdefault((identity,checksum),[]).append(reference)
    if before != {'site':_snapshot_hash(site), 'editorial':_snapshot_hash(editorial)}:
        raise ValueError('Input snapshot changed during queue generation')
    items = []
    for (identity,checksum), refs in grouped.items():
        path = cache / (identity.replace('/','_') + '.tex')
        input_hint = None
        if path.is_symlink() or not path.is_file():
            state, actual = 'missing_or_unsafe', None
        elif path.stat().st_size > 20_000_000:
            state, actual = 'too_large', None
        else:
            raw = path.read_bytes()
            if len(raw) > 20_000_000:
                raise ValueError('Cache changed while reading')
            actual = hashlib.sha256(raw).hexdigest()
            state = 'matches_recorded_hash' if actual == checksum else 'different_hash'
            if state == 'matches_recorded_hash':
                try:
                    active = _without_comments(raw.decode('utf-8', errors='strict'))
                    input_hint = bool(re.search(r'\\(?:input|include|InputIfFileExists|subfile)(?![A-Za-z])', active))
                except UnicodeError:
                    pass
        refs.sort(key=lambda x:(x['uid'],x['revision']))
        items.append({'arxiv':identity,'paper_sha256':checksum,'cache_state':state,'active_input_hint':input_hint,
                      'cache_sha256':actual,'problem_count':len({x['uid'] for x in refs}),'references':refs})
    items.sort(key=lambda x:(-x['problem_count'],x['arxiv'],x['paper_sha256']))
    affected = {r['uid'] for item in items for r in item['references']} | {x['uid'] for x in invalid}
    return {'format':'l188-macro-evidence-queue-v2','created_at':datetime.now(timezone.utc).isoformat(),
            'site_snapshot_sha256':before['site'],'editorial_snapshot_sha256':before['editorial'],
            'candidate_histories_examined':len(ids),'missing_source_uids':missing,
            'affected_problem_count':len(affected),'paper_cache_pairs':len(items),
            'invalid_references':invalid,'items':items,
            'scope':'Missing revision-bound evidence only; input hints may miss removed inputs or include non-executing text; not a count of errors.'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('site','editorial','cache','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    result=analyze(args.site,args.editorial,args.cache)
    fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps({key:result[key] for key in ('affected_problem_count','paper_cache_pairs','missing_source_uids')},ensure_ascii=False))


if __name__ == '__main__':
    main()
