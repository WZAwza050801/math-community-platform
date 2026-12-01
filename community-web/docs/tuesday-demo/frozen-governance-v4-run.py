"""Run governance checks on an isolated copy of the tested demo code."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

spec = importlib.util.spec_from_file_location('frozen_journey', Path(__file__).with_name('frozen-journey-v4-run.py'))
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)
TARGET = common.ROOT / '_scratch/l184-frozen-governance-v4'


def main():
    expected = json.loads((common.DEMO / 'code-sha256.json').read_text(encoding='utf-8'))
    if common.hashes(common.SNAPSHOT / 'site_app') != expected or common.hashes(common.DEMO / 'code/site_app') != expected:
        raise RuntimeError('Snapshot or demo code does not match its recorded manifest')
    TARGET.mkdir(parents=True, exist_ok=False)
    shutil.copytree(common.SNAPSHOT / 'site_app', TARGET / 'site_app',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    if common.hashes(TARGET / 'site_app') != expected:
        raise RuntimeError('Governance code copy did not match demo')
    docs = TARGET / 'docs/tuesday-demo'
    docs.mkdir(parents=True)
    for name in ('governance-browser-run.py', 'governance-browser-steps.py'):
        shutil.copy2(common.SNAPSHOT / 'docs/tuesday-demo' / name, docs / name)
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_')):
            env.pop(key, None)
    env.update(PYTHONPATH=str(TARGET), PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1',
               GOVERNANCE_BROWSER_RUN='v4')
    result = subprocess.run([sys.executable, str(docs / 'governance-browser-run.py')], cwd=TARGET,
                            env=env, capture_output=True, text=True, encoding='utf-8', timeout=300)
    if result.returncode:
        raise RuntimeError('Isolated governance journey failed:\n' + result.stderr[-10000:])
    if common.hashes(TARGET / 'site_app') != expected or common.hashes(common.DEMO / 'code/site_app') != expected:
        raise RuntimeError('Governance or demo code changed during the test')
    for artifact in sorted(docs.glob('governance-browser-v4-*')):
        with artifact.open('rb') as src, (common.EVIDENCE / artifact.name).open('xb') as dst:
            shutil.copyfileobj(src, dst)
    print(result.stdout.strip())


if __name__ == '__main__':
    main()
