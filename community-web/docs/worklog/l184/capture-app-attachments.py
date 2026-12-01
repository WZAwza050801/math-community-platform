"""Create synthetic attachments through the isolated web API for app compatibility testing."""
import json
import os
import sys
from pathlib import Path

import httpx

target = Path(sys.argv[1]).resolve()
if not target.is_relative_to(Path(os.environ['TEMP']).resolve()):
    raise SystemExit('Fixture must be written under the temporary directory')
root = Path(__file__).resolve().parents[3]
with httpx.Client(base_url='http://127.0.0.1:18981', trust_env=False, timeout=30) as client:
    response = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    response.raise_for_status()
    token = response.json()['token']
    client.cookies.clear()
    auth = {'Authorization': 'Bearer ' + token}
    png = (root / 'site_app/static/emoji/compass-cat-wave.png').read_bytes()
    pdf = b'%PDF-1.7\n%' + b'a' * (2 * 1024 * 1024) + b'\n%%EOF\n'
    files = [('small.png', png), ('large.pdf', pdf), ('proof.tex', b'\\alpha + \\beta')]
    ids = []
    for index, (name, content) in enumerate(files):
        response = client.post(f'/api/v1/me/file-drafts/l184-app-attachment-{index}', params={'name': name},
                               headers={**auth, 'Content-Type': 'application/octet-stream'}, content=content)
        response.raise_for_status()
        ids.append(response.json()['attachmentId'])
    response = client.post('/api/v1/discussions/102/replies', headers=auth,
                           json={'sourceMarkdown': '附件兼容性合成样本', 'intentId': 'l184-app-attachments-post',
                                 'attachmentIds': ids})
    response.raise_for_status()
    number = response.json()['postNumber']
    response = client.get(f'/api/v1/discussions/102?postNumber={number}')
    response.raise_for_status()
    data = response.json()
    data['posts'] = [p for p in data['posts'] if p['postNumber'] == number]
    assert {item['name'] for item in data['posts'][0]['attachments']} == {name for name, _ in files}
    with target.open('x', encoding='utf-8') as file:
        json.dump({'discussion': data, 'ids': ids, 'postNumber': number}, file, ensure_ascii=False)
    print(json.dumps({'postNumber': number, 'names': [name for name, _ in files], 'sizes': [len(content) for _, content in files]}))
