"""Copy a stopped campus-trial dataset into a verified, isolated backup or restore directory.

This tool never replaces an active database or authorizes a rollback. The operator
must stop all writers and reconcile later changes before any restored copy is used.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3

from scripts.campus_trial_select import require_offline_snapshots, sha256_file
from site_app.campus_trial_access import validate

NAMES = ('index.sqlite', 'editorial.sqlite', 'audit.sqlite', 'candidates.json')


def _integrity(path):
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity check failed')


def copy_dataset(inputs, destination):
    if any(Path(path).is_symlink() for path in inputs):
        raise ValueError('inputs must not be symbolic links')
    paths = [Path(path).resolve(strict=True) for path in inputs]
    if len(set(paths)) != len(NAMES):
        raise ValueError('inputs must be distinct')
    require_offline_snapshots(paths[:3])
    validate(*paths)
    before = [sha256_file(path) for path in paths]
    target = Path(destination).resolve()
    if any(target == path or target in path.parents for path in paths):
        raise ValueError('destination cannot contain input files')
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    for source, name in zip(paths, NAMES):
        output = target / name
        shutil.copyfile(source, output)
        os.chmod(output, 0o600)
        if name.endswith('.sqlite'):
            _integrity(output)
    require_offline_snapshots(paths[:3])
    if before != [sha256_file(path) for path in paths]:
        raise ValueError('an input changed; discard this incomplete copy')
    if before != [sha256_file(target / name) for name in NAMES]:
        raise ValueError('copy verification failed')
    validate(*(target / name for name in NAMES))
    require_offline_snapshots([target / name for name in NAMES[:3]])
    if before != [sha256_file(target / name) for name in NAMES]:
        raise ValueError('copy changed during validation')
    result = {'format': 'campus-trial-offline-copy-v1', 'created_at': datetime.now(timezone.utc).isoformat(),
              'files': dict(zip(NAMES, before)), 'cross_database_atomic': False, 'rollback_ready': False}
    (target / 'copy-receipt.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    os.chmod(target / 'copy-receipt.json', 0o600)
    return result


def verify(bundle):
    bundle = Path(bundle).resolve(strict=True)
    receipt = json.loads((bundle / 'copy-receipt.json').read_text(encoding='utf-8'))
    if (receipt.get('format') != 'campus-trial-offline-copy-v1' or receipt.get('rollback_ready') is not False
            or set(receipt.get('files', {})) != set(NAMES)):
        raise ValueError('invalid copy receipt')
    paths = [bundle / name for name in NAMES]
    if any(path.is_symlink() for path in paths):
        raise ValueError('copy files must not be symbolic links')
    require_offline_snapshots(paths[:3])
    for path in paths:
        if sha256_file(path) != receipt['files'][path.name]:
            raise ValueError('copy checksum mismatch')
        if path.suffix == '.sqlite':
            _integrity(path)
    validate(*paths)
    require_offline_snapshots(paths[:3])
    if any(sha256_file(path) != receipt['files'][path.name] for path in paths):
        raise ValueError('copy changed during validation')
    return receipt


def restore_isolated(bundle, destination):
    verify(bundle)
    return copy_dataset([Path(bundle) / name for name in NAMES], destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('copy')
    for name in ('index', 'editorial', 'audit', 'manifest', 'destination'):
        create.add_argument('--' + name, type=Path, required=True)
    create.add_argument('--writers-stopped', action='store_true', required=True,
                        help='Confirm every writer is stopped; sidecar checks alone cannot prove this')
    check = commands.add_parser('verify')
    check.add_argument('bundle', type=Path)
    restore = commands.add_parser('restore-isolated')
    restore.add_argument('bundle', type=Path)
    restore.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.command == 'verify':
        result = verify(args.bundle)
    elif args.command == 'restore-isolated':
        result = restore_isolated(args.bundle, args.destination)
    else:
        result = copy_dataset([args.index, args.editorial, args.audit, args.manifest], args.destination)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
