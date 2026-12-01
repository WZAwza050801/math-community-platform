"""Capture frozen v6 API projections in a disposable synthetic database."""
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[3]
FROZEN=ROOT/'_scratch/l184-web-frozen-v6/community-web'
OUT=ROOT/'_scratch/l184-v6-cross-client-v1'
DB=OUT/'fixture.sqlite'
if not DB.is_file() or (OUT/'fixtures.json').exists(): raise RuntimeError('Expected new synthetic fixture')
for key in list(os.environ):
    if key.startswith(('PUBLIC_RESEARCH_','PROBLEM_','PILOT_','EDITORIAL_')): os.environ.pop(key,None)
sys.path.insert(0,str(FROZEN))
from PIL import Image
from fastapi.testclient import TestClient
from site_app.config import Settings
from site_app.main import create_app

png=BytesIO();Image.new('RGB',(16,16),'blue').save(png,'PNG')
pdf=BytesIO();Image.new('RGB',(64,64),'white').save(pdf,'PDF')
large_pdf=pdf.getvalue()+b' '*(3*1024*1024-len(pdf.getvalue()))
with sqlite3.connect(DB) as db:
    source=db.execute('SELECT source_markdown FROM posts WHERE topic_id=102 AND post_number=50').fetchone()[0]
    source+='\n\n- 中文列表第一项\n- 数学列表第二项\n\n原楼 :floor[102:3:1]:'
    db.execute('UPDATE posts SET source_markdown=? WHERE topic_id=102 AND post_number=50',(source,))
    for identifier,name,media,data in [('v6-small','small.png','image/png',png.getvalue()),
        ('v6-large','large.pdf','application/pdf',large_pdf),('v6-tex','proof.tex','text/plain',b'\\begin{proof} synthetic \\end{proof}')]:
        db.execute("INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) VALUES (?,102,50,?,?,?,'published')",(identifier,name,media,data))
settings=Settings('test',DB,False,'synthetic-cross-client-secret','http://127.0.0.1:8000')
app=create_app(settings)
with TestClient(app,base_url='http://127.0.0.1:8000') as client:
    def login(email):
        response=client.post('/api/v1/auth/login',json={'email':email,'password':'fixture-password'})
        assert response.status_code==200
        token=response.json()['token'];client.cookies.clear()
        return {'Authorization':'Bearer '+token}
    def read(headers=None):
        response=client.get('/api/v1/discussions/102?postNumber=50',headers=headers or {})
        assert response.status_code==200
        data=response.json();data['posts']=[p for p in data['posts'] if p['postNumber']==50]
        assert len(data['posts'])==1
        return data
    guest=read(); pending_headers=login('wei.wei@campus.example');pending=read(pending_headers)
    author_headers=login('lin.an@campus.example');author=read(author_headers)
    for data,visible in [(guest,False),(pending,False),(author,True)]:
        p=data['posts'][0];assert ('MOBILE-SECRET' in json.dumps(p,ensure_ascii=False))==visible
        assert len(p['attachments'])==(3 if visible else 0)
    for identifier in ('v6-small','v6-large','v6-tex'):
        assert client.get('/api/v1/attachments/'+identifier+'/content').status_code==404
        assert client.get('/api/v1/attachments/'+identifier+'/content',headers=author_headers).status_code==200
    reply=client.post('/api/v1/discussions/102/replies',headers=pending_headers,
        json={'sourceMarkdown':'合成公开回复后解锁','intentId':'v6-cross-client-unlock-1'})
    assert reply.status_code==200 and reply.json()['state']=='published'
    unlocked=read(pending_headers)
    assert 'MOBILE-SECRET' in json.dumps(unlocked,ensure_ascii=False)
    assert len(unlocked['posts'][0]['attachments'])==3
    assert client.get('/api/v1/attachments/v6-large/content',headers=pending_headers).status_code==200
    output={'guest':guest,'pending':pending,'author':author,'unlocked':unlocked}
    (OUT/'fixtures.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'roles':['guest','pending','author','unlocked'],'attachments':3,
                      'large_pdf_bytes':len(large_pdf),'visibility':'passed'}))
