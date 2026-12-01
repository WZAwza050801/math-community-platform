"""Build and verify a private, portable research-work snapshot.

The four database snapshot must be made while all writers are stopped. This
tool does not stop the service, restore a service, or execute pending jobs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from site_app.problem_editorial_store import snapshot
from site_app.research_backup_l188 import verify as verify_backup
from site_app.research_metadata_l188 import project

FORMAT = 'research-portable-l188-v1'
HASH = re.compile(r'[0-9a-f]{64}\Z')
ARXIV = re.compile(r'[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)?\Z')
SKIP_DIRS = {'.git', '.venv', '__pycache__', '.pytest_cache', 'node_modules'}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def readonly(path: Path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)


def evidence_references(path: Path) -> set[tuple[str, str]]:
    refs = set()

    def visit(value):
        if isinstance(value, dict):
            identity = value.get('arxiv')
            for key in ('paper_sha256', 'source_sha256', 'source_sha'):
                checksum = value.get(key)
                if identity and checksum:
                    refs.add((str(identity), str(checksum)))
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    with closing(readonly(path)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ('editorial_history', 'card_editorial_history'):
            if table in tables:
                for (raw,) in db.execute(f'SELECT provenance FROM {table}'):
                    try:
                        visit(json.loads(raw))
                    except (ValueError, TypeError):
                        pass  # Older provenance can be plain text.
        for table, column in (('editorial_source_findings', 'paper_sha256'),
                              ('editorial_source_macro', 'source_sha')):
            if table in tables:
                refs.update(db.execute(f'SELECT arxiv,{column} FROM {table}'))
    if any(not isinstance(a, str) or not ARXIV.fullmatch(a) or '..' in a
           or not isinstance(h, str) or not HASH.fullmatch(h) for a, h in refs):
        raise ValueError('Invalid paper reference in editorial history')
    return refs


def external_evidence_hashes(path: Path) -> set[str]:
    refs = set()
    with closing(readonly(path)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ('editorial_history', 'card_editorial_history'):
            if table not in tables:
                continue
            for (raw,) in db.execute(f'SELECT provenance FROM {table}'):
                try:
                    value = json.loads(raw)
                except (ValueError, TypeError):
                    continue
                if isinstance(value, dict) and value.get('kind') in ('l188_card_reference_escape_v1', 'l188_card_mirror_escape_v1', 'l188_card_mirror_escape_v2'):
                    checksum = value.get('evidence_sha256')
                    if not isinstance(checksum, str) or not HASH.fullmatch(checksum):
                        raise ValueError('Invalid external evidence reference')
                    refs.add(checksum)
                if isinstance(value, dict) and value.get('kind') == 'source_macro_exact_l188_batch_v1':
                    evidence = value.get('paper_evidence')
                    if isinstance(evidence, dict) and evidence.get('format') == 'research-pinned-class-evidence-v1':
                        checksum = evidence.get('evidence_sha256')
                        if not isinstance(checksum, str) or not HASH.fullmatch(checksum):
                            raise ValueError('Invalid pinned class evidence reference')
                        refs.add(checksum)
                if isinstance(value, dict) and value.get('kind') == 'l188_incomplete_macro_restore_v1':
                    checksum = value.get('archive_sha256')
                    if not isinstance(checksum, str) or not HASH.fullmatch(checksum):
                        raise ValueError('Invalid original paper archive reference')
                    refs.add(checksum)
    return refs


def safe_copy(src: Path, dst: Path) -> None:
    if src.is_symlink() or not src.is_file():
        raise ValueError(f'Invalid input file: {src}')
    before = sha(src)
    dst.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with src.open('rb') as source, dst.open('xb') as target:
        shutil.copyfileobj(source, target)
    os.chmod(dst, 0o600)
    if sha(dst) != before or sha(src) != before:
        raise ValueError(f'Input changed during copy: {src}')


def _permitted_code(path: Path) -> bool:
    name = path.name.lower()
    return not (name.startswith('.env') or name.startswith('credentials') or 'secret' in name
                or name.endswith(('.sqlite', '.sqlite3', '.db', '.pem', '.key', '.p12', '.pfx')))


def create(backup: Path, code: Path, data: Path, cache: Path, recovered: Path,
           scans: list[Path], upstream: Path, source_snapshot: Path, handoff: Path, output: Path,
           additional_evidence: list[Path] | None = None,
           supplemental_evidence: list[Path] | None = None) -> dict:
    verify_backup(backup)
    roots = [p.resolve(strict=True) for p in (backup, code, data, cache, recovered)]
    target = output.resolve()
    if any(target == root or root in target.parents for root in roots):
        raise ValueError('Output must be outside all input directories')
    output.mkdir(mode=0o700, parents=False, exist_ok=False)

    for name in ('manifest.json', 'site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):
        safe_copy(backup / name, output / 'databases' / name)
    verify_backup(output / 'databases')
    for dirname in ('site_app', 'scripts', 'tests', 'fixtures'):
        root = code / dirname
        if dirname in ('tests', 'fixtures') and not root.exists():
            continue
        if not root.is_dir() or root.is_symlink():
            raise ValueError(f'Missing code directory: {dirname}')
        for current, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if any((Path(current) / d).is_symlink() for d in dirs):
                raise ValueError('Code directory contains a symbolic link')
            for name in files:
                src = Path(current) / name
                if _permitted_code(src):
                    safe_copy(src, output / 'code' / src.relative_to(code))
    for name in ('pyproject.toml', 'uv.lock'):
        safe_copy(code / name, output / 'code' / name)
    if (code / 'README.md').is_file():
        safe_copy(code / 'README.md', output / 'code' / 'README.md')
    bundled_script = output / 'code' / 'scripts' / Path(__file__).name
    if not bundled_script.exists():
        safe_copy(Path(__file__), bundled_script)
    safe_copy(handoff, output / 'handoff' / 'OPEN_PROBLEM_L188.md')
    safe_copy(upstream, output / 'upstream' / upstream.name)
    evidence_refs = external_evidence_hashes(output / 'databases' / 'editorial.sqlite')
    found_evidence = set()
    for path in additional_evidence or []:
        checksum = sha(path)
        if checksum not in evidence_refs or checksum in found_evidence:
            raise ValueError('Unreferenced or duplicate external evidence')
        if path.suffix.lower() not in ('.json', '.db', '.sqlite', '.archive'):
            raise ValueError('Unsupported external evidence format')
        safe_copy(path, output / 'evidence' / (checksum + path.suffix.lower()))
        found_evidence.add(checksum)
    if found_evidence != evidence_refs:
        raise ValueError('Referenced external evidence is missing')
    supplemental = set()
    for path in supplemental_evidence or []:
        if path.suffix.lower() not in ('.json', '.archive', '.xml'):
            raise ValueError('Unsupported supplemental evidence format')
        checksum = sha(path)
        if checksum in supplemental or checksum in found_evidence:
            raise ValueError('Duplicate supplemental evidence')
        safe_copy(path, output / 'supplemental-evidence' / (checksum + path.suffix.lower()))
        supplemental.add(checksum)
    if source_snapshot.is_symlink():
        raise ValueError('Research snapshot must not be a symbolic link')
    source_copy = output / 'upstream' / 'research-snapshot.sqlite'
    snapshot(source_snapshot, source_copy)
    os.chmod(source_copy, 0o600)
    with tempfile.TemporaryDirectory(prefix='l188-projection-') as temporary:
        generated = project(source_copy, Path(temporary) / 'metadata.sqlite')
        with closing(readonly(output / 'databases' / 'metadata.sqlite')) as db:
            original = json.loads(db.execute('SELECT manifest_json FROM projection_manifest').fetchone()[0])
        if generated['tables'] != original['tables']:
            raise ValueError('Research snapshot does not match the metadata projection')

    refs = evidence_references(output / 'databases' / 'editorial.sqlite')
    recovered_used = False
    for identity, checksum in sorted(refs):
        key = identity.replace('/', '_')
        matches = [(kind, root / (key + '.tex')) for kind, root in (('cache', cache), ('recovered', recovered))
                   if (root / (key + '.tex')).is_file() and not (root / (key + '.tex')).is_symlink()
                   and sha(root / (key + '.tex')) == checksum]
        if not matches:
            raise ValueError(f'Missing referenced paper: {identity} {checksum}')
        kind, src = matches[0]
        dest = output / 'papers' / kind / src.name
        if dest.exists():
            if sha(dest) != checksum:
                raise ValueError('Conflicting paper identities')
        else:
            safe_copy(src, dest)
        if kind == 'recovered':
            from scripts.research_arxiv_source_recovery_l188 import cached_evidence
            if not cached_evidence(src, identity):
                raise ValueError(f'Missing recovered paper provenance: {identity}')
            for suffix in ('.archive', '.source.json'):
                sidecar = src.with_suffix(suffix)
                if not (output / 'papers' / kind / sidecar.name).exists():
                    safe_copy(sidecar, output / 'papers' / kind / sidecar.name)
            recovered_used = True
    if recovered_used:
        for name in ('metadata.xml', 'ids.json'):
            safe_copy(recovered / name, output / 'papers' / 'recovered' / name)

    jobs, states = 0, Counter()
    for current, dirs, files in os.walk(data, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink()]
        for name in files:
            path = Path(current) / name
            if not name.endswith('.sqlite') or path.is_symlink():
                continue
            with closing(readonly(path)) as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'tasks', 'manifest'}.issubset(tables):
                continue
            dst = output / 'jobs' / path.relative_to(data)
            snapshot(path, dst)
            os.chmod(dst, 0o600)
            with closing(readonly(dst)) as db:
                states.update(dict(db.execute('SELECT state,count(*) FROM tasks GROUP BY state')))
            jobs += 1
    for path in scans:
        if path.suffix != '.sqlite':
            raise ValueError('Scan must be a SQLite database')
        dst = output / 'scans' / path.name
        snapshot(path, dst)
        os.chmod(dst, 0o600)

    files = {}
    for path in sorted(output.rglob('*')):
        if path.is_file():
            files[path.relative_to(output).as_posix()] = {'sha256': sha(path), 'bytes': path.stat().st_size}
    manifest = {'format': FORMAT, 'created_at': datetime.now(timezone.utc).isoformat(),
                'research_snapshot_matches_metadata': True,
                'external_evidence_files': len(found_evidence), 'supplemental_evidence_files': len(supplemental),
                'paper_references': len(refs), 'job_databases': jobs, 'job_states': dict(states),
                'scan_files': [path.name for path in scans], 'files': files,
                'notes': ['Four-database consistency requires all writers stopped at snapshot time.',
                          'Scans are retained as evidence and must be revalidated against restored data and code.',
                          'Contains the full private research snapshot, account and review data; no environment or API key files are included.',
                          'Pending tasks are preserved, never executed by this tool.']}
    path = output / 'bundle-manifest.json'
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    os.chmod(path, 0o600)
    verify(output)
    return {k: v for k, v in manifest.items() if k != 'files'}


def verify(bundle: Path) -> dict:
    manifest = json.loads((bundle / 'bundle-manifest.json').read_text(encoding='utf-8'))
    if manifest.get('format') != FORMAT or not isinstance(manifest.get('files'), dict):
        raise ValueError('Invalid bundle manifest')
    expected = set(manifest['files'])
    for name, info in manifest['files'].items():
        part = PurePosixPath(name)
        if part.is_absolute() or '..' in part.parts or str(part) != name:
            raise ValueError('Invalid bundle path')
        path = bundle.joinpath(*part.parts)
        if any(p.is_symlink() for p in (path, *[bundle.joinpath(*part.parts[:i]) for i in range(1, len(part.parts))])):
            raise ValueError('Symbolic link in bundle')
        if not path.is_file() or path.stat().st_size != info['bytes'] or sha(path) != info['sha256']:
            raise ValueError(f'Bundle checksum mismatch: {name}')
    actual = {p.relative_to(bundle).as_posix() for p in bundle.rglob('*') if p.is_file()}
    if actual != expected | {'bundle-manifest.json'}:
        raise ValueError('Bundle contains unlisted files')
    verify_backup(bundle / 'databases')
    for name in expected:
        if name.startswith(('jobs/', 'scans/')) and name.endswith('.sqlite'):
            with closing(readonly(bundle / name)) as db:
                if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError(f'Invalid SQLite file: {name}')
    return {k: v for k, v in manifest.items() if k != 'files'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    build = sub.add_parser('create')
    for name in ('backup', 'code', 'data', 'cache', 'recovered', 'upstream', 'source-snapshot', 'handoff', 'output'):
        build.add_argument('--' + name, type=Path, required=True)
    build.add_argument('--scan', type=Path, action='append', default=[])
    build.add_argument('--additional-evidence', type=Path, action='append', default=[])
    build.add_argument('--supplemental-evidence', type=Path, action='append', default=[])
    check = sub.add_parser('verify')
    check.add_argument('bundle', type=Path)
    args = parser.parse_args()
    result = (create(args.backup, args.code, args.data, args.cache, args.recovered,
                     args.scan, args.upstream, args.source_snapshot, args.handoff, args.output,
                     args.additional_evidence, args.supplemental_evidence)
              if args.command == 'create' else verify(args.bundle))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
