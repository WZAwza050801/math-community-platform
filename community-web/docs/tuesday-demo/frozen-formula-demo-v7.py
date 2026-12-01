"""Prepare or serve an isolated local demo from the fully tested v7 snapshot."""
from contextlib import closing
import hashlib,json,os,secrets,shutil,sqlite3,subprocess,sys
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[3]
SNAPSHOT=ROOT/'_scratch/l184-web-frozen-v7'
FROZEN=SNAPSHOT/'community-web'
PARENT=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo'
SOURCE=PARENT/'L184-guarded-demo-v6'
TARGET=PARENT/'L184-formula-demo-v7'
HOST='127.0.0.6';PORT=18971

def hashes(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and '.venv' not in p.parts and '.pytest_cache' not in p.parts and p.suffix!='.pyc'}

def verified():
    result=json.loads((SNAPSHOT/'result.json').read_text(encoding='utf8'))
    manifest=json.loads((SNAPSHOT/'manifest-before.json').read_text(encoding='utf8'))
    if result.get('exit_code')!=0 or result.get('snapshot_unchanged') is not True:raise RuntimeError('v7 regression has not passed')
    if hashes(FROZEN)!=manifest['files']:raise RuntimeError('v7 frozen files do not match the tested manifest')
    sample=SNAPSHOT/'open_problem_db/public_export/sample_public_export_v0.jsonl'
    if hashlib.sha256(sample.read_bytes()).hexdigest()!=manifest['sample_sha256']:raise RuntimeError('v7 sample changed')
    env=os.environ.copy()
    for key in ('PYTHONPATH','PYTHONHOME','VIRTUAL_ENV','UV_PROJECT_ENVIRONMENT'):env.pop(key,None)
    subprocess.run([shutil.which('uv'),'sync','--locked','--offline','--check'],cwd=FROZEN,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=60)
    return {k.removeprefix('site_app/'):v for k,v in manifest['files'].items() if k.startswith('site_app/')}

def probe(ca):
    with httpx.Client(verify=str(ca),trust_env=False,timeout=5,follow_redirects=False) as client:
        r=client.get('https://127.0.0.1:18970/api/public/cards/OP-000001')
        if r.status_code!=200 or 'no-store' not in r.headers.get('cache-control','').lower():raise RuntimeError('v6 read-only publication service unavailable')
        if r.json().get('problem_id')!='OP-000001':raise RuntimeError('unexpected prototype result')

def prepare():
    expected=verified();source=SOURCE.resolve(strict=True);target=TARGET.resolve()
    if source==target or source in target.parents or target in source.parents:raise RuntimeError('source and target must be separate')
    probe(source/'prototype-cert.pem')
    target.mkdir(exist_ok=False);code=target/'code';code.mkdir()
    shutil.copytree(FROZEN/'site_app',code/'site_app',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    if hashes(code/'site_app')!=expected:raise RuntimeError('code copy mismatch')
    (target/'code-sha256.json').write_text(json.dumps(expected,sort_keys=True,indent=2),encoding='utf8')
    for name in ('site.sqlite','editorial.sqlite','metadata.sqlite','reviews.sqlite'):
        with closing(sqlite3.connect((source/name).as_uri()+'?mode=ro',uri=True)) as old:
            with closing(sqlite3.connect(target/name)) as new:
                old.backup(new)
                if new.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('copied database failed integrity check')
    sys.path.insert(0,str(FROZEN));from site_app.db import hash_password
    accounts={'demo-author':['archive_editor'],'demo-reader':[],'demo-reviewer':['archive_editor'],'demo-staff':['staff'],'demo-outsider':[],'demo-unverified':[]}
    password,secret=secrets.token_urlsafe(20),secrets.token_urlsafe(48)
    with sqlite3.connect(target/'site.sqlite') as db:
        if {r[0] for r in db.execute('SELECT handle FROM users')}!=set(accounts):raise RuntimeError('unexpected account set')
        db.execute('DELETE FROM sessions');db.execute('UPDATE email_tokens SET consumed=1')
        for name,roles in accounts.items():db.execute('UPDATE users SET password_hash=?,roles=? WHERE handle=?',(hash_password(password,secrets.token_hex(16)),json.dumps(roles),name))
        if db.execute("SELECT topic_premod,reply_premod FROM communities WHERE slug='research-problems'").fetchone()!=(1,1):raise RuntimeError('moderation config mismatch')
    shutil.copy2(source/'prototype-cert.pem',target/'prototype-cert.pem')
    subprocess.run([r'C:\DevToolchain\Git\usr\bin\openssl.exe','req','-x509','-newkey','rsa:2048','-nodes','-days','14','-keyout',str(target/'localhost-key.pem'),'-out',str(target/'localhost-cert.pem'),'-subj','/CN='+HOST,'-addext','subjectAltName=IP:'+HOST],check=True,capture_output=True)
    (target/'local-credentials.json').write_text(json.dumps({'password':password,'session_secret':secret,'accounts':[{'email':n+'@example.invalid','roles':r} for n,r in accounts.items()]},ensure_ascii=False,indent=2),encoding='utf8')
    print('Prepared independent v7 demo:',target)

def serve():
    import uvicorn
    expected=verified();target=TARGET.resolve(strict=True)
    if hashes(target/'code/site_app')!=expected or json.loads((target/'code-sha256.json').read_text(encoding='utf8'))!=expected:raise RuntimeError('demo code mismatch')
    probe(target/'prototype-cert.pem');private=json.loads((target/'local-credentials.json').read_text(encoding='utf8'))
    for key in list(os.environ):
        if key.startswith(('PILOT_','PROBLEM_','EDITORIAL_','PUBLIC_RESEARCH_')):os.environ.pop(key,None)
    os.environ.update({'SITE_ENV':'staging','DEMO_FIXTURES':'0','PROBLEM_RESEARCH_ACCESS':'campus','PROBLEM_RESEARCH_ROLE_GUARD':'1','COMMUNITY_DB':str(target/'site.sqlite'),'PROBLEM_EDITORIAL_DB':str(target/'editorial.sqlite'),'PROBLEM_METADATA_DB':str(target/'metadata.sqlite'),'PROBLEM_REVIEW_DB':str(target/'reviews.sqlite'),'SESSION_SECRET':private['session_secret'],'PUBLIC_ORIGIN':f'https://{HOST}:{PORT}','PUBLIC_RESEARCH_EXPERIMENT':'1','PUBLIC_RESEARCH_PORT':'18970','PUBLIC_RESEARCH_CA_FILE':str(target/'prototype-cert.pem')})
    sys.path.insert(0,str(target/'code'));from site_app.internal_archive import app
    uvicorn.run(app,host=HOST,port=PORT,ssl_certfile=str(target/'localhost-cert.pem'),ssl_keyfile=str(target/'localhost-key.pem'),proxy_headers=False,access_log=False,log_level='warning')
if __name__=='__main__':
    if sys.argv[1:]==['prepare']:prepare()
    elif sys.argv[1:]==['serve']:serve()
    else:raise SystemExit('Usage: frozen-formula-demo-v7.py prepare|serve')
