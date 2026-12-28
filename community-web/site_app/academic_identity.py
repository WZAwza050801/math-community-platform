"""Campus-only academic profiles and double review of voluntary applications."""
import json
import re
import time
from datetime import date
from urllib.parse import urlsplit

from site_app.errors import ApiError
from site_app.trial_editions import is_member, roles_of
from site_app.writes import _now, _require_user

HOME = '/account/identity'
STAFF = '/staff/qualifications'
REVIEW = 'identity_reviewer'
APPROVE = 'identity_approver'
ADMIN = 'identity_admin'
ROLES = {REVIEW:'资质初审员', APPROVE:'资质批准员'}
FIELDS = {'school':'学校','department':'学院或院系','major':'专业','level':'身份或学习阶段','year':'入学年份'}
LEVELS = ('本科生','硕士研究生','博士研究生','博士后','教师','科研人员','校友','其他')
LABELS = {**FIELDS,'mail':'校园邮箱域名','orcid':'ORCID','expert':'平台专家标识'}
STATES = {'pending':'待初审','recommended':'待批准','returned':'退回补充','approved':'已批准',
          'revoked':'已撤销','withdrawn':'已撤回'}
ACTIONS = {'apply':'提交申请','recommend':'初审通过','return':'退回补充','approve':'批准资质',
           'withdraw':'本人撤回','revoke':'撤销资质','add_role':'授予权限','remove_role':'收回权限'}

SCHEMA = """
CREATE TABLE IF NOT EXISTS identity_profiles (
 owner TEXT PRIMARY KEY REFERENCES users(forum_user_id), revision INTEGER NOT NULL DEFAULT 0,
 school TEXT NOT NULL DEFAULT '', department TEXT NOT NULL DEFAULT '', major TEXT NOT NULL DEFAULT '',
 level TEXT NOT NULL DEFAULT '', year TEXT NOT NULL DEFAULT '', visible TEXT NOT NULL DEFAULT '[]',
 mail_key TEXT UNIQUE, domain TEXT, valid_until INTEGER, orcid TEXT UNIQUE, link TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS identity_challenges (
 owner TEXT PRIMARY KEY REFERENCES users(forum_user_id), mail_key TEXT NOT NULL, domain TEXT NOT NULL,
 code_hash TEXT NOT NULL, expires INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS identity_mail_limits (owner TEXT NOT NULL, mail_key TEXT NOT NULL, sent INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS id_limit_time ON identity_mail_limits(sent);
CREATE TABLE IF NOT EXISTS identity_oauth (
 owner TEXT PRIMARY KEY REFERENCES users(forum_user_id), binding TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS identity_cases (
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL REFERENCES users(forum_user_id),
 field TEXT NOT NULL, evidence TEXT NOT NULL, statement TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','recommended','returned','approved','revoked','withdrawn')),
 reviewer TEXT, decision TEXT NOT NULL DEFAULT '', updated TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS identity_one_active ON identity_cases(owner)
 WHERE state IN ('pending','recommended','approved');
CREATE INDEX IF NOT EXISTS identity_history ON identity_cases(owner,id);
CREATE TABLE IF NOT EXISTS identity_events (
 id INTEGER PRIMARY KEY, case_id INTEGER, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT, role TEXT,
 reason TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS identity_case_events ON identity_events(case_id,id);
"""


def require(ok, message='记录已变化，请重新打开页面。', status=409):
    if not ok:
        raise ApiError(status,'academic_identity',message)


def text(form,key,limit,required=False):
    val=form.get(key,'').strip()
    require((val or not required) and len(val)<=limit and not re.search(r'[\x00-\x08\x0b-\x1f\x7f]',val),
            '请检查必填项和文字长度。',422)
    return val


def member(db,request,roles=None):
    user=_require_user(db,request)
    require(is_member(user) and (not roles or set(roles).intersection(roles_of(user))),
            '没有这条可访问的记录。',404)
    return user


def profile(db,owner):
    row=db.execute('SELECT * FROM identity_profiles WHERE owner=?',(owner,)).fetchone()
    result=dict(row) if row else dict.fromkeys(LABELS,'')
    result.update(visible=json.loads(row['visible']) if row else [],revision=row['revision'] if row else 0)
    result['mail']=result.get('domain') if (result.get('valid_until') or 0)>time.time() else None
    return result


