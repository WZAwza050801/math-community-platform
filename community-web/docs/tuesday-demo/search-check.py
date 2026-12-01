"""Check known private candidate searches without changing problem data."""
import json
import os
from pathlib import Path
import re

import httpx

private = json.loads((Path(os.environ['LOCALAPPDATA']) /
    'MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json').read_text(encoding='utf-8'))
cases = [('identifier', 'op-2026-001622', 'op-2026-001622'),
         ('english_title', 'Unirationality', 'op-2026-001622'),
         ('english_uppercase', 'UNIRATIONALITY', 'op-2026-001622'),
         ('second_english_title', 'Talagrand', 'op-2026-012700'),
         ('english_phrase', 'wave kinetic', 'op-2026-011346')]
out = []
with httpx.Client(base_url='https://127.0.0.1:18965', verify=False, trust_env=False, timeout=30) as client:
    login = client.post('/api/v1/auth/login', json={'email': 'demo-reader@example.invalid',
                                                    'password': private['password']})
    assert login.status_code == 200
    for name, query, expected in cases:
        response = client.get('/internal/problem-index', params={'q': query})
        assert response.status_code == 200
        ids = re.findall(r'href="/problems/(op-[^"]+)"', response.text)
        out.append({'case': name, 'query': query, 'result_count_on_page': len(ids),
                    'expected_in_first_page': expected in ids})
print(json.dumps(out, ensure_ascii=False, indent=2))
assert all(case['expected_in_first_page'] for case in out)
