import hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[3]
snapshot=root/'_scratch/l184-web-frozen-v6/community-web'
demo=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
target=root/'_scratch/l184-frozen-journey-v7'
evidence=Path(__file__).resolve().parent

def hashes(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}

def main():
    expected=json.loads((demo/'code-sha256.json').read_text(encoding='utf8'))
    if hashes(snapshot/'site_app')!=expected or hashes(demo/'code/site_app')!=expected: raise RuntimeError('v6 code manifest mismatch')
    target.mkdir(parents=True,exist_ok=False)
    shutil.copytree(snapshot/'site_app',target/'site_app',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if hashes(target/'site_app')!=expected:raise RuntimeError('site copy mismatch')
    docs=target/'docs/tuesday-demo';docs.mkdir(parents=True)
    for name in ('guarded-journey-run.py','guarded-journey-browser.py'):shutil.copy2(snapshot/'docs/tuesday-demo'/name,docs/name)
    browser=docs/'guarded-journey-browser.py'; browser_source=browser.read_text(encoding='utf8')
    old="            problem_text = reviewer.locator('main').inner_text()"
    if browser_source.count(old)!=1: raise RuntimeError('unexpected browser script')
    browser_source=browser_source.replace(old,"            reviewer.locator(f'a[href=\"/internal/editorial/{UID}\"]').first.wait_for(state='visible')\n"+old)
    browser.write_text(browser_source,encoding='utf8')
    runner=docs/'guarded-journey-run.py';source=runner.read_text(encoding='utf8')
    for needle in ('MathCommunityDemo/L184-tuesday-demo/demo-restore-v2','    verify(source)\n','    password = secrets.token_urlsafe(20)'):
        if source.count(needle)!=1:raise RuntimeError('unexpected original runner')
    source=source.replace('MathCommunityDemo/L184-tuesday-demo/demo-restore-v2','MathCommunityDemo/L184-guarded-demo-v6').replace('    verify(source)\n','')
    source=source.replace('    password = secrets.token_urlsafe(20)',"    for name in ('site.sqlite', 'editorial.sqlite', 'metadata.sqlite', 'reviews.sqlite'):\n        with closing(sqlite3.connect(target / name)) as checked:\n            if checked.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':\n                raise RuntimeError('Copied database failed integrity check')\n    password = secrets.token_urlsafe(20)")
    source=source.replace("    with sqlite3.connect(target / 'site.sqlite') as db:\n        for handle", "    with sqlite3.connect(target / 'site.sqlite') as db:\n        db.execute('DELETE FROM sessions')\n        for handle")
    source=source.replace("observations['source_bundle'] = 'verified-v53-restore-v2'", "observations['source_bundle'] = 'online-v6-sqlite-backups'")
    runner.write_text(source,encoding='utf8')
    env=os.environ.copy()
    for key in list(env):
        if key.startswith(('PILOT_','PROBLEM_','EDITORIAL_','PUBLIC_RESEARCH_')):env.pop(key,None)
    env.update(PYTHONPATH=str(target),PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',GUARDED_JOURNEY_RUN='v10002')
    result=subprocess.run([str(snapshot/'.venv/Scripts/python.exe'),str(runner)],cwd=target,env=env,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=240)
    if result.returncode: raise RuntimeError('Isolated v6 journey failed:\n'+result.stderr[-8000:])
    if hashes(target/'site_app')!=expected or hashes(demo/'code/site_app')!=expected:raise RuntimeError('site code changed during run')
    for artifact in sorted(docs.glob('guarded-journey-v10002-*')):
        with artifact.open('rb') as src,(evidence/('frozen-research-v7-'+artifact.name.removeprefix('guarded-journey-v10002-'))).open('xb') as dst:shutil.copyfileobj(src,dst)
    print(result.stdout.strip())
if __name__=='__main__':main()
