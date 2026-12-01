"""Recheck mini model and paused App copy using captured synthetic v6 responses."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'_scratch/l184-v6-cross-client-v1'
APP=OUT/'flutter'
DOCS=Path(__file__).resolve().parent


def digest(path):
    return {p.relative_to(path).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}


def main():
    saved=json.loads((OUT/'app-source-hashes.json').read_text(encoding='utf8'))
    original=ROOT/'community-mobile/app'
    mini=ROOT/'community-mobile/miniprogram'
    mini_before={name:digest(mini/name) for name in ('utils','vendor')}
    for name in ('lib','assets'):
        if digest(original/name)!=saved[name] or digest(APP/name)!=saved[name]:raise RuntimeError('App source changed')
    for name in ('pubspec.yaml','pubspec.lock','analysis_options.yaml'):
        for parent in (original,APP):
            if hashlib.sha256((parent/name).read_bytes()).hexdigest()!=saved[name]:raise RuntimeError('App configuration changed')
    env=os.environ.copy();env.update(CI='true',FLUTTER_SUPPRESS_ANALYTICS='true',
        PUB_HOSTED_URL='https://pub.flutter-io.cn',TEMP=str(OUT),TMP=str(OUT))
    node=subprocess.run(['node',str(DOCS/'cross-client-v6-mini.cjs')],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf8',errors='replace')
    if node.returncode: raise RuntimeError('Mini model failed: '+node.stderr[-4000:])
    with (DOCS/'cross-client-v6-mini-result.json').open('x',encoding='utf8') as f:
        json.dump(json.loads(node.stdout),f,ensure_ascii=False,indent=2)
    flutter=subprocess.run([r'C:\DevToolchain\Flutter\bin\flutter.bat','test','--no-pub','--concurrency=1',
                            '--reporter','expanded','test/cross_client_v6_test.dart'],cwd=APP,env=env,
                           capture_output=True,text=True,encoding='utf8',errors='replace',timeout=300)
    (DOCS/'cross-client-v6-flutter.log').write_text(flutter.stdout+flutter.stderr,encoding='utf8')
    if flutter.returncode: raise RuntimeError('Flutter failed: '+(flutter.stdout+flutter.stderr)[-5000:])
    for name in ('lib','assets'):
        if digest(original/name)!=saved[name] or digest(APP/name)!=saved[name]:raise RuntimeError('App source changed during test')
    for name in ('pubspec.yaml','pubspec.lock','analysis_options.yaml'):
        for parent in (original,APP):
            if hashlib.sha256((parent/name).read_bytes()).hexdigest()!=saved[name]:raise RuntimeError('App configuration changed during test')
    if {name:digest(mini/name) for name in ('utils','vendor')} != mini_before:raise RuntimeError('Mini source changed during test')
    print('Mini-program four-state reading passed; isolated Flutter 12 tests passed; source hashes unchanged.')

if __name__=='__main__': main()
