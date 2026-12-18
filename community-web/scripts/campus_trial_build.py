"""Build a loopback-only, reduced research archive from a verified candidate manifest."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from scripts.campus_trial_select import require_offline_snapshots, select, sha256_file
from site_app.db import connect, init_db, reindex
from site_app.research_bootstrap_l188 import bootstrap


INDEX_TABLES = {
    'problems': 'problem_uid', 'sources': 'problem_uid', 'cards': 'problem_uid',
    'research_meta': 'uid', 'research_cards': 'canonical_uid', 'research_events': 'uid',
    'research_macro_candidates': 'uid',
}
RESEARCH_TABLES = ('research_meta', 'research_cards', 'research_events',
                   'research_suggestions', 'research_macro_candidates')
EDITORIAL_TABLES = ('editorial', 'editorial_history', 'editorial_machine_review',
                    'editorial_source_findings', 'editorial_source_macro')
AUDIT_TABLES = ('body_math_scan', 'body_math_hints', 'scan_manifest', 'hint_scan_manifest')


def readonly(path):
    db = sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    return db


def schema(source, dest, names):
    for name in names:
        row = source.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
        if not row or not row[0]:
            raise ValueError(f'required table is missing: {name}')
        dest.execute(row[0])


def copy_selected(source, dest, name, column, uids):
    columns = [row[1] for row in source.execute(f'PRAGMA table_info("{name}")')]
    target_columns = [row[1] for row in dest.execute(f'PRAGMA table_info("{name}")')]
    if columns != target_columns:
        raise ValueError(f'table schema does not match: {name}')
    placeholders = ','.join('?' for _ in columns)
    for start in range(0, len(uids), 400):
        subset = uids[start:start + 400]
        values = ','.join('?' for _ in subset)
        rows = source.execute(f'SELECT * FROM "{name}" WHERE "{column}" IN ({values})', subset)
        dest.executemany(f'INSERT INTO "{name}" VALUES ({placeholders})', rows)


def build(index, editorial, scan, manifest, destination):
    paths = [Path(p).resolve(strict=True) for p in (index, editorial, scan)]
    wanted = json.loads(Path(manifest).read_text(encoding='utf-8-sig'))
    count = wanted.get('count')
    if not isinstance(count, int) or isinstance(count, bool):
        raise ValueError('invalid manifest count')
    mode = wanted.get('selection_mode')
    if mode == 'explicit':
        try:
            explicit = [item['uid'] for item in wanted['items']]
        except (KeyError, TypeError) as exc:
            raise ValueError('invalid explicit trial selection') from exc
        current = select(*paths, uids=explicit)
    elif mode is None:
        current = select(*paths, count=count)
    else:
        raise ValueError('invalid trial selection mode')
    for key in ('format', 'scope', 'mathematics_reviewed', 'screening_is_not_content_or_copyright_approval',
                'renderer_sha256', 'inputs', 'count', 'items'):
        if wanted.get(key) != current[key]:
            raise ValueError(f'manifest does not match current snapshot: {key}')
    dest = Path(destination).resolve()
    if any(dest == path or dest in path.parents for path in paths):
        raise ValueError('destination cannot contain an input database')
    dest.mkdir(parents=True, exist_ok=False)
    uids = [item['uid'] for item in current['items']]
    index_out, editorial_out, scan_out = (dest / n for n in ('index.sqlite', 'editorial.sqlite', 'audit.sqlite'))
    init_db(index_out)
    with closing(readonly(paths[0])) as source, closing(connect(index_out)) as out:
        schema(source, out, RESEARCH_TABLES)
        with out:
            for table, column in INDEX_TABLES.items():
                copy_selected(source, out, table, column, uids)
            reindex(out)
    bootstrap(index_out)
    for input_path, output_path, tables in ((paths[1], editorial_out, EDITORIAL_TABLES),
                                             (paths[2], scan_out, AUDIT_TABLES)):
        with closing(readonly(input_path)) as source, closing(sqlite3.connect(output_path)) as out:
            schema(source, out, tables)
            with out:
                for table in tables:
                    if table.endswith('manifest'):
                        out.executemany(f'INSERT INTO "{table}" VALUES (' + ','.join('?' for _ in source.execute(f'PRAGMA table_info("{table}")')) + ')',
                                        source.execute(f'SELECT * FROM "{table}"'))
                    else:
                        copy_selected(source, out, table, 'uid', uids)
    require_offline_snapshots(paths)
    if [sha256_file(path) for path in paths] != [current['inputs'][name]['sha256'] for name in ('index', 'editorial', 'scan')]:
        raise ValueError('an input database changed during build; do not use output')
    receipt = {'format': 'campus-trial-local-build-v1', 'scope': 'loopback_only',
               'count': len(uids), 'mathematics_reviewed': False,
               'screening_is_not_content_or_copyright_approval': True,
               'input_sha256': {key: value['sha256'] for key, value in current['inputs'].items()},
               'output_sha256': {path.name: sha256_file(path) for path in (index_out, editorial_out, scan_out)}}
    (dest / 'build-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('index', 'editorial', 'scan', 'manifest', 'destination'):
        parser.add_argument('--' + flag, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.index, args.editorial, args.scan, args.manifest, args.destination), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
