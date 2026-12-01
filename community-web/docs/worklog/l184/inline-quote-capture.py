"""Capture synthetic API projections for the disposable Flutter component test."""
import json
import os
from pathlib import Path

import httpx

destination = Path(os.environ['TEMP']) / 'community-l184-inline-quote-flutter-v1' / 'fixtures.json'
with httpx.Client(base_url='http://127.0.0.1:18962', trust_env=False) as client:
    login = client.post('/api/v1/auth/login', json={'email': 'qiao.bei@outside.example', 'password': 'fixture-password'})
    login.raise_for_status()
    token = login.json()['token']
    client.cookies.clear()

    def get(headers):
        response = client.get('/api/v1/discussions/102?postNumber=12', headers=headers)
        response.raise_for_status()
        result = response.json()
        result['posts'] = [post for post in result['posts'] if post['postNumber'] == 12]
        assert len(result['posts']) == 1
        return result

    fixtures = {'guest': get({}), 'author': get({'Authorization': 'Bearer ' + token})}
    assert 'BROWSER-SECRET-QUOTE' not in json.dumps(fixtures['guest'])
    assert 'BROWSER-SECRET-QUOTE' in json.dumps(fixtures['author'])
    with destination.open('x', encoding='utf-8') as output:
        json.dump(fixtures, output, ensure_ascii=False)
    print('captured guest and author synthetic API projections')
