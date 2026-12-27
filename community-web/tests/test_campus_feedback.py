"""Private receipts and the moderation workflow, using an isolated trial dataset."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import re
import sqlite3

from test_trial_corrections import editions


def login(c, actor):
    c.cookies.clear()
    if actor:
        c.cookies.set('session', actor)


def submit(c, category='bug', body='筛选页面无法翻页'):
    page = c.get('/contact')
    data = {key: re.search('name="'+key+'" value="([^"]+)"',page.text)[1] for key in ('contactCsrf','intent')}
    data.update(category=category,body=body)
    result = c.post('/contact',data=data,follow_redirects=False)
    assert result.status_code == 303, result.text[:120]
    return result.headers['location'],data


def test_member_receipt_status_and_notification(editions):
    c, folder = editions
    login(c,'member')
    path,data = submit(c)
    ident=path.split('/')[-1]
    assert re.fullmatch('/account/contact/ct-[a-f0-9]{24}',path)
    assert '反馈已提交' in c.get(path).text
    assert c.post('/contact',data=data,follow_redirects=False).headers['location'] == path
    assert c.post('/contact',data={**data,'body':'换一份'},follow_redirects=False).status_code==409
    login(c,'peer')
    assert c.get(path).status_code==404 and ident not in c.get('/account/contact').text
    desk='/staff/contact/'+ident
    assert c.get(desk).status_code==403
    assert c.post(desk+'/start',data={'csrf':'peer'}).status_code==403
    login(c,'staff')
    assert c.get('/staff/contact?category=bug&state=open').text.count(ident)>=1
    assert ident not in c.get('/staff/contact?category=account').text
    assert c.post(desk+'/start',data={'csrf':'wrong'}).status_code==403
    assert c.post(desk+'/start',data={'csrf':'staff'},follow_redirects=False).status_code==303
    assert c.post(desk+'/start',data={'csrf':'staff'}).status_code==409
    assert ident in c.get('/staff/contact?state=pending').text
    assert ident in c.get('/staff/contact?state=handling').text
    login(c,'member')
    assert '站务已受理' in c.get(path).text
    login(c,'staff')
    assert c.post(desk+'/reply',data={'csrf':'staff','reply':'只给本人的回复'},follow_redirects=False).status_code==303
    assert ident in c.get('/staff/contact?state=done&number='+ident[:10]).text
    assert ident not in c.get('/staff/contact?state=pending').text
    login(c,'member')
    assert '只给本人的回复' in c.get(path).text
    html=c.get('/account/notifications').text
    assert '<meta name="referrer" content="same-origin">' in html
    assert '查看站务回复' in html and '只给本人的回复' not in html
    with closing(sqlite3.connect(folder/'index.sqlite')) as db:
        n,=db.execute("SELECT id FROM notifications WHERE event_key=?",('contact-reply:'+ident,)).fetchone()
        assert db.execute("SELECT count(*) FROM contact_cases").fetchone()==(1,)
    read=c.post('/account/notifications/'+n+'/read',data={'csrf':'member'},follow_redirects=False)
    assert read.status_code==303 and read.headers['location']==path
    assert path in c.get('/account/notifications').text


def test_guest_receipt_and_no_mail_closure(editions):
    c,folder=editions
    login(c,None)
    path,data=submit(c,'other','未登录测试')
    assert path=='/contact/thanks'
    ident=re.search(r'ct-[0-9a-f]{24}',c.get(path).text)[0]
    assert ident not in c.get('/').text
    assert c.post('/contact',data=data,follow_redirects=False).status_code==303
    login(c,'staff')
    path='/staff/contact/'+ident
    assert '访客未留联系方式' in c.get(path).text
    assert c.post(path+'/start',data={'csrf':'staff'},follow_redirects=False).status_code==303
    assert c.post(path+'/close',data={'csrf':'staff'},follow_redirects=False).status_code==303
    assert '已办结' in c.get(path).text
    with closing(sqlite3.connect(folder/'index.sqlite')) as db:
        assert db.execute('SELECT state FROM contact_cases').fetchall()==[('closed',)]


def test_paging_and_competing_replies(editions):
    c,folder=editions
    login(c,'staff')
    with closing(sqlite3.connect(folder/'index.sqlite')) as db,db:
        db.executemany("""INSERT INTO contact_cases(id,user_id,category,body,state,created_at)
             VALUES(?,'member','content','<i>原文</i>','open','2026-12-26T09:00:00Z')""",
             [('ct-'+format(i,'024x'),) for i in range(203)])
    ident='ct-'+'0'*24
    path='/staff/contact/'+ident
    page=c.get('/staff/contact?category=content&page=11')
    assert page.status_code==200 and '找到 203 条反馈' in page.text and ident in page.text
    assert '&lt;i&gt;原文&lt;/i&gt;' in page.text
    assert c.get('/staff/contact?page=-1').status_code==422
    assert c.get('/staff/contact?state=unknown').status_code==422
    def post(i):
        return c.post(path+'/reply',data={'csrf':'staff','reply':'回复'+str(i)},follow_redirects=False).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(post,range(2)))==[303,409]
    with closing(sqlite3.connect(folder/'index.sqlite')) as db,db:
        assert db.execute('SELECT count(*) FROM notifications WHERE event_key=?',('contact-reply:'+ident,)).fetchone()==(1,)
        db.execute("UPDATE users SET roles='[]' WHERE handle='staff'")
    assert c.get(path).status_code==403
    assert c.post(path+'/start',data={'csrf':'staff'}).status_code==403


def test_campus_contact_limits_behind_loopback_proxy(editions, monkeypatch):
    from fastapi.testclient import TestClient

    trial, _ = editions
    def visitor(peer):
        client = TestClient(trial.app, base_url=str(trial.base_url), client=(peer, 12345))
        html = client.get('/contact').text
        csrf = re.search('name="contactCsrf" value="([^"]+)"', html)[1]

        def send(address):
            response = client.post('/contact', headers={'X-Real-IP': address}, follow_redirects=False,
                                   data={'category': 'bug', 'body': '测试限流', 'contactCsrf': csrf})
            return response.status_code
        return send

    monkeypatch.delenv('CONTACT_TRUST_LOOPBACK_PROXY', raising=False)
    local = visitor('127.0.0.1')
    assert [local('192.0.2.1') for _ in range(5)] == [303] * 5
    assert local('192.0.2.2') == 429
    monkeypatch.setenv('CONTACT_TRUST_LOOPBACK_PROXY', '1')
    assert local('invalid') == 429
    assert [local('192.0.2.1') for _ in range(5)] == [303] * 5
    assert local('192.0.2.1') == 429
    assert local('192.0.2.2') == 303
    direct = visitor('192.0.2.1')
    assert direct('192.0.2.2') == 429
