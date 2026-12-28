"""Campus share links are revocable shortcuts. Private notes require an explicit saved revision."""
from datetime import datetime, UTC
from html import escape
import re
from secrets import token_hex
from time import time

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from site_app.campus_friends import contact, friends
from site_app.campus_inbox import local_time
from site_app.campus_spaces import member, render, room_for
from site_app.errors import ApiError
from site_app.messages import _blocked
from site_app.trial_editions import is_member
from site_app.writes import _body, _check_staff_csrf, _db, _private_error, _run

HISTORY='/account/shares'
PRIVATE={'Cache-Control':'private, no-store','Referrer-Policy':'same-origin','X-Robots-Tag':'noindex, noarchive'}
SCOPES={'campus':'已登录校内成员','friend':'指定好友','space':'指定空间成员','direct':'原页面权限'}
CHANNELS={'link':'限时链接','friend':'好友转发','space':'空间转发',
          'copy':'复制原链接','native':'系统分享原链接','card':'导出原页卡片'}
SCHEMA="""
CREATE TABLE IF NOT EXISTS campus_share_links (
 code TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
 kind TEXT NOT NULL, ref TEXT NOT NULL, scope TEXT NOT NULL CHECK(scope IN ('campus','friend','space','direct')),
 target TEXT, channel TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL,
 revision INTEGER, revoked INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS share_links_owner ON campus_share_links(owner,created DESC);
CREATE INDEX IF NOT EXISTS share_links_target ON campus_share_links(scope,target);
CREATE TRIGGER IF NOT EXISTS share_friend_removed AFTER DELETE ON campus_friends BEGIN
 UPDATE campus_share_links SET revoked=1 WHERE scope='friend' AND
  ((target=OLD.sender AND owner=OLD.recipient) OR (target=OLD.recipient AND owner=OLD.sender));
END;
CREATE TRIGGER IF NOT EXISTS share_member_removed AFTER DELETE ON research_people BEGIN
 UPDATE campus_share_links SET revoked=1 WHERE owner=OLD.actor AND
  ((scope='space' AND target=OLD.room) OR (kind IN ('room','board','document') AND ref=OLD.room));
END;
CREATE TRIGGER IF NOT EXISTS share_user_closed AFTER UPDATE OF closed ON users WHEN NEW.closed=1 BEGIN
 DELETE FROM campus_share_links WHERE owner=NEW.forum_user_id OR (scope='friend' AND target=NEW.forum_user_id)
   OR (kind='profile' AND ref=NEW.handle);
END;
"""


def require(ok,status=404,message='链接不可用、已失效或没有阅读权限。'):
    if not ok:
        raise ApiError(status,'share',message)


def expiry(row):
    return local_time(datetime.fromtimestamp(row['expires'],UTC).isoformat())


def active(row,item):
    return (not row['revoked'] and row['scope']!='direct' and row['expires']>time()
            and row['revision']==item.get('revision'))


def lookup(db,code,owner=None):
    require(isinstance(code,str) and re.fullmatch('[a-f0-9]{32}',code))
    row=db.execute('SELECT * FROM campus_share_links WHERE code=?',(code,)).fetchone()
    require(row and (owner is None or row['owner']==owner))
    return row


def save(db,uid,item,channel,scope,target=None,hours=0):
    now=int(time())
    require(db.execute('SELECT count(*) FROM campus_share_links WHERE owner=? AND created>?',
                       (uid,now-3600)).fetchone()[0]<200,429,'操作过于频繁，请稍后再试。')
    code=token_hex(16)
    db.execute("""INSERT INTO campus_share_links(code,owner,kind,ref,scope,target,channel,created,expires,revision)
                  VALUES(?,?,?,?,?,?,?,?,?,?)""",(code,uid,item['kind'],item['ref'],scope,target,channel,now,
                                                now+hours*3600,item.get('revision')))
    return code


def create(db,user,item,data,channel='link'):
    uid=user['forum_user_id']
    scope=data.get('scope') if channel=='link' else channel
    ttl=str(data.get('ttl',''))
    if item['kind']=='note':
        require(data.get('consent')=='yes',422,'请确认只分享当前已保存版本。')
        require(str(item['revision'])==str(data.get('revision')),409,'笔记版本已变化，请重新打开分享页。')
    require(scope in ('campus','friend','space') and ttl in ('1','24','168','720'),422,'请核对分享范围和时长。')
    target=None
    if scope=='friend':
        target=contact(db,uid,data.get('handle',''))
        require(friends(db,uid,target),403,'仅可选择当前好友。')
        if item['private']:
            room_for(db,target,item['ref'])
        if item.get('target'):
            require(not _blocked(db,target,item['target']))
    elif scope=='space':
        target=str(data.get('dest',''))
        room_for(db,uid,target)
        require(not item['private'] or item['ref']==target,403,'私有空间内容仅能发到原空间。')
    else:
        require(not item['private'] and item['kind']!='note',403,'私有内容不能创建全校可用链接。')
    return save(db,uid,item,channel,scope,target,int(ttl))


def record(db,user,item,data):
    channel=data.get('channel')
    require(channel in ('copy','native','card') and item['kind']!='note',422,'无效的分享操作。')
    save(db,user['forum_user_id'],item,channel,'direct')


