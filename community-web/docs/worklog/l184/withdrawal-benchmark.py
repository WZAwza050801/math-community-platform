"""Measure three reversible actions on a new SQLite backup of a synthetic fixture."""
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

source, target = map(Path, sys.argv[1:3])
with target.open('xb'):
    pass
with sqlite3.connect(f'file:{source.as_posix()}?mode=ro', uri=True) as old, sqlite3.connect(target) as copy:
    old.backup(copy)
os.environ.update(SITE_ENV='test', DEMO_FIXTURES='1', COMMUNITY_DB=str(target),
                  SESSION_SECRET='l184-isolated-withdraw-benchmark')
from fastapi.testclient import TestClient
from site_app.main import create_app

with TestClient(create_app()) as client:
    token = client.post('/api/v1/auth/login', json={'email': 's1@campus.example', 'password': 'fixture-password'}).json()['token']
    headers = {'Authorization': 'Bearer ' + token}
    with sqlite3.connect(target) as db:
        floors = db.execute('SELECT COUNT(*) FROM posts WHERE topic_id=102').fetchone()[0]
        version = db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0]
    timings = []
    for n in range(3):
        for action in ('withdraw_topic', 'restore_topic'):
            started = time.perf_counter()
            response = client.post('/api/v1/staff/discussions/102/actions', headers=headers, json={
                'action': action, 'reason': 'isolated benchmark', 'expectedVersion': version,
                'intentId': f'benchmark-{action}-{n:03d}'})
            elapsed = (time.perf_counter() - started) * 1000
            if response.status_code != 200:
                raise RuntimeError(f'{action}: {response.status_code} {response.text}')
            version = response.json()['version']
            timings.append({'action': action, 'milliseconds': round(elapsed, 2)})
    print(json.dumps({'floors': floors, 'samples': timings, 'finalVersion': version}, ensure_ascii=False))
