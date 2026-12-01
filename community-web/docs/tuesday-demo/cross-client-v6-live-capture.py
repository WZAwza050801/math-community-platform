"""Read an existing labelled synthetic v6 quote without modifying the post."""
import json
import os
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'_scratch/l184-v6-cross-client-v1'
DEMO=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
password=json.loads((DEMO/'local-credentials.json').read_text(encoding='utf8'))['password']
with httpx.Client(base_url='https://127.0.0.5:18969',verify=str(DEMO/'localhost-cert.pem'),trust_env=False,timeout=30) as client:
    assert client.post('/api/v1/auth/login',json={'email':'demo-reader@example.invalid','password':password}).status_code==200
    response=client.get('/api/v1/discussions/5?postNumber=2')
    assert response.status_code==200
    data=response.json(); data['posts']=[x for x in data['posts'] if x['postNumber']==2]
    assert len(data['posts'])==1 and '【合成联验】引用回复' in data['posts'][0]['sourceMarkdown']
    quote=data['posts'][0]['quoteRef']
    assert quote['state']=='visible' and quote['topicId']==5 and quote['postNumber']==1
    related=client.get('/api/v1/discussions/5/published-problems')
    assert related.status_code==200 and any(x['problemId']=='OP-000001' for x in related.json()['items'])
    assert 'OP-000001' not in data.get('problemUids',[])
    assert client.post('/api/v1/auth/logout').status_code==200
    (OUT/'live-v6-discussion.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    (OUT/'live-v6-published-links.json').write_text(json.dumps(related.json(),ensure_ascii=False,indent=2),encoding='utf8')
    print('Live v6 quote and separate published-problem link verified; legacy discussion projection has no published ID.')
