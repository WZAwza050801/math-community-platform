"""Resume the already copied v6 snapshot after choosing the project's Python 3.12."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / '_scratch/l184-web-frozen-v6'
FROZEN = DEST / 'community-web'
SAMPLE = Path('open_problem_db/public_export/sample_public_export_v0.jsonl')
PYTHON = ROOT / 'community-web/.venv/Scripts/python.exe'


def digest_tree(path):
    return {item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
            for item in sorted(path.rglob('*')) if item.is_file() and '__pycache__' not in item.parts
            and '.venv' not in item.parts and item.suffix != '.pyc'}


def main():
    if not (DEST / 'setup.log').is_file() or (DEST / 'manifest-before.json').exists() or (DEST / 'result.json').exists():
        raise RuntimeError('Snapshot is not the interrupted v6 setup')
    if 'pillow-13.0.0-cp313' not in (DEST / 'setup.log').read_text(encoding='utf8'):
        raise RuntimeError('Unexpected setup failure; do not resume')
    version = subprocess.check_output([str(PYTHON), '-c', 'import sys; print(sys.version_info[:2])'], text=True).strip()
    if version != '(3, 12)':
        raise RuntimeError('Project interpreter is not Python 3.12')
    source_before = digest_tree(FROZEN)
    sample = DEST / SAMPLE
    sample_before = hashlib.sha256(sample.read_bytes()).hexdigest()
    env = os.environ.copy()
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    for key in ('PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV', 'UV_PROJECT_ENVIRONMENT'):
        env.pop(key, None)
    with (DEST / 'setup-resume.log').open('x', encoding='utf8') as log:
        subprocess.run([shutil.which('uv'), 'sync', '--locked', '--offline', '--python', str(PYTHON)],
                       cwd=FROZEN, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)
    python = FROZEN / '.venv/Scripts/python.exe'
    with (DEST / 'preflight.log').open('x', encoding='utf8') as log:
        subprocess.run([str(python), '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                        'tests/test_research_release_check_l188.py'], cwd=FROZEN,
                       env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    if digest_tree(FROZEN) != source_before or hashlib.sha256(sample.read_bytes()).hexdigest() != sample_before:
        raise RuntimeError('Snapshot changed during setup')
    manifest = digest_tree(DEST)
    (DEST / 'manifest-before.json').write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding='utf8')
    started = time.time()
    with (DEST / 'pytest.log').open('x', encoding='utf8') as log:
        result = subprocess.run([str(python), '-m', 'pytest', '-q', '-p', 'no:cacheprovider'],
                                cwd=FROZEN, env=env, stdout=log, stderr=subprocess.STDOUT)
    unchanged = digest_tree(FROZEN) == source_before and hashlib.sha256(sample.read_bytes()).hexdigest() == sample_before
    report = {'exit_code':result.returncode,'seconds':round(time.time()-started,2),
              'snapshot_unchanged':unchanged,'external_fixture_unchanged':unchanged,
              'before_count':len(source_before),'after_count':len(digest_tree(FROZEN)),
              'snapshot':str(DEST),'python':'3.12','resumed_after_python_313_cache_miss':True}
    (DEST / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report), flush=True)
    if result.returncode or not unchanged:
        raise SystemExit(1)

if __name__ == '__main__':
    main()
