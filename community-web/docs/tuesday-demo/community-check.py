"""Exercise a quoted discussion reply and its review in the private demo."""
import json
import os
from pathlib import Path
import secrets
from contextlib import contextmanager

import httpx

base = 'https://127.0.0.1:18965'
private = json.loads((Path(os.environ['LOCALAPPDATA']) /
    'MathCommunityDemo/L184-tuesday-demo/active/local-credentials.json').read_text(encoding='utf-8'))


@contextmanager
def client_for(account):
    with httpx.Client(base_url=base, verify=False, trust_env=False, timeout=30) as client:
        response = client.post('/api/v1/auth/login', json={'email': account + '@example.invalid',
                                                            'password': private['password']})
        assert response.status_code == 200
        client.headers['Authorization'] = 'Bearer ' + response.json()['token']
        yield client


with client_for('demo-reader') as reader, client_for('demo-staff') as staff, client_for('demo-reviewer') as author:
    assert reader.put('/api/v1/me/follows/communities/research-problems').status_code == 200
    assert reader.put('/api/v1/me/bookmarks/2', json={}).status_code == 200
    marker = '演示引用回复 ' + secrets.token_hex(4)
    payload = {'sourceMarkdown': marker + '：进一步核对假设。', 'intentId': 'demo-reply-' + secrets.token_hex(8),
               'quoteRef': {'topicId': 2, 'postNumber': 1}}
    posted = reader.post('/api/v1/discussions/2/replies', json=payload)
    assert posted.status_code == 200 and posted.json()['state'] == 'pending'
    assert reader.post('/api/v1/discussions/2/replies', json=payload).json() == posted.json()
    number = posted.json()['postNumber']
    assert marker not in author.get('/api/v1/discussions/2').text
    decision = {'expectedPostVersion': posted.json()['version'], 'intentId': 'demo-approve-' + secrets.token_hex(8),
                'reason': '私有演示审核'}
    approved = staff.post(f'/api/v1/staff/discussions/2/posts/{number}/approve', json=decision)
    assert approved.status_code == 200 and approved.json()['state'] == 'published'
    assert staff.post(f'/api/v1/staff/discussions/2/posts/{number}/approve', json=decision).json() == approved.json()
    discussion = reader.get('/api/v1/discussions/2').json()
    reply = next(item for item in discussion['posts'] if item['postNumber'] == number)
    assert marker in reply['sourceMarkdown'] and reply['quoteRef']['postNumber'] == 1
    bookmarks = reader.get('/api/v1/me/bookmarks').json()['items']
    feed = reader.get('/api/v1/me/following-feed', params={'scope': 'saved'}).json()['items']
    notices = author.get('/api/v1/me/notifications').json()['items']
    assert any(item['id'] == 2 for item in bookmarks)
    assert any(item['id'] == 2 for item in feed)
    assert any(item.get('topicId') == 2 and item.get('postNumber') == number for item in notices)
    print(json.dumps({'topic': 2, 'reply_floor': number, 'pending_hidden': True, 'approved': True,
                      'source_floor': reply['quoteRef']['postNumber'], 'bookmark': True,
                      'saved_feed': True, 'author_notified': True, 'idempotent_retry': True}))
