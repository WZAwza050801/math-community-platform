"""Check private demo identities over local HTTPS without logging credentials."""
import json
import os
from pathlib import Path
import re

import httpx

base = 'https://127.0.0.1:18965'
private = json.loads((Path(os.environ['LOCALAPPDATA']) /
    'MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json').read_text(encoding='utf-8'))


def login(client, account):
    return client.post(base + '/api/v1/auth/login', json={
        'email': account + '@example.invalid', 'password': private['password']})


results = {}
with httpx.Client(verify=False, follow_redirects=False, timeout=30, trust_env=False) as guest:
    results['anonymous_research_page'] = guest.get(base + '/internal/problem-index').status_code
    results['anonymous_api'] = guest.get(base + '/api/v1/search?q=K3').status_code
with httpx.Client(verify=False, follow_redirects=False, timeout=30, trust_env=False) as outside:
    results['outsider_login'] = login(outside, 'demo-outsider').status_code
    results['outsider_research_page'] = outside.get(base + '/internal/problem-index').status_code
with httpx.Client(verify=False, follow_redirects=False, timeout=30, trust_env=False) as unverified:
    results['unverified_login'] = login(unverified, 'demo-unverified').status_code
with httpx.Client(verify=False, follow_redirects=False, timeout=30, trust_env=False) as member:
    results['member_login'] = login(member, 'demo-reader').status_code
    results['member_editorial_draft'] = member.get(base + '/internal/editorial/op-2026-001622').status_code
    number = member.get(base + '/internal/problem-index', params={'q': 'op-2026-001622'})
    chinese = member.get(base + '/internal/problem-index', params={'q': '多气泡'})
    geometry = member.get(base + '/internal/problem-index', params={'q': '几何'})
    field = member.get(base + '/internal/problem-index', params={'msc': '49'})
    results['number_search_finds_uid'] = 'op-2026-001622' in number.text
    results['chinese_search_results'] = len(re.findall(r'href="/problems/op-', chinese.text))
    results['chinese_geometry_results'] = len(re.findall(r'href="/problems/op-', geometry.text))
    results['msc_49_results'] = len(re.findall(r'href="/problems/op-', field.text))
assert results['anonymous_research_page'] == 303 and results['anonymous_api'] == 401
assert results['outsider_login'] == 200 and results['outsider_research_page'] == 403
assert results['unverified_login'] == 403 and results['member_login'] == 200
assert results['number_search_finds_uid'] and results['msc_49_results'] > 0
print(json.dumps(results, ensure_ascii=False, indent=2))
