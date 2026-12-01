"""Check the final export implementation against the isolated HTTPS demo."""
import json
import os
from pathlib import Path
import re

import httpx

private = json.loads((Path(os.environ['LOCALAPPDATA']) /
    'MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json').read_text(encoding='utf-8'))
out = []
with httpx.Client(base_url='https://127.0.0.1:18965', verify=False, trust_env=False) as client:
    for account in ('demo-reader', 'demo-reviewer'):
        login = client.post('/api/v1/auth/login', json={'email': account + '@example.invalid',
                                                        'password': private['password']})
        assert login.status_code == 200
        page = client.get('/account/export')
        fields = {key: re.search(fr'name="{key}" value="([^"]+)"', page.text).group(1)
                  for key in ('csrf', 'handle')}
        fields['password'] = private['password']
        response = client.post('/account/export', data=fields)
        assert response.status_code == 200 and response.json()['scope']['profile']['handle'] == account
        assert response.headers['cache-control'] == 'private, no-store'
        reviews = response.json()['scope']['problem_reviews']
        if account == 'demo-reviewer':
            assert any('自动演示记录：此意见只验证版本绑定流程' in row['body'] for row in reviews)
        else:
            assert not reviews
        out.append({'account': account, 'status': response.status_code,
                    'own_posts': len(response.json()['scope']['posts']), 'own_research_reviews': len(reviews)})
print(json.dumps(out, ensure_ascii=False))
