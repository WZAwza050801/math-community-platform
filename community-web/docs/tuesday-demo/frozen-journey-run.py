"""Run the existing guarded journey on an isolated copy of the tested demo code."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = ROOT / '_scratch/l184-web-frozen-v2/community-web'
TARGET = ROOT / '_scratch/l184-frozen-journey-v3'
DEMO = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v2'
EVIDENCE = Path(__file__).resolve().parent


def hashes(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and p.suffix != '.pyc'}


def main():
    expected = json.loads((DEMO / 'code-sha256.json').read_text(encoding='utf-8'))
    if hashes(SNAPSHOT / 'site_app') != expected or hashes(DEMO / 'code/site_app') != expected:
        raise RuntimeError('Snapshot or demo code does not match its recorded manifest')
    TARGET.mkdir(parents=True, exist_ok=False)
    shutil.copytree(SNAPSHOT / 'site_app', TARGET / 'site_app',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    if hashes(TARGET / 'site_app') != expected:
        raise RuntimeError('Journey code copy did not match demo')
    docs = TARGET / 'docs/tuesday-demo'
    docs.mkdir(parents=True)
    for name in ('guarded-journey-run.py', 'guarded-journey-browser.py'):
        shutil.copy2(SNAPSHOT / 'docs/tuesday-demo' / name, docs / name)
    browser = docs / 'guarded-journey-browser.py'
    source = browser.read_text(encoding='utf-8')
    old = "            problem_text = reviewer.locator('main').inner_text()"
    new = ("            reviewer.wait_for_url('**/problems/' + UID)\n"
           "            reviewer.locator('#research-recheck-status').wait_for(state='attached')\n"
           "            reviewer.locator('#research-recheck-status').wait_for(state='hidden')\n"
           "            reviewer.locator('.problem-header h1').wait_for(state='visible')\n" + old)
    if source.count(old) != 1:
        raise RuntimeError('Unexpected browser fixture; refusing to patch')
    browser.write_text(source.replace(old, new), encoding='utf-8', newline='')
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_')):
            env.pop(key, None)
    env.update(PYTHONPATH=str(TARGET), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               GUARDED_JOURNEY_RUN='v18')
    result = subprocess.run([sys.executable, str(docs / 'guarded-journey-run.py')],
                            cwd=TARGET, env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
    if result.returncode:
        raise RuntimeError('Isolated browser journey failed:\n' + result.stderr[-10000:])
    if hashes(TARGET / 'site_app') != expected or hashes(DEMO / 'code/site_app') != expected:
        raise RuntimeError('Journey or demo code changed during the test')
    for artifact in sorted(docs.glob('guarded-journey-v18-*')):
        with artifact.open('rb') as src, (EVIDENCE / artifact.name).open('xb') as dst:
            shutil.copyfileobj(src, dst)
    print(result.stdout.strip())


if __name__ == '__main__':
    main()
