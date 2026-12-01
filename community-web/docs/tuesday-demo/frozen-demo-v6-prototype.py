"""Prepare/serve only the separate local synthetic publication prototype for v6."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
BUNDLE = ROOT / '_scratch/l184-prototype-demo-v1'
SOURCE = BUNDLE / 'source'
TARGET = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-guarded-demo-v6'
CLUSTER = Path(r'D:\l184-postgresql-isolated-v1\cluster-v39')
OWNER_URL = 'postgresql+psycopg://l184@127.0.0.1:25439/aimath_l184_public_demo_v6'
RUNTIME_ROLE = 'l184_demo_runtime_v6'
RUNTIME_URL = 'postgresql+psycopg://' + RUNTIME_ROLE + '@127.0.0.1:25439/aimath_l184_public_demo_v6'


def check_source():
    expected = json.loads((BUNDLE / 'source-sha256.json').read_text(encoding='utf8'))
    actual = {p.relative_to(SOURCE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(SOURCE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts
              and '.venv' not in p.parts and p.suffix != '.pyc'}
    if actual != expected:
        raise RuntimeError('Frozen prototype source changed')
    expected_packages = set((BUNDLE / 'requirements-frozen-v2.txt').read_text(encoding='utf-8-sig').splitlines())
    result = subprocess.run(['uv', 'pip', 'freeze', '--python', sys.executable], capture_output=True,
                            text=True, encoding='utf8', check=True, timeout=60)
    if set(result.stdout.splitlines()) != expected_packages:
        raise RuntimeError('Prototype Python environment differs from recorded dependencies')


def prepare():
    from sqlalchemy import create_engine, inspect, text
    check_source()
    if not (TARGET / 'local-credentials.json').is_file() or (TARGET / 'prototype-prepared.json').exists():
        raise RuntimeError('Separate demo is absent or prototype is already prepared')
    engine = create_engine(OWNER_URL)
    with engine.connect() as conn:
        if conn.execute(text('show cluster_name')).scalar_one() != 'l184-demo-public-v1':
            raise RuntimeError('Wrong PostgreSQL cluster name')
        if Path(conn.execute(text('show data_directory')).scalar_one()).resolve() != CLUSTER.resolve():
            raise RuntimeError('Wrong PostgreSQL data directory')
        if inspect(conn).get_table_names():
            raise RuntimeError('Synthetic demo database is not empty')
        if conn.execute(text('SELECT 1 FROM pg_roles WHERE rolname=:r'), {'r':RUNTIME_ROLE}).first():
            raise RuntimeError('Synthetic demo role already exists')
    env = os.environ.copy()
    env['DATABASE_URL'] = OWNER_URL
    subprocess.run([sys.executable, '-m', 'alembic', '-c', str(SOURCE / 'apps/api/alembic.ini'), 'upgrade', 'head'],
                   cwd=SOURCE / 'apps/api', env=env, check=True, timeout=120)
    with engine.begin() as conn:
        conn.execute(text(f'CREATE ROLE {RUNTIME_ROLE} LOGIN NOINHERIT'))
        conn.execute(text(f'GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE}'))
        conn.execute(text(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO {RUNTIME_ROLE}'))
        conn.execute(text(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO {RUNTIME_ROLE}'))
        conn.execute(text(f'REVOKE DELETE ON public.card_versions,public.card_review_bindings,'
                          f'public.public_card_revisions,public.public_card_withdrawals FROM {RUNTIME_ROLE}'))
        conn.execute(text(f'REVOKE INSERT,UPDATE,DELETE ON public.alembic_version FROM {RUNTIME_ROLE}'))
        conn.execute(text(f'GRANT EXECUTE ON FUNCTION public.ai_math_lock_publication_history() TO {RUNTIME_ROLE}'))
    os.environ['DATABASE_URL'] = RUNTIME_URL
    os.environ['AI_MATH_EXPERIMENT_PUBLICATION'] = '1'
    sys.path.insert(0, str(SOURCE / 'apps/api'))
    from sqlalchemy.orm import Session
    from fastapi.testclient import TestClient
    from app import cardjson
    from app.authorization import RoleGrant, identity_key
    from app.models import Card
    from app.oidc_sessions import SessionRow, _hash_token
    from app.main import app
    card = json.loads((SOURCE / 'data/gold_set/OP-000001.json').read_text(encoding='utf8'))
    card['identity'].update(title='演示题：加法结合律', aliases=['Synthetic associativity demo'])
    card['statements']['original'].update(text='演示：对于整数 a、b、c，加法满足结合律。',
        latex='(a+b)+c=a+(b+c)',source_id='synthetic-source',source_location='合成示例')
    card['statements']['normalized'].update(text='演示：验证整数加法结合律。',latex='(a+b)+c=a+(b+c)',
        assumptions=['a、b、c 为整数'],quantified_objects=['整数 a、b、c'])
    card['statements']['reader_summary'].update(one_sentence='这是仅供私有演示的合成题卡。',
        short_background='内容与审校账号均为测试数据。',why_it_matters='用于验证版本读取。')
    card['provenance'].update(original_proposer=['合成示例'],original_work='合成测试来源',
        exact_citation='合成测试来源',source_urls=['https://example.invalid/synthetic'])
    card['classification'].update(primary_domain='number-theory',secondary_domains=[],topics=['合成演示'],
        problem_types=[],expected_output_types=[],mathematical_objects=[])
    card['open_status'].update(status='status_uncertain',human_verified=False)
    for item in card['open_status']['supporting_evidence'] + card['open_status']['contradicting_evidence']:
        item.update(description='合成证据，仅供演示',source_id='synthetic-source',
                    source_location='合成示例',url='https://example.invalid/synthetic')
    card['publication']['visibility'] = 'public'
    if cardjson.schema_errors(card): raise RuntimeError('Synthetic card failed schema validation')
    tokens = {role:secrets.token_urlsafe(32) for role in ('reviewer','admin')}
    issuer = 'https://synthetic-demo.example.invalid'
    now = int(time.time())
    with Session(engine) as db:
        db.add(Card(problem_id=card['problem_id'],card_json='{}',version=1))
        db.flush()
        cardjson.write_snapshot(db,db.get(Card,card['problem_id']),card,version=1,
                                changed_by='synthetic-fixture',reason='synthetic demo')
        for role,token in tokens.items():
            db.add(SessionRow(session_hash=_hash_token(token),issuer=issuer,subject=role,
                              created_at=now-1,expires_at=now+600))
            db.add(RoleGrant(identity_hash=identity_key(issuer,role),role=role))
        db.commit()
    with TestClient(app) as client:
        pid = card['problem_id']
        review = client.post('/api/cards/'+pid+'/reviews',headers={'Authorization':'Bearer '+tokens['reviewer']},
                             json={'expected_version':1,'decision':'approved','notes':'合成测试审校'})
        if review.status_code != 200 or review.json()['version'] != 2:
            raise RuntimeError('Synthetic review failed: '+str(review.status_code))
        publish = client.post('/api/admin/cards/'+pid+'/publish',headers={'Authorization':'Bearer '+tokens['admin']},
                              json={'expected_approval_version':2})
        if publish.status_code not in (200, 201) or client.get('/api/public/cards/'+pid).status_code != 200:
            raise RuntimeError('Synthetic publication failed: '+str(publish.status_code))
    with Session(engine) as db:
        for token in tokens.values():
            row = db.get(SessionRow,_hash_token(token))
            if row is not None: db.delete(row)
        for role in tokens:
            row = db.get(RoleGrant, (identity_key(issuer,role),role))
            if row is not None: db.delete(row)
        db.commit()
    engine.dispose()
    (TARGET/'prototype-prepared.json').write_text(json.dumps({'database':'aimath_l184_public_demo_v6',
        'problem_id':card['problem_id'],'title':'演示题：加法结合律','synthetic':True},ensure_ascii=False,indent=2),encoding='utf8')
    print('Prepared synthetic publication service.')


def serve():
    import uvicorn
    check_source()
    if not (TARGET/'prototype-prepared.json').is_file(): raise RuntimeError('Synthetic prototype is not prepared')
    from sqlalchemy import create_engine, text
    engine = create_engine(OWNER_URL, connect_args={'connect_timeout':5})
    try:
        with engine.connect() as conn:
            if conn.execute(text('show cluster_name')).scalar_one() != 'l184-demo-public-v1':
                raise RuntimeError('Wrong PostgreSQL cluster name')
            if Path(conn.execute(text('show data_directory')).scalar_one()).resolve() != CLUSTER.resolve():
                raise RuntimeError('Wrong PostgreSQL data directory')
    finally:
        engine.dispose()
    os.environ['DATABASE_URL'] = RUNTIME_URL
    os.environ['AI_MATH_EXPERIMENT_PUBLICATION'] = '1'
    os.environ.pop('AI_MATH_EXPERIMENT_OIDC_BROWSER',None)
    sys.path.insert(0,str(SOURCE/'apps/api'))
    from app.main import app
    uvicorn.run(app,host='127.0.0.1',port=18970,ssl_certfile=str(TARGET/'prototype-cert.pem'),
                ssl_keyfile=str(TARGET/'prototype-key.pem'),proxy_headers=False,access_log=False,log_level='warning')


def probe():
    import httpx
    import ssl
    check_source()
    config = ssl.create_default_context(cafile=str(TARGET/'prototype-cert.pem'))
    with httpx.Client(verify=config,trust_env=False,follow_redirects=False,timeout=5) as client:
        response = client.get('https://127.0.0.1:18970/api/public/cards/OP-000001')
        if response.status_code != 200 or response.json().get('identity',{}).get('title') != '演示题：加法结合律':
            raise RuntimeError('Synthetic publication endpoint failed verification')
    print('Verified local synthetic publication endpoint.')


if __name__ == '__main__':
    if sys.argv[1:] == ['prepare']: prepare()
    elif sys.argv[1:] == ['serve']: serve()
    elif sys.argv[1:] == ['probe']: probe()
    else: raise SystemExit('Usage: frozen-demo-v6-prototype.py prepare|serve|probe')