def resolve(db,request,user,code):
    from site_app.campus_sharing import source
    row=lookup(db,code)
    actor=user['forum_user_id']
    owner=row['owner']
    author=db.execute('SELECT * FROM users WHERE forum_user_id=?',(owner,)).fetchone()
    require(is_member(author) and not _blocked(db,actor,owner))
    require(not row['revoked'] and row['scope']!='direct' and row['expires']>time())
    if row['scope']=='friend':
        require(actor in (owner,row['target']) and friends(db,owner,row['target']))
    elif row['scope']=='space':
        room_for(db,owner,row['target'])
        room_for(db,actor,row['target'])
    else:
        require(row['scope']=='campus' and row['kind'] not in ('room','board','note','document'))
    if row['kind']=='note':
        item=source(db,request,author,'note',row['ref'])
    else:
        if actor!=owner and row['kind'] in ('board','room','document','discussion','profile'):
            source(db,request,author,row['kind'],row['ref'])
        item=source(db,request,user,row['kind'],row['ref'])
    require(active(row,item))
    return item,row


def guest(request,path):
    # The same generic preview is returned for every well-formed token, even if absent or revoked.
    origin=escape(request.app.state.settings.public_origin.rstrip('/'),quote=True)
    return HTMLResponse(f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mathesis · 校园学术分享</title>
<meta property="og:title" content="Mathesis · 校园学术分享">
<meta property="og:description" content="连接校园网络，登录后按分享范围查看。">
<meta property="og:type" content="website"><meta property="og:url" content="{origin}{path}">
<meta property="og:image" content="{origin}/static/mathesis-preview.png">
<meta itemprop="name" content="Mathesis · 校园学术分享">
<meta itemprop="image" content="{origin}/static/mathesis-preview.png">
<meta itemprop="description" content="连接校园网络，登录后按分享范围查看。">
<link rel="stylesheet" href="/static/campus-share.css?v=2"></head>
<body class="sh-guest"><main><img alt="" src="/static/mathesis-preview.png" width="80" height="80">
<h1>Mathesis · 校园学术分享</h1><p>请连接校园网，使用自己的已验证账号登录。分享范围由发送人设置。</p>
<a href="/login?next={path}">登录并查看分享 →</a></main></body></html>""",headers=PRIVATE)


def history(db,user,request):
    from site_app.campus_sharing import LABELS,SHARE,source
    uid=user['forum_user_id']
    raw=request.query_params.get('page','1')
    page=max(1,int(raw)) if raw.isdecimal() and len(raw)<=6 else 1
    rows=db.execute("""SELECT * FROM campus_share_links WHERE owner=? ORDER BY created DESC,rowid DESC
                       LIMIT 21 OFFSET ?""",(uid,20*(page-1))).fetchall()
    result=[]
    for row in rows[:20]:
        direct=row['scope']=='direct'
        state='原链接' if direct else '已撤销' if row['revoked'] else '已过期' if row['expires']<=time() else '有效'
        title=LABELS[row['kind']]
        try:
            item=source(db,request,user,row['kind'],row['ref'])
            if state=='有效' and not active(row,item):
                state='版本已变化'
            title=item['title']
        except ApiError:
            state='内容不可用'
        target=''
        if row['scope']=='friend':
            who=db.execute('SELECT handle FROM users WHERE forum_user_id=? AND closed=0',(row['target'],)).fetchone()
            if who and friends(db,uid,row['target']):
                target='@'+who[0]
        elif row['scope']=='space':
            try:
                target=room_for(db,uid,row['target'])['title']
            except ApiError:
                if state=='有效':
                    state='空间不可用'
        result.append(dict(code=row['code'],title=title,state=state,scope=SCOPES[row['scope']],
            channel=CHANNELS[row['channel']],target=target,deadline='' if direct else expiry(row),
            created=local_time(datetime.fromtimestamp(row['created'],UTC).isoformat()),
            url=SHARE+row['kind']+'/'+row['ref']+'?link='+row['code']))
    return dict(rows=result,more=len(rows)>20,page=page,csrf=user['csrf'])


def install(app):
    @app.get('/s/{code}',include_in_schema=False)
    def open_link(request:Request,code:str):
        with _db(request) as db:
            db.execute('BEGIN')
            user=member(db,request)
            try:
                item,row=resolve(db,request,user,code)
            except ApiError:
                require(False)
            data=dict(item=item,deadline=expiry(row),scope=SCOPES[row['scope']],code=code,
                      link=request.app.state.settings.public_origin+'/s/'+code)
        return render(request,data,template='shared_read.html')

    @app.get('/api/v1/me/shared/{code}',include_in_schema=False)
    def check(request:Request,code:str):
        with _db(request) as db:
            db.execute('BEGIN')
            user=member(db,request)
            resolve(db,request,user,code)
            return JSONResponse({'handle':user['handle']},headers=PRIVATE)

    @app.get(HISTORY,include_in_schema=False)
    def entries(request:Request):
        with _db(request) as db:
            db.execute('BEGIN')
            data=history(db,member(db,request),request)
        return render(request,data,template='share_history.html')

    @app.post(HISTORY,include_in_schema=False)
    async def update(request:Request):
        form=await _body(request)
        try:
            with _db(request) as db:
                def work():
                    user=member(db,request)
                    _check_staff_csrf(user,form)
                    row=lookup(db,form.get('code'),user['forum_user_id'])
                    if form.get('action')=='revoke':
                        require(row['scope']!='direct',422,'原链接不能撤销。')
                        db.execute('UPDATE campus_share_links SET revoked=1 WHERE code=?',(row['code'],))
                    elif form.get('action')=='delete':
                        db.execute('DELETE FROM campus_share_links WHERE code=?',(row['code'],))
                    else:
                        require(False,422,'请重新打开分享记录。')
                _run(db,work)
        except ApiError as error:
            return _private_error(request,error)
        return RedirectResponse(HISTORY,status_code=303,headers=PRIVATE)