def public(db,target,viewer):
    if not viewer or not is_member(target) or not is_member(viewer):
        return {}
    owner=target['forum_user_id']
    who=viewer['forum_user_id']
    if db.execute("""SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?)
                      OR (blocker_id=? AND blocked_id=?)""",(owner,who,who,owner)).fetchone():
        return {}
    p=profile(db,owner)
    show=p['visible']
    exposed={k:p[k] for k in FIELDS if k in show and p[k]}
    if 'mail' in show and p['mail']:
        exposed['mail']=p['mail']
    if 'orcid' in show and (p['orcid'] or p.get('link')):
        exposed['orcid']=p['orcid'] or p['link']
        exposed['authenticated']=bool(p['orcid'])
    if 'expert' in show:
        row=db.execute("SELECT field FROM identity_cases WHERE owner=? AND state='approved'",(owner,)).fetchone()
        if row:
            exposed['expert']=row[0]
    return exposed


def reset_visibility(db,owner,key):
    visible=[v for v in profile(db,owner)['visible'] if v!=key]
    db.execute('UPDATE identity_profiles SET visible=? WHERE owner=?',(json.dumps(visible),owner))


def edit(db,owner,form):
    from site_app.academic_links import orcid_id
    p=profile(db,owner)
    require(str(p['revision'])==form.get('revision'))
    db.execute('INSERT OR IGNORE INTO identity_profiles(owner) VALUES(?)',(owner,))
    action=form['action']
    if action=='save':
        values={k:text(form,k,80) for k in FIELDS}
        require(values['level'] in ('',*LEVELS),'请选择学习阶段。',422)
        year=values['year']
        require(not year or (re.fullmatch('[0-9]{4}',year) and 1900<=int(year)<=date.today().year),
                '请填写有效入学年份。',422)
        link=text(form,'link',80)
        if link:
            link=orcid_id(link.removeprefix('https://orcid.org/').rstrip('/'))
        if p['orcid']:
            link=''
        show=[k for k in LABELS if form.get('show_'+k)=='yes']
        db.execute("""UPDATE identity_profiles SET school=?,department=?,major=?,level=?,year=?,link=?,
                      visible=? WHERE owner=?""",(*values.values(),link,json.dumps(show),owner))
    elif action=='unlink_mail':
        db.execute('DELETE FROM identity_challenges WHERE owner=?',(owner,))
        db.execute('UPDATE identity_profiles SET mail_key=NULL,domain=NULL,valid_until=NULL WHERE owner=?',(owner,))
        reset_visibility(db,owner,'mail')
    elif action=='unlink_orcid':
        db.execute('DELETE FROM identity_oauth WHERE owner=?',(owner,))
        db.execute("UPDATE identity_profiles SET orcid=NULL,link='' WHERE owner=?",(owner,))
        reset_visibility(db,owner,'orcid')
    db.execute('UPDATE identity_profiles SET revision=revision+1 WHERE owner=?',(owner,))


def log(db,case,who,action,reason='',target=None,role=None):
    db.execute("""INSERT INTO identity_events(case_id,actor,action,target,role,reason,created)
                  VALUES(?,?,?,?,?,?,?)""",(case,who,action,target,role,reason,_now()))


def submit(db,owner,form):
    field=text(form,'field',70,True)
    evidence=text(form,'evidence',400,True)
    statement=text(form,'statement',1500,True)
    require(form.get('consent')=='yes','请阅读并确认审核范围。',422)
    # Only link to publicly readable pages. Never fetch a user-supplied URL on the server.
    try:
        url=urlsplit(evidence)
        valid=(url.scheme=='https' and url.hostname and '.' in url.hostname and not url.username
               and not url.password and not url.port and not url.query and not url.fragment
               and re.fullmatch(r'[A-Za-z0-9.-]+',url.netloc) and not re.search(r'[\s\\]',evidence))
    except ValueError:
        valid=False
    require(valid,'请提供公开的 HTTPS 个人主页，不含账号、查询参数或访问凭据。',422)
    require(not db.execute("""SELECT 1 FROM identity_cases WHERE owner=?
              AND state IN ('pending','recommended','approved')""",(owner,)).fetchone(),'已有在审或有效资质。')
    count=db.execute("SELECT count(*) FROM identity_cases WHERE owner=? AND updated>=date('now')",(owner,)).fetchone()[0]
    require(count<5,'今日申请次数已达上限。',429)
    case=db.execute("""INSERT INTO identity_cases(owner,field,evidence,statement,state,updated)
                       VALUES(?,?,?,?,'pending',?)""",(owner,field,evidence,statement,_now())).lastrowid
    log(db,case,owner,'apply')


