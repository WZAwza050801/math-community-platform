"""Exercise the role UI with disposable identities, including concurrent stale writes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import re
from threading import Barrier

import pytest

from scripts.campus_roles import change
from site_app.db import connect, hash_password
from test_trial_corrections import editions


ROOT = '/staff/users'
PASSWORD = 'synthetic-test-only'


def view(c, who, path=ROOT, status=200):
    r = c.get(path, headers={'cookie':'session='+who}, follow_redirects=False)
    assert r.status_code==status, (path,r.status_code,r.text[:100])
    assert 'no-store' in r.headers['cache-control']
    return r.text


def fields(c, who='staff', uid='member'):
    html = view(c,who,ROOT+'/'+uid)
    form = re.search(r'<form class="fb-card ur-permissions".+?</form>',html,re.S)[0]
    return dict(re.findall('type="hidden" name="([^"]+)" value="([^"]+)"',form),
                password=PASSWORD,reason='本周审校排班',confirm='yes')


def send(c, data, who='staff', uid='member', status=303):
    r = c.post(ROOT+'/'+uid+'/roles', data=data, headers={'cookie':'session='+who}, follow_redirects=False)
    assert r.status_code==status, (r.status_code,r.text[:120])
    assert PASSWORD not in r.text
    return r.headers.get('location')


@pytest.fixture
def admins(editions):
    c,folder = editions
    path = folder/'index.sqlite'
    with closing(connect(path)) as db,db:
        for name in ('staff','peer'):
            change(db,name,'grant',['role_admin'],True)
            db.execute('UPDATE users SET password_hash=? WHERE handle=?',(hash_password(PASSWORD,name),name))
            db.execute("INSERT INTO sessions VALUES (?,?,1,?,'2999-01-01T00:00:00Z')",(name,name,name))
            db.commit()
    return c,path


def test_grant_revoke_logout_and_audit(admins):
    c,path=admins
    with closing(connect(path)) as db,db:
        db.execute("UPDATE users SET roles=? WHERE handle='member'",(json.dumps(['member','news_editor','identity_reviewer']),))
        db.execute("INSERT INTO sessions VALUES ('second','member',1,'x','2999-01-01T00:00:00Z')")
    assert '管理用户与权限' in view(c,'staff','/staff/workbench')
    assert '用户与权限' in view(c,'peer')
    assert '@member' in view(c,'staff',ROOT+'?q=%40MEMBER&state=verified')
    before = fields(c)
    data=dict(before, staff='1',archive_editor='1',archive_publisher='1')
    result = send(c,data)
    html=view(c,'staff',result)
    assert '权限已更新' in html and '本周审校排班' in html and '@staff' in html
    assert 'member@example.invalid' not in html
    assert '@member' in view(c,'staff',ROOT+'?role=archive_publisher')
    send(c,data,status=409)
    view(c,'member','/staff/workbench',303)
    with closing(connect(path)) as db,db:
        assert db.execute("SELECT count(*) FROM sessions WHERE forum_user_id='member'").fetchone()[0]==0
        assert set(json.loads(db.execute("SELECT roles FROM users WHERE handle='member'").fetchone()[0]))=={
            'member','news_editor','identity_reviewer','staff','archive_editor','archive_publisher'}
        db.execute("INSERT INTO sessions VALUES ('member','member',1,'member','2999-01-01T00:00:00Z')")
    view(c,'member','/staff/workbench')
    view(c,'member',ROOT,404)
    assert '/staff/users' not in view(c,'member','/staff/workbench')
    send(c,fields(c))
    view(c,'member','/staff/workbench',303)
    assert '@member' not in view(c,'staff',ROOT+'?role=staff')
    with closing(connect(path)) as db:
        assert set(json.loads(db.execute("SELECT roles FROM users WHERE handle='member'").fetchone()[0]))=={
            'member','news_editor','identity_reviewer'}
        events = db.execute("SELECT * FROM campus_role_changes WHERE target='member' ORDER BY id").fetchall()
        assert len(events)==2 and events[0]['granted']==events[1]['revoked']
        assert all(r['actor']=='staff' and PASSWORD not in str(dict(r)) for r in events)
        assert not db.execute('PRAGMA foreign_key_check').fetchone()


def test_no_ordinary_role_can_delegate(editions):
    c,_=editions
    for who in ('member','staff','reviewer','publisher'):
        view(c,who,ROOT,404)
        view(c,who,ROOT+'/peer',404)
        view(c,who,'/api/v1/trial-staff-access?role=role_admin',404)
        send(c,dict(csrf=who,staff='1'),who=who,uid='peer',status=404)


def test_validation_protected_accounts_and_directory(admins):
    c,path=admins
    with closing(connect(path)) as db,db:
        db.execute("UPDATE users SET email_verified=0 WHERE handle='reviewer'")
        db.execute("UPDATE users SET closed=1 WHERE handle='publisher'")
        db.executemany("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                         VALUES (?,?,?,'x','重名成员',1)""",
                       [(str(i),'new'+str(i),str(i)+'@example.invalid') for i in range(27)])
    assert '下一页' in view(c,'staff',ROOT+'?q=重名成员')
    assert '上一页' in view(c,'staff',ROOT+'?q=重名成员&page=2')
    assert '@reviewer' in view(c,'staff',ROOT+'?state=unverified')
    assert '未找到' in view(c,'staff',ROOT+'?q=publisher')
    view(c,'staff',ROOT+'/publisher',404)
    view(c,'staff',ROOT+'?role=invalid',422)
    data = dict(fields(c), archive_editor='1')
    for target in ('peer','staff','reviewer'):
        assert 'ur-permissions' not in view(c,'staff',ROOT+'/'+target)
        send(c,dict(data,handle=target),uid=target,status=403)
    for err,status in [({'csrf':'bad'},403),({'password':'bad'},403),({'reason':' '},422),
                       ({'role_admin':'1'},422),({'identity_approver':'1'},422),({'handle':'reviewer2'},409),
                       ({'confirm':'no'},422),({'archive_editor':'0'},422)]:
        send(c,{**data,**err},status=status)
    send(c,fields(c),status=422)
    with closing(connect(path)) as db:
        assert db.execute("SELECT roles FROM users WHERE handle='member'").fetchone()[0]=='[]'
        assert not db.execute("SELECT 1 FROM campus_role_changes WHERE target='member'").fetchone()


