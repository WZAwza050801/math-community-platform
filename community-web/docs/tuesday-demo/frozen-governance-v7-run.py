"""Run governance checks on a separate online backup of the live v6 demo."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
SNAPSHOT=ROOT/'_scratch/l184-web-frozen-v6/community-web'
DEMO=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
TARGET=ROOT/'_scratch/l184-frozen-governance-v7'
EVIDENCE=Path(__file__).resolve().parent


def hashes(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}


def main():
    expected=json.loads((DEMO/'code-sha256.json').read_text(encoding='utf8'))
    if hashes(SNAPSHOT/'site_app')!=expected or hashes(DEMO/'code/site_app')!=expected:
        raise RuntimeError('Live or frozen site code differs from tested manifest')
    TARGET.mkdir(parents=True,exist_ok=False)
    shutil.copytree(SNAPSHOT/'site_app',TARGET/'site_app',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if hashes(TARGET/'site_app')!=expected: raise RuntimeError('Code copy differs from tested manifest')
    docs=TARGET/'docs/tuesday-demo';docs.mkdir(parents=True)
    for name in ('governance-browser-run.py','governance-browser-steps.py'):
        shutil.copy2(SNAPSHOT/'docs/tuesday-demo'/name,docs/name)
    steps=docs/'governance-browser-steps.py'
    browser_source=steps.read_text(encoding='utf8')
    browser_source=browser_source.replace('def login(page, handle):', 'MEASUREMENTS = []\n\ndef login(page, handle):')
    browser_source=browser_source.replace('    page.screenshot(path=str(path), full_page=False)',
        "    MEASUREMENTS.append({'width':width,'label':label,**page.evaluate(\"({viewport:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})\")})\n    page.screenshot(path=str(path), full_page=False)")
    browser_source=browser_source.replace("return {'browser': 'Chrome headless', 'widths': records, 'scope': 'isolated synthetic governance'}",
        "return {'browser': 'Chrome headless', 'widths': records, 'measurements': MEASUREMENTS, 'scope': 'isolated synthetic governance'}")
    steps.write_text(browser_source,encoding='utf8')
    runner=docs/'governance-browser-run.py'
    source=runner.read_text(encoding='utf8')
    old="MathCommunityDemo/L184-tuesday-demo/demo-restore-v2"
    if source.count(old)!=1 or source.count('    verify(source)')!=1:
        raise RuntimeError('Unexpected runner source; refusing adaptation')
    source=source.replace(old,'MathCommunityDemo/L184-guarded-demo-v6').replace('    verify(source)\n','')
    needle="    password = secrets.token_urlsafe(20)"
    if source.count(needle)!=1: raise RuntimeError('Unexpected runner backup structure')
    source=source.replace(needle,"    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):\n"
        "        with closing(sqlite3.connect(target / name)) as checked:\n"
        "            if checked.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':\n"
        "                raise RuntimeError('Copied database failed integrity check')\n"+needle)
    source=source.replace("        password_hash = hash_password(password, secrets.token_hex(16))",
                          "        db.execute('DELETE FROM sessions')\n        password_hash = hash_password(password, secrets.token_hex(16))")
    source=source.replace("observations['source_bundle'] = 'verified-v53-restore-v2'", "observations['source_bundle'] = 'online-v6-sqlite-backups'")
    runner.write_text(source,encoding='utf8')
    env=os.environ.copy()
    for key in list(env):
        if key.startswith(('PILOT_','PROBLEM_','EDITORIAL_','PUBLIC_RESEARCH_')):env.pop(key,None)
    env.update(PYTHONPATH=str(TARGET),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',GOVERNANCE_BROWSER_RUN='v7')
    result=subprocess.run([sys.executable,str(runner)],cwd=TARGET,env=env,capture_output=True,text=True,encoding='utf8',timeout=300)
    if result.returncode: raise RuntimeError('Isolated governance failed:\n'+result.stderr[-10000:])
    if hashes(TARGET/'site_app')!=expected or hashes(DEMO/'code/site_app')!=expected:
        raise RuntimeError('Governance or demo code changed during the test')
    for artifact in sorted(docs.glob('governance-browser-v7-*')):
        with artifact.open('rb') as src,(EVIDENCE/artifact.name).open('xb') as dst:shutil.copyfileobj(src,dst)
    print(result.stdout.strip())

if __name__=='__main__':main()
