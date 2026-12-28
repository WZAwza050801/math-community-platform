"""Separate, revocable proofs of mailbox control and ORCID authorization."""
from email.message import EmailMessage
import hmac
import http.client
import json
import os
import re
import secrets
import sqlite3
import time
from urllib.parse import urlencode

from site_app.academic_identity import HOME, member, require, reset_visibility
from site_app.errors import ApiError
from site_app.pilot_mail import CampusMail, EMAIL
from site_app.writes import _check_staff_csrf, _db


def domains():
    # Zhejiang University IT Centre, https://zuits.zju.edu.cn/90691/list.htm
    return sorted({d.strip().lower() for d in os.getenv('IDENTITY_MAIL_DOMAINS','zju.edu.cn').split(',') if d.strip()})


def signature(request,*parts):
    return hmac.digest(request.app.state.settings.session_secret.encode(),
                       json.dumps(parts,separators=(',',':')).encode(),'sha256').hex()


def send(request,form):
    email=form.get('email','').strip().lower()
    domain=email.partition('@')[2]
    now=int(time.time())
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        user=member(db,request)
        _check_staff_csrf(user,form)
        owner=user['forum_user_id']
        require(EMAIL.fullmatch(email) and domain in domains() and '..' not in email
                and not email.startswith('.') and '.@' not in email and len(email)<=254,
                '请输入支持的校园邮箱，暂不接收其他域名或校友邮箱。',422)
        mail=CampusMail.from_settings(request.app.state.settings)
        key=signature(request,'campus-address',email)
        db.execute('DELETE FROM identity_mail_limits WHERE sent<=?',(now-86400,))
        db.execute('DELETE FROM identity_challenges WHERE expires<=?',(now,))
        recent=db.execute("""SELECT count(*),max(sent) FROM identity_mail_limits
                             WHERE owner=? OR mail_key=?""",(owner,key)).fetchone()
        require(recent[0]<8 and (not recent[1] or now-recent[1]>=60),
                '请至少等待一分钟，且每个账号或地址每日最多八次。',429)
        db.execute('INSERT INTO identity_mail_limits VALUES(?,?,?)',(owner,key,now))
        code=f'{secrets.randbelow(100000000):08d}'
        value=signature(request,'campus-code',owner,key,code)
        db.execute("""INSERT OR REPLACE INTO identity_challenges(owner,mail_key,domain,code_hash,expires)
                      VALUES(?,?,?,?,?)""",(owner,key,domain,value,now+600))
    msg=EmailMessage()
    msg['From'],msg['To']=mail.sender,email
    msg['Subject']='Mathesis · 校园邮箱验证'
    msg.set_content(f'你的校园邮箱验证码是 {code} ，10 分钟内有效。只在本人发起验证的学术身份页面输入。'
                    '请勿转发验证码。如非本人操作，请忽略此邮件。')
    try:
        mail._deliver(msg,'邮件暂未送出，请稍后重试。')
    except (ApiError,OSError) as exc:
        with _db(request) as db:
            db.execute('DELETE FROM identity_challenges WHERE owner=? AND code_hash=?',(owner,value))
        raise ApiError(503,'mail_unavailable','邮件暂未送出，请稍后重试。') from exc


def verify(request,form):
    now=int(time.time())
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        user=member(db,request)
        _check_staff_csrf(user,form)
        owner=user['forum_user_id']
        row=db.execute('SELECT * FROM identity_challenges WHERE owner=?',(owner,)).fetchone()
        require(row and row['expires']>now and row['attempts']<5 and row['domain'] in domains(),
                '请重新获取验证码。',422)
        key=row['mail_key']
        actual=signature(request,'campus-code',owner,key,form.get('code','').strip())
        match=hmac.compare_digest(actual,row['code_hash'])
        if match:
            db.execute('DELETE FROM identity_challenges WHERE owner=?',(owner,))
            db.execute("""UPDATE identity_profiles SET mail_key=NULL,domain=NULL,valid_until=NULL,
                          revision=revision+1 WHERE mail_key=? AND valid_until<=?""",(key,now))
            taken=db.execute('SELECT 1 FROM identity_profiles WHERE mail_key=? AND owner<>?',(key,owner)).fetchone()
            if not taken:
                db.execute('INSERT OR IGNORE INTO identity_profiles(owner) VALUES(?)',(owner,))
                reset_visibility(db,owner,'mail')
                db.execute("""UPDATE identity_profiles SET mail_key=?,domain=?,valid_until=?,revision=revision+1
                              WHERE owner=?""",(key,row['domain'],now+365*86400,owner))
        else:
            db.execute('UPDATE identity_challenges SET attempts=attempts+1 WHERE owner=?',(owner,))
    # Commit the attempt, including failures.
    require(match,'验证码不正确，连续五次错误后需要重新获取。',422)
    require(not taken,'该地址已有有效绑定，请先在原账号解除。')


