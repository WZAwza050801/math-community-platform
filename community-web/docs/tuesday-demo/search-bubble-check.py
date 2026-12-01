"""Locate literal Multi-Bubble title references without changing the source or draft."""
import json
import os
from pathlib import Path
import re
import sqlite3

import httpx

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo'
site = root / 'verified-v53-source/site.sqlite'
private = json.loads((root / 'active/local-credentials.json').read_text(encoding='utf-8'))
with sqlite3.connect(site.resolve(strict=True).as_uri() + '?mode=ro', uri=True) as db:
    rows = db.execute("select problem_uid,title from problems where lower(title) like '%multi%bubble%' "
                      "order by problem_uid").fetchall()
assert rows and all('multi-bubble' in title.lower() for _, title in rows)
with httpx.Client(base_url='https://127.0.0.1:18965', verify=False, trust_env=False, timeout=30) as client:
    login = client.post('/api/v1/auth/login', json={'email': 'demo-reader@example.invalid',
                                                    'password': private['password']})
    assert login.status_code == 200
    results = {}
    for term in ('多气泡', 'multi-bubble'):
        response = client.get('/internal/problem-index', params={'q': term})
        assert response.status_code == 200
        ids = re.findall(r'href="/problems/(op-[^"]+)"', response.text)
        results[term] = {'first_page_count': len(ids), 'title_uid_matches': sorted(set(ids) & {r[0] for r in rows})}
assert not results['多气泡']['first_page_count'] and results['multi-bubble']['title_uid_matches']
print(json.dumps({'source_title_candidates': rows, 'query_results': results}, ensure_ascii=False, indent=2))
