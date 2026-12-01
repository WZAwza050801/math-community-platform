"""Capture only synthetic public/locked app fixtures from the isolated local service."""
import json
import os
import sys
from pathlib import Path

import httpx

destination = Path(sys.argv[1]).resolve()
if not destination.is_relative_to(Path(os.environ['TEMP']).resolve()):
    raise SystemExit('Fixture must be written under the temporary directory')
base = 'http://127.0.0.1:18981'
with httpx.Client(base_url=base, trust_env=False) as client:
    def token(email):
        response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
        response.raise_for_status()
        client.cookies.clear()
        return response.json()['token']

    author, pending = token('lin.an@campus.example'), token('wei.wei@campus.example')
    def fetch(value=None):
        headers = {'Authorization': 'Bearer ' + value} if value else {}
        response = client.get('/api/v1/discussions/102?postNumber=50', headers=headers)
        response.raise_for_status()
        data = response.json()
        data['posts'] = [post for post in data['posts'] if post['postNumber'] == 50]
        assert len(data['posts']) == 1
        return data

    fixtures = {'guest': fetch(), 'pending': fetch(pending), 'author': fetch(author)}
    for name in ('guest', 'pending'):
        assert 'MOBILE-SECRET' not in json.dumps(fixtures[name])
    assert 'MOBILE-SECRET' in json.dumps(fixtures['author'])
    reply = client.post('/api/v1/discussions/102/replies', headers={'Authorization': 'Bearer ' + pending},
                        json={'sourceMarkdown': '公开回复后解锁 App 联验', 'intentId': 'l184-app-mixed-public-v1'})
    reply.raise_for_status()
    assert reply.json()['state'] == 'published'
    fixtures['unlocked'] = fetch(pending)
    assert 'MOBILE-SECRET' in json.dumps(fixtures['unlocked'])
    with destination.open('x', encoding='utf-8') as file:
        json.dump(fixtures, file, ensure_ascii=False)
    print(json.dumps({'roles': list(fixtures), 'postNumber': 50, 'file': str(destination)}))
