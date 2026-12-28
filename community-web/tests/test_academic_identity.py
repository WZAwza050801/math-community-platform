"""Isolated fixtures only. Never deliver real mail or make a live OAuth request."""
from contextlib import closing
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest

from site_app.db import connect
from site_app.pilot_mail import CampusMail
from test_trial_corrections import editions

HOME = '/account/identity'
STAFF = '/staff/qualifications'
OID = '0000-0002-1825-0097'
INFO = dict(field='数论与代数', evidence='https://math.example.org/people/prof',
            statement='曾参与代数专题研究与教学。', consent='yes')


@pytest.fixture
def ids(editions, monkeypatch):
    c, folder = editions
    c.file = folder / 'index.sqlite'
    c.outbox = []
    monkeypatch.setenv('IDENTITY_MAIL_DOMAINS','campus.example,stu.example.edu.cn')
    monkeypatch.setenv('PILOT_SMTP_HOST','smtp.invalid')
    monkeypatch.setenv('PILOT_SMTP_FROM','robot@example.invalid')
    monkeypatch.setenv('PILOT_SMTP_AUTHORIZATION','dummy')
    monkeypatch.delenv('ORCID_CLIENT_ID', raising=False)
    monkeypatch.delenv('ORCID_CLIENT_SECRET', raising=False)
    monkeypatch.setattr(CampusMail,'_deliver',lambda self,msg,*args: c.outbox.append(msg))
    with closing(connect(c.file)) as db,db:
        for who,roles in [('reviewer',['identity_reviewer']),('reviewer2',['identity_reviewer','identity_approver']),
                          ('publisher',['identity_approver']),('manager',['identity_admin'])]:
            if who=='manager':
                db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                              VALUES('manager','manager','manager@example.invalid','x','manager',1)""")
                db.execute("INSERT INTO sessions VALUES('manager','manager',1,'manager','2999-01-01T00:00:00Z')")
            db.execute('UPDATE users SET roles=? WHERE forum_user_id=?',(json.dumps(roles),who))
    return c


def page(c,who='member',path=HOME,status=200):
    r=c.get(path,headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(r.status_code,path)
    assert 'no-store' in r.headers['cache-control']
    return r.text


def post(c,action,status=303,*,who='member',path=HOME,**data):
    data.setdefault('csrf',who)
    r=c.post(path,data=dict(action=action,**data),headers={'cookie':'session='+who},follow_redirects=False)
    assert r.status_code==status,(action,r.status_code,status,r.text[:90])
    return r


def decide(c,who,action,status=303,case=1,**data):
    post(c,action,status,who=who,path=STAFF,case=case,reason='经查公开资料，专业经历可核实。',**data)


def test_private_default_and_field_visibility(ids):
    c=ids
    assert '学术身份' in page(c)
    assert HOME in page(c,path='/account')
    assert HOME in page(c,path='/users/member')
    post(c,'save',403,csrf='bad',revision=0)
    data=dict(school='南岭示例大学',department='几何研究院',major='应用数学',year='2024',level='本科生')
    post(c,'save',revision=0,**data)
    assert '南岭示例大学' in page(c) and '南岭示例大学' not in page(c,'peer','/users/member')
    post(c,'save',revision=1,show_school='yes',show_major='yes',**data)
    p=page(c,'peer','/users/member')
    assert '南岭示例大学' in p and '应用数学' in p and '几何研究院' not in p
    post(c,'save',409,revision=1,school='旧稿')
    with closing(connect(c.file)) as db,db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
    assert '南岭示例大学' not in page(c,'peer','/users/member')


def code(c):
    return re.search(r'\b[0-9]{8}\b',c.outbox[-1].get_content())[0]


def test_campus_email_independent_of_login_and_hidden(ids):
    c=ids
    for email in ['me@campus.example.evil.org','a@fakecampus.example','a@other.edu.cn','a@edu.cn','a@wrong.org']:
        post(c,'send',422,email=email)
    post(c,'send',email='Jane@Campus.Example')
    assert len(c.outbox)==1
    post(c,'send',429,email='abc@campus.example')
    post(c,'verify',422,who='peer',code=code(c))
    post(c,'verify',code=code(c))
    post(c,'verify',422,code=code(c))
    assert 'campus.example' not in page(c,'peer','/users/member')
    post(c,'save',revision=1,show_mail='yes')
    p=page(c,'peer','/users/member')
    assert 'campus.example' in p and 'jane@' not in p.lower() and 'member@' not in p
    with closing(connect(c.file)) as db:
        assert tuple(db.execute("select email,campus_eligible from users where handle='member'").fetchone())==('member@example.invalid',0)
    post(c,'unlink_mail',revision=2)
    assert 'campus.example' not in page(c,'peer','/users/member')


def test_code_attempts_expiry_and_mail_failures(ids,monkeypatch):
    c=ids
    post(c,'send',email='m@campus.example')
    for i in range(5):
        post(c,'verify',422,code='bad-code')
    post(c,'verify',422,code=code(c))
    post(c,'send',who='peer',email='n@campus.example')
    with closing(connect(c.file)) as db,db:
        db.execute('UPDATE identity_challenges SET expires=0')
    post(c,'verify',422,who='peer',code=code(c))
    from site_app.errors import ApiError
    def fail(*a):
        raise ApiError(503,'unavailable','稍后重试。')
    monkeypatch.setattr(CampusMail,'_deliver',fail)
    post(c,'send',503,who='reviewer',email='r@campus.example')
    with closing(connect(c.file)) as db:
        assert not db.execute("SELECT 1 FROM identity_challenges WHERE owner='reviewer'").fetchone()


def test_orcid_not_verified_by_manual_entry(ids):
    c=ids
    post(c,'orcid_start',503)
    post(c,'save',422,revision=0,link=OID[:-1]+'2')
    post(c,'save',revision=0,link='https://orcid.org/'+OID,show_orcid='yes')
    p=page(c,'peer','/users/member')
    assert OID in p and '自填链接' in p and 'ORCID 已验证' not in p


def authorize(c,monkeypatch,who='member'):
    monkeypatch.setenv('ORCID_CLIENT_ID','APP-SAMPLE')
    monkeypatch.setenv('ORCID_CLIENT_SECRET','example-secret')
    start=post(c,'orcid_start',who=who)
    url=urlsplit(start.headers['location'])
    query=parse_qs(url.query)
    assert url.hostname=='orcid.org' and query['scope']==['/authenticate']
    assert 'example-secret' not in url.query and 'member' not in query['state'][0]
    return HOME+'/orcid?code=sample&state='+query['state'][0]


def test_oauth_state_binding_replay_and_unique_account(ids,monkeypatch):
    from site_app import academic_links
    c=ids
    calls=[]
    def exchange(*args):
        calls.append(True)
        return OID
    monkeypatch.setattr(academic_links,'exchange',exchange)
    url=authorize(c,monkeypatch)
    page(c,'peer',url,409)
    page(c,'member',url+'a',409)
    assert not calls
    page(c,'member',url,303)
    page(c,'member',url,409)
    assert len(calls)==1 and 'ORCID 已验证' in page(c)
    assert OID not in page(c,'peer','/users/member')
    other=authorize(c,monkeypatch,'peer')
    page(c,'peer',other,409)
    post(c,'save',revision=1,show_orcid='yes')
    assert 'ORCID 已验证' in page(c,'peer','/users/member')
    post(c,'unlink_orcid',revision=2)
    assert OID not in page(c,'peer','/users/member')


def test_review_permissions_redaction_and_revocation(ids):
    c=ids
    post(c,'apply',**INFO)
    post(c,'apply',409,**INFO)
    for who in ('member','staff','peer'):
        page(c,who,STAFF,404)
    assert INFO['statement'] not in page(c,'manager',STAFF)
    assert INFO['statement'] not in page(c,'reviewer',STAFF)
    assert INFO['statement'] in page(c,'reviewer',STAFF+'?case=1')
    decide(c,'publisher','approve',409)
    decide(c,'reviewer2','recommend')
    decide(c,'reviewer2','approve',409)
    decide(c,'reviewer','approve',404)
    decide(c,'publisher','approve')
    assert '特邀审校员' not in page(c,'peer','/users/member')
    post(c,'save',revision=0,show_expert='yes')
    public=page(c,'peer','/users/member')
    assert '特邀审校员' in public and INFO['field'] in public and INFO['statement'] not in public
    assert INFO['evidence'] not in public
    page(c,'member','/staff/problem-corrections',404)
    decide(c,'publisher','revoke')
    assert '特邀审校员' not in page(c,'peer','/users/member')


def test_self_review_return_and_withdrawal(ids):
    c=ids
    post(c,'apply',422,**dict(INFO,evidence='javascript:alert(1)'))
    post(c,'apply',422,**dict(INFO,consent=''))
    post(c,'apply',who='reviewer2',**INFO)
    decide(c,'reviewer2','recommend',409)
    decide(c,'reviewer','recommend')
    decide(c,'reviewer2','approve',409)
    decide(c,'publisher','return')
    assert '经查公开资料' in page(c,'reviewer2')
    post(c,'apply',who='reviewer2',**INFO)
    post(c,'withdraw',409,who='peer',case=2)
    post(c,'withdraw',who='reviewer2',case=2)
    decide(c,'reviewer','recommend',409,case=2)
    assert INFO['statement'] not in page(c,'reviewer',STAFF+'?case=2')


def test_role_control_and_recheck_reviewer(ids):
    c=ids
    post(c,'apply',**INFO)
    decide(c,'reviewer','recommend')
    args=dict(target='reviewer',role='identity_reviewer',reason='复核人员轮换')
    post(c,'remove_role',404,path=STAFF,who='staff',**args)
    post(c,'add_role',422,path=STAFF,who='manager',**dict(args,role='identity_admin'))
    post(c,'add_role',409,path=STAFF,who='manager',**dict(args,target='manager'))
    post(c,'remove_role',path=STAFF,who='manager',**args)
    page(c,'reviewer',STAFF,404)
    decide(c,'publisher','approve',409)
    assert '复核人员轮换' in page(c,'manager',STAFF)
    post(c,'add_role',path=STAFF,who='manager',**dict(args,target='peer'))
    assert '数论与代数' in page(c,'peer',STAFF+'?state=returned')



def test_zju_exact_domain_and_unique_proof(ids,monkeypatch):
    c=ids
    monkeypatch.delenv('IDENTITY_MAIL_DOMAINS')
    for suffix in ('zuaa.zju.edu.cn','example.zju.edu.cn','zju.edu.cn.test','notzju.edu.cn','other.edu.cn'):
        post(c,'send',422,email='test@'+suffix)
    assert not c.outbox
    post(c,'send',email='sample@zju.edu.cn')
    post(c,'verify',code=code(c))
    post(c,'save',revision=1,show_mail='yes')
    assert '浙江大学邮箱已验证' in page(c,'peer','/users/member')
    with closing(connect(c.file)) as db,db:
        db.execute('UPDATE identity_mail_limits SET sent=sent-1000')
        assert not db.execute("SELECT * FROM identity_profiles WHERE domain LIKE '%@%'").fetchone()
    post(c,'send',who='peer',email='Sample@zju.edu.cn')
    post(c,'verify',409,who='peer',code=code(c))
    with closing(connect(c.file)) as db,db:
        db.execute('UPDATE identity_profiles SET valid_until=0')
    assert '浙江大学邮箱已验证' not in page(c,'peer','/users/member')


def test_private_data_export_and_erasure(ids,monkeypatch):
    from site_app.account_export import build_export
    from site_app import academic_identity
    c=ids
    post(c,'save',revision=0,school='样例大学')
    post(c,'apply',**INFO)
    post(c,'send',email='secret@campus.example')
    authorize(c,monkeypatch)
    with closing(connect(c.file)) as db,db:
        user=db.execute("SELECT * FROM users WHERE handle='member'").fetchone()
        data=build_export(db,user)['scope']
        assert data['academic_profile'][0]['school']=='样例大学'
        assert data['academic_applications'][0]['field']==INFO['field']
        assert 'secret@campus.example' not in json.dumps(data)
        academic_identity.erase(db,'member')
        for table in ('profiles','challenges','oauth','cases','events','mail_limits'):
            assert not db.execute('SELECT 1 FROM identity_'+table).fetchone()


def test_expired_authorization_and_role_guards(ids,monkeypatch):
    c=ids
    url=authorize(c,monkeypatch)
    with closing(connect(c.file)) as db,db:
        db.execute('UPDATE identity_oauth SET expires=0')
    page(c,'member',url,409)
    api='/api/v1/me/qualification-access?identity_reviewer=1'
    page(c,'reviewer',api)
    page(c,'staff',api,404)
    page(c,'reviewer',api+'&identity_approver=1',404)
    post(c,'approve',422,case=1)
    post(c,'apply',422,path=STAFF,who='publisher',**INFO)
    post(c,'apply',**INFO)
    page(c,'manager',STAFF+'?case=1',404)


def test_oauth_transport_keeps_secret_server_side(monkeypatch):
    from site_app import academic_links as links
    monkeypatch.setenv('ORCID_CLIENT_ID','APP-TEST')
    monkeypatch.setenv('ORCID_CLIENT_SECRET','example-secret')
    class Transport:
        status=200
        def __init__(self,host,timeout):
            assert host=='orcid.org'
        def request(self,method,path,body,headers):
            assert method=='POST' and path=='/oauth/token'
            data=parse_qs(body)
            assert data['client_secret']==['example-secret'] and data['code']==['abc']
        def getresponse(self):
            return self
        def read(self,size):
            return json.dumps({'access_token':'opaque','name':'hidden','orcid':OID}).encode()
        def close(self):
            pass
    monkeypatch.setattr(links.http.client,'HTTPSConnection',Transport)
    assert links.exchange('abc','https://trial.example.invalid'+HOME+'/orcid')==OID