def orcid_id(value):
    normalized=value.upper()
    require(re.fullmatch(r'[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]',normalized),
            '请核对 ORCID 格式。',422)
    total=0
    for n in normalized.replace('-','')[:-1]:
        total=(total+int(n))*2
    check=(12-total%11)%11
    require(normalized[-1]==('X' if check==10 else str(check)),'ORCID 校验位不正确。',422)
    return normalized


def configured():
    return bool(os.getenv('ORCID_CLIENT_ID','').strip() and os.getenv('ORCID_CLIENT_SECRET','').strip())


def callback_uri(request):
    return request.app.state.settings.public_origin.rstrip('/')+HOME+'/orcid'


def begin(db,request,user):
    require(configured(),'ORCID 官方授权待开通。',503)
    require(str(request.base_url).rstrip('/')==request.app.state.settings.public_origin.rstrip('/'),
            '请从本站 HTTPS 主域名重新打开学术身份页。')
    state=secrets.token_urlsafe(32)
    db.execute('INSERT OR REPLACE INTO identity_oauth VALUES(?,?,?)',(user['forum_user_id'],
               signature(request,'oauth',user['token'],state),int(time.time())+600))
    return 'https://orcid.org/oauth/authorize?'+urlencode(dict(client_id=os.environ['ORCID_CLIENT_ID'],
        redirect_uri=callback_uri(request),scope='/authenticate',response_type='code',state=state))


def exchange(code,redirect):
    # Fixed HTTPS endpoint, no redirects. Retain only the returned iD, never the token or name.
    client=http.client.HTTPSConnection('orcid.org',timeout=10)
    try:
        body=urlencode(dict(client_id=os.environ['ORCID_CLIENT_ID'],client_secret=os.environ['ORCID_CLIENT_SECRET'],
                            grant_type='authorization_code',code=code,redirect_uri=redirect))
        client.request('POST','/oauth/token',body,{'Accept':'application/json',
                       'Content-Type':'application/x-www-form-urlencoded'})
        response=client.getresponse()
        result=json.loads(response.read(65537)) if response.status==200 else {}
        require(isinstance(result,dict) and result.get('access_token') and isinstance(result.get('orcid'),str),
                '未能完成授权，请重新开始。',422)
        return orcid_id(result['orcid'])
    except (OSError,http.client.HTTPException,ValueError) as exc:
        raise ApiError(503,'orcid_unavailable','暂时无法连接 ORCID 服务。') from exc
    finally:
        client.close()


def finish(request):
    query=request.query_params
    require(configured(),'ORCID 官方授权待开通。',503)
    require(len(query.getlist('state'))==1 and len(query.getlist('code'))<=1,'授权参数无效。')
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        user=member(db,request)
        uid=user['forum_user_id']
        binding=signature(request,'oauth',user['token'],query['state'])
        row=db.execute('SELECT * FROM identity_oauth WHERE owner=?',(uid,)).fetchone()
        require(row and row['expires']>time.time() and hmac.compare_digest(binding,row['binding']),
                '授权已失效或登录账号已改变。')
        db.execute('DELETE FROM identity_oauth WHERE owner=?',(uid,))
        db.execute('INSERT OR IGNORE INTO identity_profiles(owner) VALUES(?)',(uid,))
        rev=db.execute('SELECT revision FROM identity_profiles WHERE owner=?',(uid,)).fetchone()[0]
    if 'error' in query:
        return 'cancel'
    code=query.get('code','')
    require(0<len(code)<1024,'缺少授权码。',422)
    ident=exchange(code,callback_uri(request))
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        require(member(db,request)['forum_user_id']==uid)
        try:
            changed=db.execute("""UPDATE identity_profiles SET orcid=?,link='',revision=revision+1
                                  WHERE owner=? AND revision=?""",(ident,uid,rev))
        except sqlite3.IntegrityError:
            raise ApiError(409,'orcid_in_use','该 ORCID 已绑定其他账号，请先解除。') from None
        require(changed.rowcount==1)
        reset_visibility(db,uid,'orcid')
    return 'linked'
