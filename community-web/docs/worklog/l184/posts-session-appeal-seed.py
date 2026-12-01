"""Create one synthetic moderation decision on the isolated L184-BE server."""
import json
from urllib.request import Request, urlopen

base = 'http://127.0.0.1:18929'


def post(path, body, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    request = Request(base + path, json.dumps(body).encode(), headers, method='POST')
    with urlopen(request) as response:
        return json.load(response)


def token(email):
    return post('/api/v1/auth/login', {'email': email, 'password': 'fixture-password'})['token']


report = post('/api/v1/reports', {
    'topicId': 102, 'postNumber': 2, 'ruleCode': 'abuse',
    'note': 'synthetic test', 'intentId': 'l184-be-report',
}, token('lin.an@campus.example'))
decision = post('/api/v1/staff/decisions', {
    'reportId': report['reportId'], 'action': 'uphold', 'pointsDelta': -3,
    'reason': 'PRIVATE-REPUTATION-REASON', 'expectedVersion': 1,
    'intentId': 'l184-be-decision',
}, token('s1@campus.example'))
print('synthetic decision created', decision['decisionId'])

