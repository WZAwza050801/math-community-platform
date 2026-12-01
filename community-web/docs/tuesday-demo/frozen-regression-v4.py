"""Copy a verified web test snapshot and run pytest without changing the live tree."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


WEB = Path(__file__).resolve().parents[2]
ROOT = WEB.parent
DEST = ROOT / '_scratch' / 'l184-web-frozen-v4'
TREES = ('site_app', 'tests', 'scripts', 'fixtures', 'news_operator', 'ops', 'docs')
FILES = ('pyproject.toml', 'uv.lock')
SAMPLE = Path('open_problem_db/public_export/sample_public_export_v0.jsonl')


def digest_tree(path: Path) -> dict[str, str]:
    return {
        item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
        for item in sorted(path.rglob('*'))
        if item.is_file() and '__pycache__' not in item.parts and '.venv' not in item.parts and item.suffix != '.pyc'
    }


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=False)
    frozen = DEST / 'community-web'
    frozen.mkdir()
    before = {}
    for name in TREES:
        source = WEB / name
        before[name] = digest_tree(source)
        shutil.copytree(source, frozen / name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        if digest_tree(source) != before[name] or digest_tree(frozen / name) != before[name]:
            raise RuntimeError(f'Source changed while copying {name}; snapshot is invalid')
    for name in FILES:
        shutil.copy2(WEB / name, frozen / name)
        if (WEB / name).read_bytes() != (frozen / name).read_bytes():
            raise RuntimeError(f'Source changed while copying {name}')
    source_sample = (ROOT / SAMPLE).resolve(strict=True)
    sample_before = hashlib.sha256(source_sample.read_bytes()).hexdigest()
    (DEST / SAMPLE).parent.mkdir(parents=True)
    shutil.copy2(source_sample, DEST / SAMPLE)
    if (hashlib.sha256(source_sample.read_bytes()).hexdigest() != sample_before or
            hashlib.sha256((DEST / SAMPLE).read_bytes()).hexdigest() != sample_before):
        raise RuntimeError('External fixture changed while copying')
    # Recheck the complete source set after all copies, not just each individual tree.
    if any(digest_tree(WEB / name) != before[name] for name in TREES):
        raise RuntimeError('Source changed during snapshot creation; do not use this snapshot')
    env = os.environ.copy()
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    for key in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'UV_PROJECT_ENVIRONMENT'):
        env.pop(key, None)
    uv = shutil.which('uv')
    if not uv:
        raise RuntimeError('uv is required to restore the snapshot environment')
    with (DEST / 'setup.log').open('w', encoding='utf-8') as log:
        subprocess.run([uv, 'sync', '--locked', '--offline', '--python', sys.executable], cwd=frozen,
                       env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    python = frozen / '.venv' / 'Scripts' / 'python.exe'
    with (DEST / 'preflight.log').open('w', encoding='utf-8') as log:
        subprocess.run([str(python), '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                        'tests/test_research_release_check_l188.py'], cwd=frozen,
                       env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    manifest = digest_tree(DEST)
    (DEST / 'manifest-before.json').write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf-8')
    started = time.time()
    with (DEST / 'pytest.log').open('w', encoding='utf-8') as log:
        result = subprocess.run([str(python), '-m', 'pytest', '-q', '-p', 'no:cacheprovider'],
                                cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT)
    after = digest_tree(frozen)
    expected = {key.removeprefix('community-web/'): value for key, value in manifest.items()
                if key.startswith('community-web/')}
    sample_key = SAMPLE.as_posix()
    sample_unchanged = (sample_key in manifest and (DEST / SAMPLE).is_file() and
                        hashlib.sha256((DEST / SAMPLE).read_bytes()).hexdigest() == manifest[sample_key])
    report = {'exit_code': result.returncode, 'seconds': round(time.time() - started, 2),
              'snapshot_unchanged': after == expected and sample_unchanged, 'external_fixture_unchanged': sample_unchanged,
              'before_count': len(expected),
              'after_count': len(after), 'snapshot': str(DEST)}
    (DEST / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report), flush=True)
    if result.returncode or after != expected or not sample_unchanged:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
