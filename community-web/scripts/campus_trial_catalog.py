"""Build a new member catalog from read-only L188 stores."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

from scripts.campus_trial_build import AUDIT_TABLES, EDITORIAL_TABLES, INDEX_TABLES, RESEARCH_TABLES, copy_selected, schema
from scripts.check_trial_batch import verify_batch
from site_app.campus_trial_access import validate
from site_app.db import connect, init_db, reindex
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.research_bootstrap_l188 import bootstrap
from site_app.research_metadata_l188 import readable_title
from site_app.trial_catalog import SCHEMA
from site_app.trial_editions import content_digest


def _codes(primary, secondary):
    try:
        extra = json.loads(secondary or '[]')
    except (TypeError, ValueError):
        extra = []
    return {code for code in [primary, *(extra if isinstance(extra, list) else [])]
            if isinstance(code, str) and re.fullmatch(r'[0-9]{2}[A-Za-z0-9.-]{0,10}', code)}


def _project_search(source, out, selected):
    fields = source.execute('SELECT code,name_zh,name_en FROM metadata.msc_code')
    names = {code.lower(): (zh, en) for code, zh, en in fields}
    branches = {code: (zh, en) for code, zh, en in source.execute('SELECT code,name_zh,name_en FROM metadata.msc_branch')}
    directions = {uid: _codes(primary, secondary) for uid, primary, secondary in source.execute(
        '''SELECT m.uid,c.msc_primary,c.msc_secondary FROM research_meta m
           JOIN problems s ON s.problem_uid=m.uid
           JOIN metadata.source_statement_hash h ON h.canonical_uid=m.uid AND h.card_id=m.rep_card
                AND h.sha256=source_sha256(s.statement)
           JOIN metadata.canonical_problem c ON c.canonical_uid=m.uid''') if uid in selected}
    papers = []
    cards = source.execute('''SELECT c.canonical_uid,c.id,c.source_title,c.source_url,c.source_year,
        p.msc_primary,p.msc_secondary_json,p.arxiv_id,p.pub_year,pp.title,pp.crossref_doi,pp.pub_year
        FROM research_cards c JOIN research_meta m ON m.uid=c.canonical_uid
        LEFT JOIN metadata.card_statement_hash h ON h.card_id=c.id AND h.canonical_uid=c.canonical_uid
             AND h.sha256=source_sha256(c.statement)
        LEFT JOIN metadata.problems p ON p.id=h.card_id AND p.canonical_uid=h.canonical_uid
        LEFT JOIN metadata.papers pp ON pp.arxiv_id=p.arxiv_id
        WHERE m.review_state='draft' ''' )
    for uid, card, source_title, href, source_year, primary, secondary, arxiv, year, title, doi, paper_year in cards:
        if uid not in selected:
            continue
        directions.setdefault(uid, set()).update(_codes(primary, secondary))
        date = next((int(y) for y in (paper_year, year, source_year) if re.fullmatch('[1-9][0-9]{3}', str(y))), None)
        papers.append((uid, card, readable_title(title or source_title), arxiv, doi, date, href))
    out.executemany('INSERT INTO trial_catalog_papers VALUES(?,?,?,?,?,?,?)', papers)
    out.executemany('INSERT INTO trial_catalog_directions VALUES(?,?,?,?,?,?)',
                    ((uid, code, *names.get(code, (None, None)), *branches.get(code[:2], (None, None)))
                     for uid, codes in directions.items() for code in {value.lower() for value in codes}))


def build(index, editorial, audit, metadata, destination, *, archive=None, release_index=None,
          candidate=None, eligibility=None):
    batch_inputs = {'archive': archive, 'release_index': release_index,
                    'candidate': candidate, 'eligibility': eligibility}
    if any(value is not None for value in batch_inputs.values()):
        if not all(value is not None for value in batch_inputs.values()):
            raise ValueError('Approved trial selection requires all four S01 inputs')
        batch_report, approved = verify_batch(**batch_inputs)
        if batch_report['result'] != 'passed':
            raise ValueError(f"S01 approved trial batch rejected; blocked={batch_report['blocked']}")
    else:
        batch_report, approved = None, None
    paths = [Path(p).resolve(strict=True) for p in (index, editorial, audit, metadata)]
    dest = Path(destination).resolve()
    if len(set(paths)) != 4 or any(dest == p or dest in p.parents for p in paths):
        raise ValueError('Catalog output must be separate from source stores')
    index_out, editorial_out, audit_out = (dest / name for name in ('index.sqlite', 'editorial.sqlite', 'audit.sqlite'))
    with closing(sqlite3.connect(paths[0].as_uri() + '?mode=ro', uri=True)) as source:
        for alias, path in zip(('draft', 'audit', 'metadata'), paths[1:], strict=True):
            source.execute(f'ATTACH DATABASE ? AS {alias}', (path.as_uri() + '?mode=ro',))
        source.create_function('source_sha256', 1, lambda statement: digest(statement or ''), deterministic=True)
        source.execute('PRAGMA query_only=ON')
        source.execute('BEGIN')
        states = dict(source.execute('SELECT review_state,count(*) FROM research_meta GROUP BY review_state'))
        rows = source.execute('''SELECT p.problem_uid,p.statement,d.source_hash,d.draft_source_hash,d.markdown,d.title,d.revision,r.rep_card
            FROM problems p JOIN research_meta r ON r.uid=p.problem_uid AND r.review_state='draft'
            JOIN draft.editorial d ON d.uid=r.uid AND d.in_source=1 AND d.status IN ('draft','pending_review')
            ORDER BY p.problem_uid''').fetchall()
        if not rows or len(rows) != states.get('draft'):
            raise ValueError('L188 active drafts do not cover the eligible research records')
        items, selection = [], {}
        for uid, statement, original_sha, draft_source_sha, markdown, title, version, representative_card in rows:
            if not markdown or not title or version < 1 or original_sha != draft_source_sha or original_sha != digest(statement):
                raise ValueError(f'Editorial source or revision mismatch for {uid}')
            if approved is not None and uid not in approved:
                continue
            if approved is not None:
                expected = approved[uid]
                if (representative_card != expected['original_card']
                        or statement != expected['source_statement']
                        or original_sha != expected['source_sha256']
                        or version != expected['release_version']
                        or title != expected['release_title']
                        or markdown != expected['release_body']):
                    raise ValueError(f'Approved trial projection mismatch for {uid}')
            items.append({'uid': uid, 'source_sha256': original_sha, 'draft_sha256': digest(markdown), 'revision': version})
            reason = ('S01 输入核对通过，等待人工核对' if approved is not None
                      else '全量题库内测试读，等待人工核对')
            selection[uid] = {'mode': 'pending', 'version': version, 'content_sha256': content_digest(title, markdown),
                              'reason': reason}
        selected = sorted(selection)
        if approved is not None and set(selected) != set(approved):
            raise ValueError('Eligible trial records do not match the approved S01 UID set')
        dest.mkdir(mode=0o700, parents=True, exist_ok=False)
        init_db(index_out)
        with closing(connect(index_out)) as out, out:
            schema(source, out, RESEARCH_TABLES)
            out.executescript(SCHEMA)
            out.execute('PRAGMA defer_foreign_keys=ON')
            for table, column in {**INDEX_TABLES, 'problem_aliases': 'problem_uid'}.items():
                copy_selected(source, out, table, column, selected)
            _project_search(source, out, selection)
            reindex(out)
        for alias, target, tables in (('draft', editorial_out, EDITORIAL_TABLES), ('audit', audit_out, AUDIT_TABLES)):
            with closing(sqlite3.connect(target)) as out, out:
                for table in tables:
                    ddl = source.execute(f'SELECT sql FROM {alias}.sqlite_master WHERE name=?', (table,)).fetchone()
                    if ddl is None:
                        raise ValueError(f'Missing source table {table}')
                    out.execute(ddl[0])
                    if alias == 'draft' and table != 'editorial':
                        continue
                    source_rows = source.execute(f'SELECT * FROM {alias}.{table}')
                    chosen = (row for row in source_rows if row[0] in selection) if not table.endswith('manifest') else source_rows
                    out.executemany(f'INSERT INTO {table} VALUES ({",".join("?" for _ in source_rows.description)})', chosen)
    bootstrap(index_out)
    manifest = {'format': 'campus-trial-full-catalog-v1', 'scope': 'internal_trial_candidate',
                'mathematics_reviewed': False, 'screening_is_not_content_or_copyright_approval': True,
                'renderer_sha256': renderer_sha256(), 'count': len(selected), 'items': items}
    if batch_report is not None:
        manifest['approved_batch'] = {'batch_id': batch_report['batch_id'],
                                      'source_digests': batch_report['source_digests']}
    manifest_path = dest / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    (dest / 'selection.json').write_text(json.dumps(selection, ensure_ascii=False), encoding='utf-8')
    validate(index_out, editorial_out, audit_out, manifest_path, full_catalog=True)
    return {'eligible': len(selected), 'retained_in_research_archive': sum(states.values()) - len(selected)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('index', 'editorial', 'audit', 'metadata', 'destination'):
        parser.add_argument('--' + flag, type=Path, required=True)
    for flag in ('archive', 'release-index', 'candidate', 'eligibility'):
        parser.add_argument('--' + flag, type=Path)
    print(json.dumps(build(**vars(parser.parse_args())), ensure_ascii=False))
