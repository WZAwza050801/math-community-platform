"""Publisher view of member releases. A rollback appends a release without rewriting history."""
import hmac
import json
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app import audit_store
from site_app.contact import _form
from site_app.errors import ApiError
from site_app.expert_actions import actor, check_formulas, require
from site_app.expert_batch import SIZE
from site_app.expert_store import edition_sources
from site_app.peer_review import differences
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.trial_corrections import PUBLISH, _number, _text
from site_app.trial_editions import content_digest, current, reindex_edition
from site_app.writes import INTENT, _check_staff_csrf, _db, _html, _now


ROOT = '/staff/releases'
TABS = {'reviewed':'已发布', 'multiple':'多个版本', 'pending':'待审试读'}


def _filters(request):
    query = request.query_params
    tab = query.get('tab')
    raw = query.get('page','')
    return dict(tab=tab if tab in TABS else 'reviewed', q=query.get('q','').strip()[:120],
                page=max(1,int(raw)) if raw.isdecimal() and len(raw)<7 else 1)


def _url(params, uid=None, rollback=False, **changes):
    path = ROOT + ('/'+uid if uid else '') + ('/rollback' if rollback else '')
    query = urlencode({k:v for k,v in {**params,**changes}.items() if v and not (k=='page' and v==1)})
    return path+('?'+query if query else '')


