"""Rerun the unchanged v6 snapshot using a new D: temporary directory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / '_scratch/l184-web-frozen-v6'
FROZEN = DEST / 'community-web'
TEMP = ROOT / '_scratch/l184-v6-temp-r1'
SAMPLE = Path('open_problem_db/public_export/sample_public_export_v0.jsonl')


def digest_tree(path):
    return {item.relative_to(path).as_posix(): hashlib.sha256(item.read_bytes()).hexdigest()
            for item in sorted(path.rglob('*')) if item.is_file() and '__pycache__' not in item.parts
            and '.venv' not in item.parts and item.suffix != '.pyc'}


def main():
    first = json.loads((DEST / 'result.json').read_text(encoding='utf8'))
    if first['exit_code'] == 0 or not first['snapshot_unchanged']:
        raise RuntimeError('Unexpected original result')
    original_log = (DEST / 'pytest.log').read_text(encoding='utf8')
    if original_log.count('database or disk is full') < 2:
        raise RuntimeError('Original failures do not match the disk condition')
    manifest = json.loads((DEST / 'manifest-before.json').read_text(encoding='utf8'))
    expected = {key.removeprefix('community-web/'): value for key,value in manifest.items()
                if key.startswith('community-web/')}
    if digest_tree(FROZEN) != expected:
        raise RuntimeError('Frozen source changed since original test')
    sample = DEST / SAMPLE
    if hashlib.sha256(sample.read_bytes()).hexdigest() != manifest[SAMPLE.as_posix()]:
        raise RuntimeError('Frozen fixture changed')
    base = TEMP / 'full'
    system_temp = TEMP / 'system'
    if base.exists() or system_temp.exists() or (DEST / 'result-rerun.json').exists():
        raise RuntimeError('Rerun target already exists')
    system_temp.mkdir()
    env = os.environ.copy()
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               TEMP=str(system_temp), TMP=str(system_temp))
    for key in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','UV_PROJECT_ENVIRONMENT'):
        env.pop(key,None)
    start = time.time()
    with (DEST / 'pytest-rerun.log').open('x',encoding='utf8') as log:
        result = subprocess.run([str(FROZEN / '.venv/Scripts/python.exe'),'-m','pytest','-q','-p','no:cacheprovider',
                                 '--basetemp',str(base)], cwd=FROZEN, env=env, stdout=log, stderr=subprocess.STDOUT)
    unchanged = digest_tree(FROZEN) == expected and hashlib.sha256(sample.read_bytes()).hexdigest() == manifest[SAMPLE.as_posix()]
    report = {'exit_code':result.returncode,'seconds':round(time.time()-start,2),'snapshot_unchanged':unchanged,
              'external_fixture_unchanged':unchanged,'before_count':len(expected),'after_count':len(digest_tree(FROZEN)),
              'snapshot':str(DEST),'temp':str(TEMP),'reason':'original temporary drive reported disk full'}
    (DEST / 'result-rerun.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps(report),flush=True)
    if result.returncode or not unchanged: raise SystemExit(1)

if __name__=='__main__': main()
