"""Freeze tested v6 plus exactly the three L184-GS files and run the full suite."""
import hashlib,json,os,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OLD=ROOT/'_scratch/l184-web-frozen-v6';DEST=ROOT/'_scratch/l184-web-frozen-v7';TEMP=ROOT/'_scratch/l184-v7-temp'
FILES=('site_app/public_catalog_l184.py','site_app/templates/public_catalog_detail.html','tests/test_public_catalog_l184.py')
SAMPLE=Path('open_problem_db/public_export/sample_public_export_v0.jsonl')

def digest_tree(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.venv' not in p.parts and '.pytest_cache' not in p.parts and p.suffix!='.pyc'}

def main():
    result=json.loads((OLD/'result-rerun.json').read_text(encoding='utf8'))
    if result.get('exit_code')!=0 or not result.get('snapshot_unchanged'):raise RuntimeError('v6 regression incomplete')
    manifest=json.loads((OLD/'manifest-before.json').read_text(encoding='utf8'))
    expected={k.removeprefix('community-web/'):v for k,v in manifest.items() if k.startswith('community-web/')}
    if digest_tree(OLD/'community-web')!=expected:raise RuntimeError('v6 source mismatch')
    if hashlib.sha256((OLD/SAMPLE).read_bytes()).hexdigest()!=manifest[SAMPLE.as_posix()]:raise RuntimeError('v6 fixture mismatch')
    before={n:hashlib.sha256((ROOT/'community-web'/n).read_bytes()).hexdigest() for n in FILES}
    if DEST.exists() or TEMP.exists():raise RuntimeError('refuse to replace existing snapshot')
    DEST.mkdir();TEMP.mkdir();frozen=DEST/'community-web'
    shutil.copytree(OLD/'community-web',frozen,ignore=shutil.ignore_patterns('.venv','__pycache__','.pytest_cache','*.pyc'))
    sample=DEST/SAMPLE;sample.parent.mkdir(parents=True);shutil.copy2(OLD/SAMPLE,sample)
    for n in FILES:shutil.copy2(ROOT/'community-web'/n,frozen/n)
    if before!={n:hashlib.sha256((ROOT/'community-web'/n).read_bytes()).hexdigest() for n in FILES}:raise RuntimeError('source changed during copy')
    expected.update(before)
    if digest_tree(frozen)!=expected:raise RuntimeError('unexpected snapshot difference')
    env=os.environ.copy()
    for k in list(env):
        if k.startswith(('PILOT_','PROBLEM_','EDITORIAL_','PUBLIC_RESEARCH_')) or k in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','UV_PROJECT_ENVIRONMENT'):env.pop(k,None)
    system=TEMP/'system';system.mkdir();env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',TEMP=str(system),TMP=str(system))
    with (DEST/'setup.log').open('x',encoding='utf8') as log:
        subprocess.run([shutil.which('uv'),'sync','--locked','--offline','--python',str(ROOT/'community-web/.venv/Scripts/python.exe')],cwd=frozen,env=env,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
    if digest_tree(frozen)!=expected:raise RuntimeError('source changed during setup')
    (DEST/'manifest-before.json').write_text(json.dumps({'files':expected,'sample_sha256':manifest[SAMPLE.as_posix()],'patch_files':FILES},indent=2,sort_keys=True),encoding='utf8')
    started=time.time()
    with (DEST/'pytest.log').open('x',encoding='utf8') as log:
        test=subprocess.run([str(frozen/'.venv/Scripts/python.exe'),'-m','pytest','-q','-p','no:cacheprovider','--basetemp',str(TEMP/'pytest')],cwd=frozen,env=env,stdout=log,stderr=subprocess.STDOUT)
    unchanged=digest_tree(frozen)==expected and hashlib.sha256(sample.read_bytes()).hexdigest()==manifest[SAMPLE.as_posix()]
    report={'exit_code':test.returncode,'seconds':round(time.time()-started,2),'snapshot_unchanged':unchanged,'source_count':len(expected),'patch_files':FILES,'source_base':'v6 passed regression','temp':str(TEMP)}
    (DEST/'result.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(report),flush=True)
    if test.returncode or not unchanged:raise SystemExit(1)
if __name__=='__main__':main()