def _listing(db, params):
    rows = db.execute("""SELECT r.*,e.title,ev.created_at,u.handle,b.target,
        (SELECT count(*) FROM trial_release_events x WHERE x.uid=r.uid) AS total
        FROM trial_releases r JOIN trial_editions e USING(uid,version)
        JOIN trial_release_events ev USING(uid,version)
        LEFT JOIN users u ON u.forum_user_id=ev.actor
        LEFT JOIN expert_rollbacks b USING(uid,version)
        ORDER BY ev.created_at DESC,r.uid""")
    counts = dict.fromkeys(TABS,0)
    matches = []
    term = params['q'].casefold().removeprefix('@')
    for row in rows:
        if term and term not in ' '.join([row['uid'],row['title'],row['handle'] or '']).casefold():
            continue
        groups = [row['review']]
        if row['total']>1:
            groups.append('multiple')
        for key in groups:
            counts[key]+=1
        if params['tab'] in groups:
            matches.append(row)
    pages = max(1,(len(matches)+SIZE-1)//SIZE)
    page = params['page'] = min(params['page'],pages)
    return dict(rows=matches[(page-1)*SIZE:page*SIZE], total=len(matches), tabs=TABS, counts=counts,
                pages=pages, filters=params, href=lambda **kw:_url(params,**kw))


def _versions(db, uid):
    live = current(db,uid)
    require(live,'没有这条可访问的记录。',404)
    rows = db.execute("""SELECT e.*,ev.reason,ev.created_at AS published,ev.actor,u.handle,b.target,
        a.content_sha AS approved,a.actor AS reviewer,a.reason AS approval,a.created_at AS reviewed_at
        FROM trial_release_events ev JOIN trial_editions e USING(uid,version)
        LEFT JOIN trial_approvals a USING(uid,version)
        LEFT JOIN expert_rollbacks b USING(uid,version)
        LEFT JOIN users u ON u.forum_user_id=ev.actor
        WHERE ev.uid=? ORDER BY e.version DESC""",(uid,))
    versions = {}
    sources = edition_sources(db,uid)
    for row in rows:
        v = row['version']
        valid = (row['source_sha']==live['source_sha'] and
                 row['content_sha']==content_digest(row['title'],row['markdown']))
        approved = bool(row['approved']==row['content_sha'] and row['reviewer'] and row['approval'].strip())
        versions[v] = dict(row, label=f'v{v}', valid=valid, reviewed=approved,
                           source=sources[v]['source'] if v in sources else '')
    base = live['version']
    require(base in versions,'缺少当前版本的发布记录。')
    return versions,base


def _doc(versions, v):
    require(v in versions,'找不到该题的发布版本。',404)
    row = versions[v]
    require(row['valid'],'版本内容或原始来源校验失败。')
    return row


def _eligible(before, target):
    return (target['valid'] and target['reviewed'] and target['version']<before['version']
            and (target['content_sha'],target['source'])!=(before['content_sha'],before['source']))


def _pair(db, uid, base, target):
    versions,active = _versions(db,uid)
    require(active==base,'当前版本已变化，请返回历史重新核对。')
    before,after = _doc(versions,base),_doc(versions,target)
    require(_eligible(before,after),'只能回滚到内容不同、审核通过且已经发布的历史版本。')
    return before,after


def _seal(request, who, intent, before, after):
    fields = ('uid','version','content_sha','source_sha','source','reviewer','approval','reviewed_at','published')
    value = ['release-rollback',who,intent,[[row[k] for k in fields] for row in (before,after)]]
    return hmac.digest(request.app.state.settings.session_secret.encode(),json.dumps(value).encode(),'sha256').hex()


def _check(db, request, uid, form):
    user = actor(db,request,PUBLISH)
    _check_staff_csrf(user,form)
    who = user['forum_user_id']
    intent = form.get('intent','')
    require(INTENT.fullmatch(intent) and form.get('confirm')=='yes','请核对目标版本并勾选确认。',422)
    reason = _text(form,'reason',3000)
    base,target = (_number(form.get(k)) for k in ('base','target'))
    seal = form.get('seal','')
    payload = digest(json.dumps([uid,base,target,seal,reason]))
    replay = db.execute('SELECT payload FROM expert_rollbacks WHERE actor=? AND intent=?',(who,intent)).fetchone()
    if replay:
        require(replay[0]==payload,'操作编号已用于其他回滚。')
        return None
    before,after = _pair(db,uid,base,target)
    require(hmac.compare_digest(seal.encode(),_seal(request,who,intent,before,after).encode()),
            '确认内容不匹配，请重新核对版本。')
    return who,intent,payload,reason,before,after


def _restore(request, uid, form):
    with _db(request) as db:
        db.execute('BEGIN')
        checked = _check(db,request,uid,form)
        if not checked:
            return
        doc = checked[-1]
    fingerprint = check_formulas(doc['version'],doc['title'],doc['markdown'])
    with _db(request) as db:
        db.execute('BEGIN IMMEDIATE')
        checked = _check(db,request,uid,form)
        if not checked:
            return
        who,intent,payload,reason,before,doc = checked
        require(fingerprint==renderer_sha256(),'公式检查环境已变化，请重新核对。')
        version = db.execute('SELECT max(version)+1 FROM trial_editions WHERE uid=?',(uid,)).fetchone()[0]
        now = _now()
        db.execute('INSERT INTO trial_editions VALUES(?,?,?,?,?,?,?,?,?)',
                   (uid,version,before['version'],doc['title'],doc['markdown'],doc['source_sha'],
                    doc['content_sha'],doc['created_by'],now))
        # The exact old content retains its original approval and timestamp.
        db.execute('INSERT INTO trial_approvals VALUES(?,?,?,?,?,?)',
                   (uid,version,doc['content_sha'],doc['reviewer'],doc['approval'],doc['reviewed_at']))
        db.execute('INSERT INTO trial_release_events VALUES(?,?,?,?,?)',(uid,version,who,reason,now))
        db.execute('INSERT INTO expert_rollbacks VALUES(?,?,?,?,?,?)',
                   (uid,version,doc['version'],who,intent,payload))
        db.execute("UPDATE trial_releases SET version=?,review='reviewed' WHERE uid=?",(version,uid))
        reindex_edition(db,uid,doc['title'],doc['markdown'])
        audit_store.record(db,who,'expert','rollback',uid,role=PUBLISH,version=version)


def install(app, context):
    def page(user):
        return dict(context(user,ROOT),publication=True,release_history=True,staff_role=PUBLISH)

    @app.get(ROOT,include_in_schema=False)
    def listing(request: Request):
        with _db(request) as db:
            db.execute('BEGIN')
            data = page(actor(db,request,PUBLISH))
            data.update(_listing(db,_filters(request)))
        return _html(request,'release_list.html',data)

    @app.get(ROOT+'/{uid}',include_in_schema=False)
    def history(request: Request, uid:str):
        params = _filters(request)
        query = request.query_params
        with _db(request) as db:
            db.execute('BEGIN')
            data = page(actor(db,request,PUBLISH))
            versions,base = _versions(db,uid)
            previous = next((v for v in versions if v<base),base)
            left = _number(query.get('left',str(previous)))
            right = _number(query.get('right',str(base)))
            before,after = _doc(versions,left),_doc(versions,right)
            receipt = None
            token = query.get('completed','')
            if INTENT.fullmatch(token):
                receipt = db.execute("""SELECT target,version FROM expert_rollbacks
                    WHERE actor=? AND uid=? AND intent=?""",(data['me'],uid,token)).fetchone()
            data.update(uid=uid,versions=versions,live=versions[base],before=before,after=after,
                        differences=differences(before,after),receipt=receipt,back=_url(params),
                        href=lambda **kw:_url(params,uid,**kw),filters=params,
                        eligible=lambda row:_eligible(versions[base],row))
        return _html(request,'release_history.html',data)

    def confirm(request, uid, error=None, form=None):
        params = _filters(request)
        with _db(request) as db:
            db.execute('BEGIN')
            data = page(actor(db,request,PUBLISH))
            data.update(uid=uid,back=_url(params,uid),error=error,submitted=form or {},rollback=True)
            if not error or error.status!=409:
                base,target = (_number(request.query_params.get(k)) for k in ('base','target'))
                before,after = _pair(db,uid,base,target)
                data.update(before=before,after=after,differences=differences(before,after),
                            seal=_seal(request,data['me'],data['intent'],before,after),
                            action=_url(params,uid,True,base=base,target=target))
        return _html(request,'release_rollback.html',data,error.status if error else 200)

    @app.get(ROOT+'/{uid}/rollback',include_in_schema=False)
    def rollback(request: Request, uid:str):
        return confirm(request,uid)

    @app.post(ROOT+'/{uid}/rollback',include_in_schema=False)
    async def restore(request: Request, uid:str):
        form = await _form(request)
        try:
            require(all(form.get(k) and form[k]==request.query_params.get(k) for k in ('base','target')),
                    '回滚版本已变化，请重新核对。')
            await run_in_threadpool(_restore,request,uid,form)
        except ApiError as exc:
            if exc.status not in (409,422,503):
                raise
            return await run_in_threadpool(confirm,request,uid,exc,form)
        return RedirectResponse(_url(_filters(request),uid,completed=form['intent']),status_code=303,
                                headers={'Cache-Control':'private, no-store'})
