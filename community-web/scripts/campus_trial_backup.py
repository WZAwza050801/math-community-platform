"""Copy a stopped campus-trial dataset into a verified, isolated backup or restore directory.

This tool never replaces an active database or authorizes a rollback. The operator
must stop all writers and reconcile later changes before any restored copy is used.
The optional complete format also carries the release selection and controlled paper archive.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3

from scripts.campus_trial_select import require_offline_snapshots, sha256_file
from site_app.campus_trial_access import validate

NAMES = ('index.sqlite', 'editorial.sqlite', 'audit.sqlite', 'candidates.json')
COMPLETE_NAMES = ('index.sqlite', 'editorial.sqlite', 'audit.sqlite', 'manifest.json')
V1 = 'campus-trial-offline-copy-v1'
V2 = 'campus-trial-offline-copy-v2'
ARCHIVE_DB = 'archive/题目档案.sqlite'


def _check_sqlite(path):
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise ValueError('SQLite integrity check failed')
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('SQLite foreign key check failed')


def _selection(path, selected, index):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('selection must not be a symbolic link')
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError('selection must be a regular file')
    raw = path.read_bytes()
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != set(selected):
        raise ValueError('selection does not match the isolated candidate set')
    with closing(sqlite3.connect(index.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_release_config'").fetchone()
        if exists:
            saved = db.execute('SELECT selection_sha FROM trial_release_config WHERE id=1').fetchone()
            if not saved or saved[0] != sha256_file(path):
                raise ValueError('selection does not match the initialized release configuration')
    return path


def _archive_files(root):
    root = Path(root)
    if root.is_symlink():
        raise ValueError('archive must not be a symbolic link')
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('archive must be a directory')
    entries = list(root.rglob('*'))
    if any(path.is_symlink() for path in entries):
        raise ValueError('archive must not contain symbolic links')
    return root, sorted((path for path in entries if path.is_file()), key=lambda path: path.as_posix())


def _archive(root, selected, expected=None):
    root, files = _archive_files(root)
    database = root / '题目档案.sqlite'
    require_offline_snapshots([database])
    actual = {'archive/' + path.relative_to(root).as_posix() for path in files}
    if ARCHIVE_DB not in actual or (expected is not None and actual != expected):
        raise ValueError('archive files do not match the copy receipt')
    _check_sqlite(database)
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
        if {row[0] for row in db.execute('SELECT uid FROM questions')} != set(selected):
            raise ValueError('archive questions do not match the isolated candidate set')
        documents = db.execute('SELECT local_file,sha256 FROM documents').fetchall()
    declared = set()
    for local_file, expected_sha in documents:
        if not isinstance(local_file, str) or '\\' in local_file or '\x00' in local_file:
            raise ValueError('unsafe archive document path')
        relative = PurePosixPath(local_file)
        if (relative.is_absolute() or any(part in ('', '.', '..') for part in relative.parts)
                or relative.parts[:2] != ('资料', '论文')):
            raise ValueError('unsafe archive document path')
        key = 'archive/' + relative.as_posix()
        if key not in actual or sha256_file(root / Path(*relative.parts)) != expected_sha:
            raise ValueError('archive document checksum mismatch')
        declared.add(key)
    papers = {name for name in actual if name.startswith('archive/资料/论文/')}
    if declared != papers:
        raise ValueError('archive contains an undeclared or missing paper file')
    return root, files


def _receipt_names(receipt):
    files = receipt.get('files')
    if receipt.get('rollback_ready') is not False or not isinstance(files, dict):
        raise ValueError('invalid copy receipt')
    names = set(files)
    if receipt.get('format') == V1:
        if names != set(NAMES):
            raise ValueError('invalid copy receipt')
    elif receipt.get('format') == V2:
        if not set(COMPLETE_NAMES) | {'selection.json', ARCHIVE_DB} <= names:
            raise ValueError('incomplete copy receipt')
    else:
        raise ValueError('invalid copy receipt')
    for name, digest in files.items():
        path = PurePosixPath(name)
        if (not isinstance(name, str) or not isinstance(digest, str) or path.is_absolute()
                or '\\' in name or '\x00' in name or any(part in ('', '.', '..') for part in path.parts)
                or (receipt['format'] == V2 and name not in COMPLETE_NAMES and name != 'selection.json'
                    and not name.startswith('archive/'))):
            raise ValueError('unsafe copy receipt path')
    return names


def copy_dataset(inputs, destination, *, selection=None, archive=None):
    if any(Path(path).is_symlink() for path in inputs):
        raise ValueError('inputs must not be symbolic links')
    paths = [Path(path).resolve(strict=True) for path in inputs]
    if len(set(paths)) != len(NAMES):
        raise ValueError('inputs must be distinct')
    complete = selection is not None or archive is not None
    if complete and (selection is None or archive is None):
        raise ValueError('a complete copy requires both selection and archive')
    require_offline_snapshots(paths[:3])
    for path in paths[:3]:
        _check_sqlite(path)
    selected = validate(*paths, full_catalog=complete)
    entries = list(zip(paths, COMPLETE_NAMES if complete else NAMES))
    archive_root = None
    if complete:
        selection = _selection(selection, selected, paths[0])
        archive_root, archive_files = _archive(archive, selected)
        entries.append((selection, 'selection.json'))
        entries.extend((path, 'archive/' + path.relative_to(archive_root).as_posix()) for path in archive_files)
    sources = [path for path, _ in entries]
    if len(set(sources)) != len(sources):
        raise ValueError('inputs must be distinct')
    before = [sha256_file(path) for path in sources]
    target = Path(destination).resolve()
    if any(target == path or target in path.parents for path in sources):
        raise ValueError('destination cannot contain input files')
    if archive_root is not None and (target == archive_root or archive_root in target.parents):
        raise ValueError('destination cannot be inside the input archive')
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    for source, name in entries:
        output = target / Path(*PurePosixPath(name).parts)
        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copyfile(source, output)
        os.chmod(output, 0o600)
    for name in NAMES[:3]:
        _check_sqlite(target / name)
    require_offline_snapshots(paths[:3])
    if before != [sha256_file(path) for path in sources]:
        raise ValueError('an input changed; discard this incomplete copy')
    names = [name for _, name in entries]
    copied = [target / Path(*PurePosixPath(name).parts) for name in names]
    if before != [sha256_file(path) for path in copied]:
        raise ValueError('copy verification failed')
    core_target = [target / name for name in (COMPLETE_NAMES if complete else NAMES)]
    validate(*core_target, full_catalog=complete)
    if complete:
        _selection(target / 'selection.json', selected, target / 'index.sqlite')
        _archive(target / 'archive', selected,
                 {name for name in names if name.startswith('archive/')})
    require_offline_snapshots([target / name for name in NAMES[:3]])
    if before != [sha256_file(path) for path in copied]:
        raise ValueError('copy changed during validation')
    result = {'format': V2 if complete else V1, 'created_at': datetime.now(timezone.utc).isoformat(),
              'files': dict(zip(names, before)), 'cross_database_atomic': False, 'rollback_ready': False}
    (target / 'copy-receipt.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    os.chmod(target / 'copy-receipt.json', 0o600)
    return result


def verify(bundle):
    bundle = Path(bundle).resolve(strict=True)
    receipt = json.loads((bundle / 'copy-receipt.json').read_text(encoding='utf-8'))
    names = _receipt_names(receipt)
    paths = {name: bundle / Path(*PurePosixPath(name).parts) for name in names}
    if any(path.is_symlink() for path in paths.values()):
        raise ValueError('copy files must not be symbolic links')
    databases = [path for name, path in paths.items() if name.endswith('.sqlite')]
    require_offline_snapshots(databases)
    for name, path in paths.items():
        if sha256_file(path) != receipt['files'][name]:
            raise ValueError('copy checksum mismatch')
    for path in databases:
        _check_sqlite(path)
    complete = receipt['format'] == V2
    selected = validate(*(paths[name] for name in (COMPLETE_NAMES if complete else NAMES)), full_catalog=complete)
    if complete:
        _selection(paths['selection.json'], selected, paths['index.sqlite'])
        _archive(bundle / 'archive', selected, {name for name in names if name.startswith('archive/')})
    require_offline_snapshots(databases)
    if any(sha256_file(path) != receipt['files'][name] for name, path in paths.items()):
        raise ValueError('copy changed during validation')
    return receipt


def restore_isolated(bundle, destination):
    receipt = verify(bundle)
    complete = receipt['format'] == V2
    return copy_dataset([Path(bundle) / name for name in (COMPLETE_NAMES if complete else NAMES)], destination,
                        selection=Path(bundle) / 'selection.json' if complete else None,
                        archive=Path(bundle) / 'archive' if complete else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('copy')
    for name in ('index', 'editorial', 'audit', 'manifest', 'destination'):
        create.add_argument('--' + name, type=Path, required=True)
    create.add_argument('--selection', type=Path, help='Release selection; requires --archive')
    create.add_argument('--archive', type=Path, help='Controlled paper archive; requires --selection')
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
        result = copy_dataset([args.index, args.editorial, args.audit, args.manifest], args.destination,
                              selection=args.selection, archive=args.archive)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
