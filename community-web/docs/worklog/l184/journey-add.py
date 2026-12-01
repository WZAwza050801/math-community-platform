"""Add retry fixtures only to this card's loopback-only isolated service."""
import json
import re
import sys
from urllib.request import Request, urlopen

run = sys.argv[1]
assert re.fullmatch(r'[a-z]{1,8}', run)
base = 'http://127.0.0.1:18923'
def post(path, payload, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = Request(base + path, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    with urlopen(request) as result:
        assert result.status == 200
        return json.load(result)
author = post('/api/v1/auth/login', {'email': 'lin.an@campus.example', 'password': 'fixture-password'})['token']
staff = post('/api/v1/auth/login', {'email': 's1@campus.example', 'password': 'fixture-password'})['token']
for browser in ('chromium', 'firefox'):
    for width in (1100, 390):
        key = f'journey{browser}{width}{run}'
        topic = post('/api/v1/discussions', {'communityId': 'homotopy', 'title': f'整链同调样例 {key}',
            'sourceMarkdown': f'公开源楼 {key}。 [replyview]仅公开回复后可读 {key}[/replyview]',
            'intentId': f'{key}-create'}, author)
        assert topic['state'] == 'pending'
        decision = post(f"/api/v1/staff/topics/{topic['topicId']}/decision", {'action': 'approve',
            'reason': '合成主题审核通过', 'expectedVersion': 1, 'intentId': f'{key}-approve'}, staff)
        assert decision['state'] == 'published'
        print(key, topic['topicId'])
