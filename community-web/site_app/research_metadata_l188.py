"""Build a private, replaceable metadata projection from a read-only research snapshot.

The projection contains internal research data; it is not a public export. It is
separate from the website's user, discussion and editorial databases.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


# Explicit allowlist: do not copy full-text quotes, reviewer notes or solver output.
TABLES = {
    'canonical_problem': ('canonical_uid', 'rep_card_id', 'n_cards', 'n_distinct_papers', 'review_state',
        'created_at', 'status', 'origin_type', 'origin_arxiv_id', 'origin_year', 'msc_primary', 'msc_secondary',
        'vitality_score', 'merged_into'),
    'problems': ('id', 'canonical_uid', 'arxiv_id', 'journal', 'pub_year', 'label', 'msc_primary',
        'msc_secondary_json', 'difficulty_hint', 'paper_time_status', 'current_status', 'flag_for_human', 'batch_id'),
    'papers': ('arxiv_id', 'title', 'authors_json', 'journal', 'journal_name', 'crossref_doi',
        'crossref_journal', 'pub_year', 'arxiv_journal_ref', 'source_kind'),
    'external_card_meta': ('card_id', 'source_dataset', 'source_id', 'source_url', 'license',
        'upstream_set', 'upstream_category', 'proposed_by', 'difficulty_prior', 'review_state', 'upstream_status_json', 'created_at'),
    'status_event': ('id', 'canonical_uid', 'event_type', 'source_arxiv_id', 'source_card_id', 'source_url', 'year', 'created_at'),
    'canonical_metric': ('canonical_uid', 'metric', 'value_num', 'value_text', 'provenance', 'computed_at', 'visibility'),
    'score_aggregates': ('id', 'canonical_uid', 'run_id', 'dimension', 'probabilities_json', 'expected_tier',
        'entropy', 'margin', 'display_tier', 'display_label', 'confidence_state', 'tier_interval_80', 'fuzzy_block', 'n_engines', 'created_at'),
    'solver_attempt': ('id', 'canonical_uid', 'engine', 'config', 'batch_id', 'created_at'),
    'progress_verdict': ('id', 'attempt_id', 'judge', 'level', 'version', 'created_at'),
    'msc_branch': ('code', 'name_zh', 'name_en'),
    'msc_code': ('code', 'name_en', 'name_zh'),
    'msc_group': ('code', 'name_en'),
    'paper_cite_stats': ('arxiv_id', 'crossref_doi', 'n_total', 'n_2021_2026', 'latest_citing'),
    'paper_extra': ('arxiv_id', 'found', 'categories_json', 'primary_category', 'journal_ref', 'arxiv_doi',
                    'published', 'updated', 'fetched_at'),
    'citations': ('cited_doi', 'citing_doi', 'citing_year', 'citing_month', 'fetched_at'),
    'objective_feature_snapshots': ('canonical_uid', 'n_cards', 'n_distinct_papers', 'n_total_citations',
        'n_recent_citations', 'vitality', 'age_years', 'era_bucket', 'msc_top', 'n_total_pctl', 'n_recent_pctl',
        'vitality_pctl', 'n_cards_pctl', 'n_papers_pctl', 'missing_flags', 'feature_hash', 'created_at'),
    'engine_skill': ('engine', 'fit_batch', 'theta', 'n_problems', 'corr_check', 'computed_at', 'visibility'),
}

INDEXES = (
    ('canonical_problem', ('canonical_uid',)), ('problems', ('id',)), ('problems', ('canonical_uid',)),
    ('papers', ('arxiv_id',)), ('external_card_meta', ('card_id',)), ('status_event', ('canonical_uid',)),
    ('canonical_metric', ('canonical_uid',)), ('score_aggregates', ('canonical_uid',)),
    ('solver_attempt', ('canonical_uid',)), ('progress_verdict', ('attempt_id',)),
    ('msc_code', ('code',)), ('msc_branch', ('code',)), ('paper_cite_stats', ('arxiv_id',)),
    ('paper_extra', ('arxiv_id',)), ('citations', ('cited_doi',)), ('objective_feature_snapshots', ('canonical_uid',)),
)


def readable_title(value: str | None) -> str:
    """Restore the encoded backslashes found in imported paper titles for display."""
    return (value or '').replace('&amp;#92;', '\\').replace('&#92;', '\\')


def project(source: Path, target: Path | None = None) -> dict:
    source = source.resolve(strict=True)
    if target is not None:
        target = target.resolve()
        if source == target:
            raise ValueError('The projection cannot replace the source database')
        if not target.parent.is_dir():
            raise ValueError('Projection directory must already exist')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src:
        src.execute('PRAGMA query_only=ON')
        src.execute('BEGIN')
        if src.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('Source snapshot failed SQLite integrity check')
        # Validate the entire contract before creating any destination file.
        for table, fields in TABLES.items():
            actual = {row[1] for row in src.execute(f'PRAGMA table_info("{table}")')}
            missing = set(fields) - actual
            if missing:
                raise ValueError(f'Missing required source fields in {table}: {sorted(missing)}')
        if 'self_contained' not in {row[1] for row in src.execute('PRAGMA table_info("problems")')}:
            raise ValueError('Missing required source field problems.self_contained')
        if target is None:
            return {'mode': 'dry-run', 'tables': {table: src.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                                                  for table in TABLES}}
        # Exclusive creation prevents overwriting an existing dataset or user DB.
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        with closing(sqlite3.connect(target)) as out:
            out.execute('BEGIN IMMEDIATE')
            manifest = {'format': 'research-metadata-v1', 'created_utc': datetime.now(timezone.utc).isoformat(),
                        'scope': 'internal', 'tables': {}}
            for table, fields in TABLES.items():
                columns = ','.join(f'"{field}"' for field in fields)
                out.execute(f'CREATE TABLE "{table}" ({columns})')
                sql = f'SELECT {columns} FROM "{table}" ORDER BY {columns}'
                digest, total = hashlib.sha256(), 0
                cursor = src.execute(sql)
                placeholders = ','.join('?' for _ in fields)
                while batch := cursor.fetchmany(500):
                    out.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', batch)
                    for row in batch:
                        digest.update((json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
                    total += len(batch)
                manifest['tables'][table] = {'rows': total, 'sha256': digest.hexdigest(), 'columns': list(fields)}
            out.execute('CREATE TABLE source_statement_hash (canonical_uid TEXT PRIMARY KEY, card_id TEXT, sha256 TEXT)')
            digest, total = hashlib.sha256(), 0
            for uid, card_id, statement in src.execute('''SELECT cp.canonical_uid,cp.rep_card_id,p.self_contained
                    FROM canonical_problem cp JOIN problems p ON p.id=cp.rep_card_id
                    AND p.canonical_uid=cp.canonical_uid ORDER BY cp.canonical_uid'''):
                statement = statement or '原始索引缺少陈述，请核对代表题卡。'
                record = (uid, card_id, hashlib.sha256(statement.encode('utf-8')).hexdigest())
                out.execute('INSERT INTO source_statement_hash VALUES (?,?,?)', record)
                digest.update((json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
                total += 1
            if total != manifest['tables']['canonical_problem']['rows']:
                raise ValueError('At least one representative card is missing')
            manifest['tables']['source_statement_hash'] = {'rows': total, 'sha256': digest.hexdigest(),
                                                            'columns': ['canonical_uid', 'card_id', 'sha256']}
            out.execute('CREATE TABLE card_statement_hash (card_id TEXT PRIMARY KEY, canonical_uid TEXT, sha256 TEXT)')
            digest, total = hashlib.sha256(), 0
            for card_id, uid, statement in src.execute('SELECT id,canonical_uid,self_contained FROM problems ORDER BY id'):
                record = (card_id, uid, hashlib.sha256((statement or '').encode('utf-8')).hexdigest())
                out.execute('INSERT INTO card_statement_hash VALUES (?,?,?)', record)
                digest.update((json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))
                total += 1
            if total != manifest['tables']['problems']['rows']:
                raise ValueError('Card statement count does not match source')
            manifest['tables']['card_statement_hash'] = {'rows': total, 'sha256': digest.hexdigest(),
                                                          'columns': ['card_id', 'canonical_uid', 'sha256']}
            for i, (table, fields) in enumerate(INDEXES):
                columns = ','.join(f'"{field}"' for field in fields)
                out.execute(f'CREATE INDEX metadata_idx_{i} ON "{table}" ({columns})')
            out.execute('CREATE TABLE projection_manifest (manifest_json TEXT NOT NULL)')
            out.execute('INSERT INTO projection_manifest VALUES (?)', (json.dumps(manifest, ensure_ascii=False),))
            out.commit()
            if out.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('New metadata projection failed SQLite integrity check')
            return manifest


def read_problem(path: Path, uid: str, representative_card: str, statement: str) -> dict | None:
    """Return metadata only when the projection matches this problem's source revision."""
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        binding = db.execute('SELECT card_id,sha256 FROM source_statement_hash WHERE canonical_uid=?', (uid,)).fetchone()
        statement_hash = hashlib.sha256((statement or '').encode('utf-8')).hexdigest()
        if not binding or binding['card_id'] != representative_card or binding['sha256'] != statement_hash:
            return None
        row = db.execute('''SELECT cp.msc_primary AS canonical_msc,cp.msc_secondary AS canonical_msc_secondary,
            cp.vitality_score,
            p.msc_primary AS card_msc,p.msc_secondary_json AS card_msc_secondary,p.difficulty_hint,
            p.arxiv_id,pp.title AS paper_title,pp.authors_json,pp.journal_name,pp.crossref_doi,pp.pub_year,
            cs.n_total AS paper_citations,cs.n_2021_2026 AS paper_recent_citations,cs.latest_citing,
            pe.published AS arxiv_published,pe.updated AS arxiv_updated,pe.fetched_at AS paper_metadata_fetched,
            fs.n_total_citations AS problem_citations,fs.n_recent_citations AS problem_recent_citations,
            fs.vitality AS feature_vitality,fs.missing_flags AS feature_missing_flags,fs.created_at AS feature_created
            FROM canonical_problem cp JOIN problems p ON p.id=cp.rep_card_id
            LEFT JOIN papers pp ON pp.arxiv_id=p.arxiv_id LEFT JOIN paper_cite_stats cs ON cs.arxiv_id=p.arxiv_id
            LEFT JOIN paper_extra pe ON pe.arxiv_id=p.arxiv_id
            LEFT JOIN objective_feature_snapshots fs ON fs.canonical_uid=cp.canonical_uid WHERE cp.canonical_uid=?''', (uid,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item['paper_title'] = readable_title(item['paper_title'])
        for name in ('canonical_msc_secondary', 'card_msc_secondary', 'authors_json'):
            try:
                parsed = json.loads(item[name] or '[]')
                item[name] = parsed if isinstance(parsed, list) and all(isinstance(x, str) for x in parsed) else []
            except (ValueError, TypeError):
                item[name] = []
        item['msc_name'] = None
        item['msc_name_scope'] = None
        if item['card_msc']:
            code = db.execute('SELECT name_zh,name_en FROM msc_code WHERE code=?', (item['card_msc'],)).fetchone()
            if code:
                item['msc_name'] = code['name_zh'] or code['name_en']
                item['msc_name_scope'] = 'exact' if item['msc_name'] else None
            if not item['msc_name']:
                branch = db.execute('SELECT name_zh,name_en FROM msc_branch WHERE code=?', (item['card_msc'][:2],)).fetchone()
                if branch:
                    item['msc_name'] = branch['name_zh'] or branch['name_en']
                    item['msc_name_scope'] = 'branch' if item['msc_name'] else None
        item['metrics'] = [dict(metric) for metric in db.execute('''SELECT metric,value_num,value_text,provenance,
            computed_at,visibility FROM canonical_metric WHERE canonical_uid=? ORDER BY metric''', (uid,))]
        attempts = db.execute('''SELECT count(*) AS count,MAX(created_at) AS last_time
                                 FROM solver_attempt WHERE canonical_uid=?''', (uid,)).fetchone()
        item['solver_attempt_count'], item['solver_last_time'] = attempts['count'], attempts['last_time']
        item['solver_verdicts'] = [dict(verdict) for verdict in db.execute('''SELECT v.level,count(*) AS count
            FROM progress_verdict v JOIN solver_attempt a ON a.id=v.attempt_id WHERE a.canonical_uid=?
            GROUP BY v.level ORDER BY v.level''', (uid,))]
        return item


def read_card(path: Path, card_id: str, canonical_uid: str | None, statement: str) -> dict | None:
    """Return card-level metadata only for the matching source card and text."""
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        binding = db.execute('SELECT canonical_uid,sha256 FROM card_statement_hash WHERE card_id=?', (card_id,)).fetchone()
        if (not binding or binding['canonical_uid'] != canonical_uid or
                binding['sha256'] != hashlib.sha256((statement or '').encode('utf-8')).hexdigest()):
            return None
        row = db.execute('''SELECT p.msc_primary,p.msc_secondary_json,p.difficulty_hint,p.paper_time_status,
            p.arxiv_id,pp.title AS paper_title,pp.authors_json,pp.journal_name,pp.crossref_doi,pp.pub_year,
            em.source_dataset,em.source_id,em.source_url,em.license,em.difficulty_prior,
            em.upstream_set,em.upstream_category,em.proposed_by,em.upstream_status_json,
            em.created_at AS external_recorded_at
            FROM problems p LEFT JOIN papers pp ON pp.arxiv_id=p.arxiv_id
            LEFT JOIN external_card_meta em ON em.card_id=p.id WHERE p.id=?''', (card_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item['paper_title'] = readable_title(item['paper_title'])
        item['upstream_status_note'] = None
        try:
            status = json.loads(item['upstream_status_json'] or '{}')
            if isinstance(status, dict) and status.get('event_type') == 'external_source':
                note = status.get('note')
                if isinstance(note, str) and note.startswith('upstream status=') and len(note) <= 256:
                    item['upstream_status_note'] = note
        except (ValueError, TypeError):
            pass
        for name in ('msc_secondary_json', 'authors_json'):
            try:
                parsed = json.loads(item[name] or '[]')
                item[name] = parsed if isinstance(parsed, list) and all(isinstance(x, str) for x in parsed) else []
            except (ValueError, TypeError):
                item[name] = []
        item['msc_name'], item['msc_name_scope'] = None, None
        if item['msc_primary']:
            code = db.execute('SELECT name_zh,name_en FROM msc_code WHERE code=?', (item['msc_primary'],)).fetchone()
            if code and (code['name_zh'] or code['name_en']):
                item['msc_name'], item['msc_name_scope'] = code['name_zh'] or code['name_en'], 'exact'
            else:
                branch = db.execute('SELECT name_zh,name_en FROM msc_branch WHERE code=?', (item['msc_primary'][:2],)).fetchone()
                if branch and (branch['name_zh'] or branch['name_en']):
                    item['msc_name'], item['msc_name_scope'] = branch['name_zh'] or branch['name_en'], 'branch'
        return item


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, help='New private SQLite path; omit for a dry run')
    args = parser.parse_args()
    print(json.dumps(project(args.snapshot, args.output), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