def test_competing_changes_and_revocation(admins):
    c,path=admins
    gate=Barrier(2)
    def race(who,role):
        data=fields(c,who)
        data[role]='1'
        gate.wait(timeout=10)
        return c.post(ROOT+'/member/roles',data=data,headers={'cookie':'session='+who},
                      follow_redirects=False).status_code
    with ThreadPoolExecutor(2) as pool:
        results=[pool.submit(race,'staff','staff'),pool.submit(race,'peer','archive_editor')]
        assert sorted(r.result() for r in results)==[303,409]
    stale=fields(c)
    with closing(connect(path)) as db,db:
        assert db.execute("SELECT count(*) FROM campus_role_changes WHERE target='member'").fetchone()[0]==1
        change(db,'member','grant',['news_editor'],True)
    send(c,dict(stale,staff='1'),status=409)
    with closing(connect(path)) as db,db:
        db.execute("UPDATE users SET roles='[]' WHERE handle='staff'")
    send(c,dict(stale,staff='1'),status=404)
    view(c,'staff','/api/v1/trial-staff-access?role=role_admin',404)


def test_session_revoked_during_password_verification(admins,monkeypatch):
    from site_app import campus_users

    c,path=admins
    data=dict(fields(c),staff='1')
    original=campus_users._password_ok

    def revoke(password,stored):
        with closing(connect(path)) as db:
            change(db,'staff','revoke',['role_admin'],True)
        return original(password,stored)

    monkeypatch.setattr(campus_users,'_password_ok',revoke)
    send(c,data,status=401)
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM campus_role_changes WHERE target='member'").fetchone()[0]==0
        assert db.execute("SELECT roles FROM users WHERE handle='member'").fetchone()[0]=='[]'
        assert db.execute("SELECT token FROM sessions WHERE forum_user_id='member'").fetchone()
