"""Paired campus backups. Only restore into a new, private directory."""
import argparse
from contextlib import closing, ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from .snapshot import copy_snapshot, verify

FILES = ('manifest.json', 'selection.json', 'audit-reading-1090.json', 'reading-graph.json',
         'research-progress.json', 'audit.sqlite', 'editorial.sqlite', 'paper-index.sqlite')
FORMAT = 'campus-staging-v1'


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _reader(path):
    return closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True))


def _validate(folder, hashes):
    index = folder / 'index.sqlite'
    verify(index)
    with _reader(index) as db:
        if db.execute('SELECT selection_sha FROM trial_release_config WHERE id=1').fetchone() != (hashes['selection.json'],):
            raise ValueError('Mismatched trial selection')
        if db.execute('SELECT DISTINCT snapshot FROM expert_tasks').fetchall() != [(hashes['audit-reading-1090.json'],)]:
            raise ValueError('Mismatched reading snapshot')
    for name in FILES:
        path = folder / name
        if name.endswith('.sqlite'):
            with _reader(path) as db:
                if (db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                        or db.execute('PRAGMA foreign_key_check').fetchone()):
                    raise ValueError('Invalid companion database')
        else:
            json.loads(path.read_bytes().decode('utf-8-sig'))


def bundle(source, target, revision):
    """Preserve the usual standalone snapshot even if companion verification fails."""
    source = source.resolve(strict=True)
    target = target.absolute()
    archive = target.with_suffix('.campus.zip')
    if not re.fullmatch('[a-f0-9]{40}', revision) or target.suffix != '.sqlite':
        raise ValueError('Expected a release revision and sqlite snapshot path')
    if os.path.lexists(archive):
        raise FileExistsError(archive)
    counts = copy_snapshot(source, target)
    with TemporaryDirectory(dir=target.parent) as tmp, ExitStack() as stack:
        folder = Path(tmp)
        os.link(target, folder/'index.sqlite')
        versions = {}
        for name in FILES:
            path = source.with_name(name)
            if path.is_symlink() or not path.is_file():
                raise ValueError('Missing or unsafe companion ' + name)
            if name.endswith('.sqlite'):
                db = stack.enter_context(_reader(path))
                versions[db] = db.execute('PRAGMA data_version').fetchone()
                with closing(sqlite3.connect(folder/name)) as dest:
                    db.backup(dest, pages=256, sleep=0.1)
                    dest.execute('PRAGMA journal_mode=DELETE')
            else:
                (folder/name).write_bytes(path.read_bytes())
        hashes = {name: _digest(folder/name) for name in ('index.sqlite', *FILES)}
        if (any(db.execute('PRAGMA data_version').fetchone() != version for db, version in versions.items())
                or any(_digest(source.with_name(name)) != hashes[name] for name in FILES if name.endswith('.json'))):
            raise ValueError('Companion data changed during backup')
        _validate(folder, hashes)
        receipt = dict(format=FORMAT, revision=revision, sha256=hashes)
        staged = folder/'bundle.zip'
        with ZipFile(staged, 'x', compression=ZIP_DEFLATED) as packet:
            for name in FILES:
                packet.write(folder/name, name)
            packet.writestr('receipt.json', json.dumps(receipt, sort_keys=True))
        with ZipFile(staged) as packet:
            if packet.testzip() is not None:
                raise ValueError('Archive validation failed')
        with staged.open('rb+') as stream:
            os.fsync(stream.fileno())
        os.link(staged, archive)
        if os.name != 'nt':
            directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    return counts


def restore(snapshot, destination):
    """Verify both artifacts, never start a service or change the active database."""
    archive = snapshot.with_suffix('.campus.zip')
    if snapshot.is_symlink() or archive.is_symlink() or snapshot.suffix != '.sqlite':
        raise ValueError('Expected a regular snapshot pair')
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        folder = Path(tmp)/'verified'
        folder.mkdir(mode=0o700)
        with ZipFile(archive) as packet:
            if sorted(packet.namelist()) != sorted((*FILES, 'receipt.json')):
                raise ValueError('Unexpected archive members')
            receipt = json.loads(packet.read('receipt.json'))
            hashes = receipt['sha256']
            if (receipt['format'] != FORMAT or not re.fullmatch('[a-f0-9]{40}', receipt['revision'])
                    or set(hashes) != {'index.sqlite', *FILES}):
                raise ValueError('Invalid backup manifest')
            for name in ('index.sqlite', *FILES):
                data = snapshot.read_bytes() if name == 'index.sqlite' else packet.read(name)
                if hashlib.sha256(data).hexdigest() != hashes[name]:
                    raise ValueError('Backup mismatch: ' + name)
                (folder/name).write_bytes(data)
        _validate(folder, hashes)
        # Reserve the destination exclusively. Never rename onto an existing directory.
        destination.mkdir(mode=0o700)
        for name in (*FILES, 'index.sqlite'):
            os.link(folder/name, destination/name)
    return receipt['revision']


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('backup', 'restore'))
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    if args.mode == 'backup':
        revision = (Path(__file__).resolve().parents[3]/'REVISION').read_text().strip()
        print(json.dumps(bundle(args.source, args.destination, revision), sort_keys=True))
    else:
        print('Restored release', restore(args.source, args.destination))
