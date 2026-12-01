"""Read-only inventory of the research snapshot, website index and editorial store."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path


def open_readonly(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    return db


def number(db: sqlite3.Connection, sql: str) -> int:
    return int(db.execute(sql).fetchone()[0] or 0)


def counts(db: sqlite3.Connection, sql: str) -> list[dict]:
    cursor = db.execute(sql)
    names = [description[0] for description in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


def present(db: sqlite3.Connection, table: str, field: str) -> dict:
    # Identifiers are constants provided below, never user-supplied.
    total = number(db, f'SELECT count(*) FROM {table}')
    filled = number(db, f"SELECT count(*) FROM {table} WHERE {field} IS NOT NULL "
                        f"AND trim(CAST({field} AS TEXT)) NOT IN ('', '[]', '{{}}')")
    return {'total': total, 'present': filled, 'missing': total - filled}


def audit(snapshot: Path, index: Path, editorial: Path) -> dict:
    with ExitStack() as stack:
        source, site, drafts = [stack.enter_context(closing(open_readonly(p)))
                                for p in (snapshot, index, editorial)]
        report = {
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'inputs': {key: str(path.resolve()) for key, path in
                       [('research_snapshot', snapshot), ('website_projection', index), ('editorial_store', editorial)]},
            'integrity': {key: db.execute('PRAGMA quick_check').fetchone()[0] for key, db in
                          [('research_snapshot', source), ('website_projection', site), ('editorial_store', drafts)]},
            'counts': {}, 'coverage': {}, 'distributions': {}, 'alignment': {},
        }
        result = report['counts']
        for table in ('canonical_problem', 'problems', 'papers', 'status_event', 'canonical_metric',
                      'solver_attempt', 'progress_verdict', 'score_aggregates', 'external_card_meta', 'canonical_statement',
                      'paper_extra', 'paper_cite_stats', 'citations', 'objective_feature_snapshots', 'engine_skill'):
            result[table] = number(source, f'SELECT count(*) FROM {table}')
        result['unlinked_cards'] = number(source, 'SELECT count(*) FROM problems WHERE canonical_uid IS NULL')
        result['canonical_with_solver_attempts'] = number(source, 'SELECT count(DISTINCT canonical_uid) FROM solver_attempt')
        result['canonical_with_objective_features'] = number(source, 'SELECT count(DISTINCT canonical_uid) FROM objective_feature_snapshots')
        result['site_problems'] = number(site, 'SELECT count(*) FROM problems')
        result['site_cards'] = number(site, 'SELECT count(*) FROM research_cards')
        result['site_sources'] = number(site, 'SELECT count(*) FROM sources')
        result['site_events'] = number(site, 'SELECT count(*) FROM research_events')
        result['editorial_revisions'] = number(drafts, 'SELECT count(*) FROM editorial_history')
        result['current_math_audits'] = number(drafts, '''SELECT count(*) FROM editorial e JOIN editorial_math_audit a
            ON a.uid=e.uid AND a.revision=e.revision WHERE e.status='pending_review' ''')
        result['current_math_with_fallback_or_warning'] = number(drafts, '''SELECT count(*) FROM editorial e
            JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision
            WHERE e.status='pending_review' AND (a.fallbacks>0 OR a.warning=1)''')
        result['current_math_fallbacks'] = number(drafts, '''SELECT sum(a.fallbacks) FROM editorial e
            JOIN editorial_math_audit a ON a.uid=e.uid AND a.revision=e.revision WHERE e.status='pending_review' ''')
        result['machine_review_flagged_problems'] = number(drafts, '''SELECT count(*) FROM editorial e WHERE EXISTS
            (SELECT 1 FROM editorial_machine_review r WHERE r.uid=e.uid AND r.revision=e.revision
             AND r.verdict='needs_revision')''')
        result['available_drafts'] = number(drafts, "SELECT count(*) FROM editorial WHERE trim(markdown)<>''")
        result['reviewed_drafts'] = number(drafts, "SELECT count(*) FROM editorial WHERE status='reviewed'")
        representative_fields = {
            'representative_card.msc_primary': 'p.msc_primary',
            'representative_card.msc_secondary': 'p.msc_secondary_json',
            'representative_card.difficulty_hint': 'p.difficulty_hint',
            'representative_card.arxiv_id': 'p.arxiv_id',
            'representative_paper.title': 'pp.title',
            'representative_paper.authors': 'pp.authors_json',
            'representative_paper.doi': 'pp.crossref_doi',
        }
        for label, field in representative_fields.items():
            present_count = number(source, f'''SELECT count(*) FROM canonical_problem cp
                JOIN problems p ON p.id=cp.rep_card_id LEFT JOIN papers pp ON pp.arxiv_id=p.arxiv_id
                WHERE {field} IS NOT NULL AND trim(CAST({field} AS TEXT)) NOT IN ('', '[]', '{{}}')''')
            report['coverage'][label] = {'total': result['canonical_problem'], 'present': present_count,
                                         'missing': result['canonical_problem'] - present_count}
        result['representative_msc_without_local_name'] = number(source, '''SELECT count(*) FROM canonical_problem cp
            JOIN problems p ON p.id=cp.rep_card_id LEFT JOIN msc_code m ON m.code=p.msc_primary WHERE m.code IS NULL''')
        result['representative_difficulty_unknown'] = number(source, '''SELECT count(*) FROM canonical_problem cp
            JOIN problems p ON p.id=cp.rep_card_id WHERE p.difficulty_hint IS NULL
            OR lower(trim(p.difficulty_hint)) IN ('', 'n/a', 'unknown')''')

        fields = {'canonical_problem': ['rep_card_id', 'status', 'origin_arxiv_id', 'origin_year', 'msc_primary',
                                       'msc_secondary', 'vitality_score'],
                  'problems': ['self_contained', 'arxiv_id', 'pub_year', 'paper_time_status', 'difficulty_hint',
                               'msc_primary', 'msc_secondary_json', 'canonical_uid'],
                  'papers': ['title', 'authors_json', 'journal_name', 'crossref_doi', 'pub_year'],
                  'external_card_meta': ['source_dataset', 'source_id', 'source_url', 'license', 'difficulty_prior'],
                  'status_event': ['source_arxiv_id', 'source_card_id', 'source_url', 'year']}
        for table, columns in fields.items():
            for field in columns:
                report['coverage'][f'{table}.{field}'] = present(source, table, field)

        for label, sql in {
            'canonical_status': 'SELECT status AS value,count(*) AS count FROM canonical_problem GROUP BY status ORDER BY status',
            'canonical_review': 'SELECT review_state AS value,count(*) AS count FROM canonical_problem GROUP BY review_state ORDER BY review_state',
            'card_status': 'SELECT paper_time_status AS value,count(*) AS count FROM problems GROUP BY paper_time_status ORDER BY paper_time_status',
            'event_type': 'SELECT event_type AS value,count(*) AS count FROM status_event GROUP BY event_type ORDER BY event_type',
            'metric': '''SELECT metric,visibility,count(*) AS rows,count(DISTINCT canonical_uid) AS problems,
                         min(computed_at) AS first_computed,max(computed_at) AS last_computed
                         FROM canonical_metric GROUP BY metric,visibility ORDER BY metric,visibility''',
        }.items():
            report['distributions'][label] = counts(source, sql)
        report['distributions']['editorial_status'] = counts(drafts,
            'SELECT status AS value,count(*) AS count FROM editorial GROUP BY status ORDER BY status')

        source_ids = {row[0] for row in source.execute('SELECT canonical_uid FROM canonical_problem')}
        site_rows = dict(site.execute('SELECT problem_uid,statement FROM problems'))
        draft_rows = {uid: (source_hash, draft_hash, active) for uid, source_hash, draft_hash, active in
                      drafts.execute('SELECT uid,source_hash,draft_source_hash,in_source FROM editorial')}
        source_cards = dict(source.execute('SELECT id,canonical_uid FROM problems'))
        site_cards = dict(site.execute('SELECT id,canonical_uid FROM research_cards'))
        alignment = report['alignment']
        alignment['source_uids_missing_from_site'] = len(source_ids - site_rows.keys())
        alignment['site_uids_missing_from_source'] = len(site_rows.keys() - source_ids)
        alignment['source_uids_missing_from_editorial'] = len(source_ids - draft_rows.keys())
        alignment['editorial_uids_missing_from_source'] = len(draft_rows.keys() - source_ids)
        alignment['card_ids_missing_from_site'] = len(source_cards.keys() - site_cards.keys())
        alignment['card_ids_missing_from_source'] = len(site_cards.keys() - source_cards.keys())
        alignment['card_canonical_mismatches'] = sum(source_cards[k] != site_cards[k] for k in source_cards.keys() & site_cards.keys())
        source_statements = dict(source.execute('''SELECT cp.canonical_uid,p.self_contained FROM canonical_problem cp
                                                  JOIN problems p ON p.id=cp.rep_card_id'''))
        alignment['representative_statement_mismatches'] = sum(
            (source_statements[uid] or '原始索引缺少陈述，请核对代表题卡。') != statement
            for uid, statement in site_rows.items() if uid in source_statements)
        alignment['missing_representative_cards'] = len(source_ids - source_statements.keys())
        alignment['source_hash_mismatches'] = sum(
            draft_rows[uid][0] != hashlib.sha256((statement or '').encode('utf-8')).hexdigest()
            for uid, statement in site_rows.items() if uid in draft_rows)
        alignment['draft_hash_mismatches'] = sum(
            draft_hash is not None and draft_hash != hashlib.sha256((site_rows[uid] or '').encode('utf-8')).hexdigest()
            for uid, (_, draft_hash, _) in draft_rows.items() if uid in site_rows)
        alignment['editorial_inactive'] = sum(not values[2] for values in draft_rows.values())
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--editorial', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.snapshot, args.index, args.editorial), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
