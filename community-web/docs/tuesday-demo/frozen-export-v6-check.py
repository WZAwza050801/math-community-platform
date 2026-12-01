"""Check two synthetic accounts on the isolated active v6 without saving exported data."""
import json,os,re
from pathlib import Path
import httpx

base='https://127.0.0.5:18969'
demo=Path(os.environ['LOCALAPPDATA'])/'MathCommunityDemo/L184-guarded-demo-v6'
password=json.loads((demo/'local-credentials.json').read_text(encoding='utf8'))['password']

def form(client):
    r=client.get('/account/export');assert r.status_code==200
    assert 'no-store' in r.headers.get('cache-control','')
    return {k:re.search(fr'name="{k}" value="([^"]+)"',r.text).group(1) for k in ('csrf','handle')}|{'password':password}

def login(client,role):
    r=client.post('/api/v1/auth/login',json={'email':f'demo-{role}@example.invalid','password':password})
    assert r.status_code==200
    return r.json()['token']

def export(client,payload,role):
    r=client.post('/account/export',data=payload)
    assert r.status_code==200,(role,r.status_code)
    assert 'no-store' in r.headers.get('cache-control','')
    assert r.headers.get('x-content-type-options')=='nosniff'
    assert r.headers.get('content-security-policy')=='sandbox'
    body=r.json();assert body['format']=='community-personal-data-v1'
    assert body['scope']['profile']['handle']==f'demo-{role}'
    assert password not in r.text and 'password_hash' not in r.text and 'csrf' not in r.text
    return body

with httpx.Client(base_url=base,verify=str(demo/'localhost-cert.pem'),trust_env=False,timeout=60) as client:
    author_token=login(client,'author');author_form=form(client);author=export(client,author_form,'author')
    author_posts={(p['topic_id'],p['post_number']) for p in author['scope']['posts']}
    assert {(5,1),(6,1)}<=author_posts
    assert (5,2) not in author_posts and (6,2) not in author_posts
    login(client,'reader');stale=client.post('/account/export',data=author_form)
    assert stale.status_code in (403,409) and 'no-store' in stale.headers.get('cache-control','')
    reader=export(client,form(client),'reader')
    reader_posts={(p['topic_id'],p['post_number']) for p in reader['scope']['posts']}
    assert {(5,2),(6,2)}<=reader_posts
    assert (5,1) not in reader_posts and (6,1) not in reader_posts
    assert 'demo-author@example.invalid' not in json.dumps(reader,ensure_ascii=False)
    assert 'demo-reader@example.invalid' not in json.dumps(author,ensure_ascii=False)
    out={'environment':'v6 localhost HTTPS with pinned certificate','author_export':200,'reader_export':200,
         'old_form_after_account_switch':stale.status_code,'own_synthetic_posts_present':True,
         'other_synthetic_posts_and_email_absent':True,'no_store_nosniff_sandbox':True,
         'data_saved':False}
    logout=client.post('/api/v1/auth/logout');out['reader_logout']=logout.status_code
    assert logout.status_code==200
    author_logout=client.post('/api/v1/auth/logout',headers={'Authorization':'Bearer '+author_token})
    out['author_logout']=author_logout.status_code
    assert author_logout.status_code==200
print(json.dumps(out,ensure_ascii=False,indent=2))