def get_case(db,raw):
    require(raw and re.fullmatch('[1-9][0-9]{0,14}',raw),'没有此申请。',404)
    case=db.execute("""SELECT a.*,u.handle,u.email_verified,u.closed FROM identity_cases a
                       JOIN users u ON u.forum_user_id=a.owner WHERE a.id=?""",(raw,)).fetchone()
    require(case and is_member(case),'没有此申请。',404)
    return case


def decide(db,user,form):
    who=user['forum_user_id']
    action=form['action']
    case=get_case(db,form.get('case'))
    old=case['state']
    reason=''
    reviewer=case['reviewer']
    if action=='withdraw':
        require(who==case['owner'] and old in ('pending','recommended','approved','returned','revoked'))
        new='withdrawn'
    else:
        require(who!=case['owner'],'不能审核自己的申请。')
        reason=text(form,'reason',600,True)
        if action=='recommend':
            require(old=='pending')
            reviewer=who
            new='recommended'
        elif action=='approve':
            require(old=='recommended' and reviewer!=who,'请由另一位批准员核对初审意见。')
            first=db.execute('SELECT * FROM users WHERE forum_user_id=?',(reviewer,)).fetchone()
            require(is_member(first) and REVIEW in roles_of(first),'初审权限已失效，请退回重审。')
            new='approved'
        elif action=='return':
            require((old=='pending' and REVIEW in roles_of(user)) or
                    (old=='recommended' and APPROVE in roles_of(user)))
            new='returned'
        else:
            require(action=='revoke' and old=='approved')
            new='revoked'
    if new=='withdrawn':
        db.execute("UPDATE identity_cases SET evidence='',statement='',field='' WHERE id=?",(case['id'],))
        db.execute("UPDATE identity_events SET reason='' WHERE case_id=?",(case['id'],))
    if old=='approved' or new=='approved':
        reset_visibility(db,case['owner'],'expert')
        db.execute('UPDATE identity_profiles SET revision=revision+1 WHERE owner=?',(case['owner'],))
    db.execute('UPDATE identity_cases SET state=?,reviewer=?,decision=?,updated=? WHERE id=?',
               (new,reviewer,reason,_now(),case['id']))
    log(db,case['id'],who,action,reason)


def manage(db,user,form):
    role=form.get('role')
    require(role in ROLES,'只能调整资质初审和批准权限。',422)
    target=db.execute('SELECT * FROM users WHERE handle=?',(text(form,'target',64,True),)).fetchone()
    require(is_member(target),'请选择已验证且未注销的账号。',422)
    who=user['forum_user_id']
    uid=target['forum_user_id']
    require(uid!=who,'不能修改自己的权限。')
    action=form['action']
    roles=list(roles_of(target))
    if action=='add_role':
        require(role not in roles)
        roles.append(role)
    else:
        require(role in roles)
        roles=[r for r in roles if r!=role]
        if role==REVIEW:
            for row in db.execute("SELECT id FROM identity_cases WHERE state='recommended' AND reviewer=?",(uid,)).fetchall():
                reason='初审权限变更，请重新申请。'
                db.execute("UPDATE identity_cases SET state='returned',decision=?,updated=? WHERE id=?",(reason,_now(),row[0]))
                log(db,row[0],who,'return',reason)
    reason=text(form,'reason',400,True)
    db.execute('UPDATE users SET roles=? WHERE forum_user_id=?',(json.dumps(roles),uid))
    log(db,None,who,action,reason,uid,role)


def erase(db,owner):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='identity_profiles'").fetchone():
        return
    db.execute("DELETE FROM identity_events WHERE case_id IN (SELECT id FROM identity_cases WHERE owner=?)",(owner,))
    for table in ('identity_cases','identity_challenges','identity_profiles','identity_oauth','identity_mail_limits'):
        db.execute(f'DELETE FROM {table} WHERE owner=?',(owner,))
