"""Private correction cases and atomic release of reviewed trial editions."""

from datetime import datetime, timedelta, timezone
import difflib
import json
import re
import secrets
import subprocess
from urllib.parse import quote, urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from site_app import reading_corrections
from site_app.contact import CONTROL, _form
from site_app.errors import ApiError
from site_app.trial_traffic import report as traffic_report
from site_app.problem_editorial_store import digest
from site_app.research_access_l184 import may_read_candidates
from site_app.research_aux_math_l188 import renderer_sha256
from site_app.trial_editions import content_digest, current, is_member, reindex_edition, roles_of
from site_app.writes import _check_staff_csrf, _db, _html, _new_intent, _notify, _now, _require_user


LABELS = {'received': '已收到', 'reviewing': '审校中', 'awaiting_release': '待发布',
          'accepted': '已采纳', 'rejected': '未采纳', 'fixed': '已更正', 'withdrawn': '已关闭'}
NOT_FOUND = '没有这条可访问的记录。'
REVIEW = 'archive_editor'
PUBLISH = 'archive_publisher'


def _actor(conn, request, role=None):
    actor = _require_user(conn, request)
    if not is_member(actor) or not may_read_candidates(conn, request) or (role and role not in roles_of(actor)):
        raise ApiError(404, 'not_found', NOT_FOUND)
    return actor


def _check_can_submit_action(request):
    with _db(request) as conn:
        actor = _actor(conn, request)
        if not any(role in roles_of(actor) for role in (REVIEW, PUBLISH)):
            raise ApiError(404, 'not_found', NOT_FOUND)


def _require_edition(conn, uid):
    edition = current(conn, uid)
    if edition is None:
        raise ApiError(404, 'not_found', NOT_FOUND)
    return edition


def _case(conn, case_id, owner=None):
    row = conn.execute('SELECT * FROM campus_corrections WHERE id=? AND state<>\'withdrawn\'', (case_id,)).fetchone()
    if not row or (owner is not None and row['user_id'] != owner):
        raise ApiError(404, 'not_found', NOT_FOUND)
    return row


def _number(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,12}', value):
        raise ApiError(422, 'invalid_field', '版本格式无效。')
    return int(value)


def _text(form, key, limit, *, required=True):
    value = form.get(key, '').strip()
    if (required and not value) or len(value) > limit or CONTROL.search(value):
        raise ApiError(422, 'invalid_field', f'请检查输入，最多 {limit} 个字。')
    return value


def _conflict():
    raise ApiError(409, 'version_conflict', '题目或处理记录已有更新，请重新打开后核对。')


def _intent(conn, actor, form, target):
    intent = form.get('intent', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', intent):
        raise ApiError(422, 'invalid_field', '请重新打开表单后提交。')
    payload = digest(json.dumps([target, {k: v for k, v in form.items() if k != 'csrf'}],
                                sort_keys=True, ensure_ascii=False))
    saved = conn.execute("""SELECT payload_sha,case_id FROM trial_correction_intents WHERE actor=? AND intent=?
        UNION ALL SELECT payload_sha,case_id FROM reading_correction_events WHERE actor=? AND intent=?""",
        (actor, intent, actor, intent)).fetchone()
    if saved and saved['payload_sha'] != payload:
        raise ApiError(409, 'intent_conflict', '这次提交标识已经用于别的操作。')
    return intent, payload, saved['case_id'] if saved else None


def _remember(conn, actor, intent, payload, case_id):
    conn.execute('INSERT INTO trial_correction_intents VALUES (?,?,?,?)', (actor, intent, payload, case_id))


def _receipt_url(case_id):
    return f'/account/problem-corrections/{case_id}'


def _event(conn, case_id, actor, action, before, after, reason=''):
    conn.execute('''INSERT INTO trial_correction_events(case_id,actor,action,from_state,to_state,reason,created_at)
        VALUES (?,?,?,?,?,?,?)''', (case_id, actor, action, before, after, reason, _now()))


def _new_case(conn, owner, edition, location, body, source, actor, contact_id=None):
    case_id = 'pc-' + secrets.token_hex(12)
    conn.execute('''INSERT INTO trial_corrections
        (id,user_id,uid,seen_version,location,body,source,state,contact_id,created_at)
        VALUES (?,?,?,?,?,?,?,'received',?,?)''',
        (case_id, owner, edition['uid'], edition['version'], location, body, source, contact_id, _now()))
    _event(conn, case_id, actor, 'transfer' if contact_id else 'submit', None, 'received')
    return case_id


def _change_case(conn, case, actor, action, state, reason, *, proposal=None, released=None, reply=''):
    conn.execute('''UPDATE trial_corrections SET state=?,revision=revision+1,assignee=?,
        proposal_version=COALESCE(?,proposal_version),published_version=?,reply=? WHERE id=?''',
        (state, actor, proposal, released, reply, case['id']))
    _event(conn, case['id'], actor, action, case['state'], state, reason)
    if state in ('rejected', 'fixed') and case['user_id']:
        message = '你提交的题卡纠错已更正，请在「我的题卡纠错」查看。' if state == 'fixed' else '你提交的题卡纠错有处理结果，请在「我的题卡纠错」查看。'
        _notify(conn, case['user_id'], message, None, None, event_key=f"trial-correction:{case['id']}:{state}")


def _review(conn, case, actor, action, form, edition):
    if case['state'] not in ('received', 'reviewing', 'awaiting_release'):
        _conflict()
    reason = _text(form, 'reason', 4000)
    if action in ('take', 'reject'):
        if action == 'take' and case['state'] == 'awaiting_release':
            _conflict()
        reply = _text(form, 'reply', 4000) if action == 'reject' else ''
        _change_case(conn, case, actor, action, 'reviewing' if action == 'take' else 'rejected', reason, reply=reply)
        return
    if _number(form.get('base')) != edition['version']:
        _conflict()
    if action == 'propose':
        title, markdown = _text(form, 'title', 300), _text(form, 'markdown', 24000)
        checksum = content_digest(title, markdown)
        if checksum == edition['content_sha']:
            raise ApiError(422, 'invalid_field', '请提交有改动的稿件。')
        version = conn.execute('SELECT max(version)+1 FROM trial_editions WHERE uid=?', (case['uid'],)).fetchone()[0]
        conn.execute('INSERT INTO trial_editions VALUES(?,?,?,?,?,?,?,?,?)',
                     (case['uid'], version, edition['version'], title, markdown, edition['source_sha'],
                      checksum, actor, _now()))
        _change_case(conn, case, actor, action, 'reviewing', reason, proposal=version)
    elif action == 'approve':
        proposal = _proposal(conn, case, edition, form)
        if case['state'] != 'reviewing':
            _conflict()
        conn.execute('INSERT INTO trial_approvals VALUES(?,?,?,?,?,?)',
                     (case['uid'], proposal['version'], proposal['content_sha'], actor, reason, _now()))
        _change_case(conn, case, actor, action, 'awaiting_release', reason)


def _proposal(conn, case, edition, form):
    if _number(form.get('proposal')) != case['proposal_version']:
        _conflict()
    row = conn.execute('SELECT * FROM trial_editions WHERE uid=? AND version=?',
                       (case['uid'], case['proposal_version'])).fetchone()
    if (not row or row['base_version'] != edition['version'] or row['source_sha'] != edition['source_sha']
            or row['content_sha'] != content_digest(row['title'], row['markdown'])):
        _conflict()
    return row


def _publish(conn, case, actor, form, edition, audited):
    reason, reply = _text(form, 'reason', 4000), _text(form, 'reply', 4000)
    if case['state'] != 'awaiting_release' or _number(form.get('base')) != edition['version']:
        _conflict()
    proposal = _proposal(conn, case, edition, form)
    version = proposal['version']
    approved = conn.execute('SELECT 1 FROM trial_approvals WHERE uid=? AND version=? AND content_sha=?',
                            (case['uid'], version, proposal['content_sha'])).fetchone()
    if not approved or audited != (proposal['content_sha'], renderer_sha256()):
        _conflict()
    n = conn.execute("UPDATE trial_releases SET version=?,review='reviewed' WHERE uid=? AND version=?",
                     (version, case['uid'], edition['version'])).rowcount
    if n != 1:
        _conflict()
    conn.execute('INSERT INTO trial_release_events VALUES(?,?,?,?,?)', (case['uid'], version, actor, reason, _now()))
    reindex_edition(conn, case['uid'], proposal['title'], proposal['markdown'])
    _change_case(conn, case, actor, 'publish', 'fixed', reason, released=version, reply=reply)
    # The submitter already gets a receipt. Do not expose the case or its author to readers.
    for favorite in conn.execute('SELECT user_id FROM problem_favorites WHERE problem_uid=? AND user_id IS NOT ?',
                                 (case['uid'], case['user_id'])):
        _notify(conn, favorite['user_id'], '你收藏的题目已更新。', None, None,
                event_key=f"trial-release:{case['uid']}:{version}")


def _audit_for_publication(request, case_id, form):
    from site_app.problem_editorial_latex import render_many

    # Perform rendering outside the SQLite writer transaction. Recheck the exact
    # content and current authorization in the write transaction afterwards.
    with _db(request) as conn:
        actor = _actor(conn, request, PUBLISH)
        _check_staff_csrf(actor, form)
        _, _, replay = _intent(conn, actor['forum_user_id'], form, case_id)
        if replay:
            return None
        case = _case(conn, case_id)
        edition = _require_edition(conn, case['uid'])
        if (case['state'] != 'awaiting_release' or case['revision'] != _number(form.get('revision'))
                or _number(form.get('base')) != edition['version']):
            _conflict()
        proposal = _proposal(conn, case, edition, form)
    fingerprint = renderer_sha256()
    try:
        audits = render_many([('title', proposal['version'], proposal['title']),
                              ('body', proposal['version'], proposal['markdown'])])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise ApiError(503, 'renderer_unavailable', '公式检查暂不可用，请稍后重试。') from exc
    if set(audits) != {'title', 'body'} or any(row['fallbacks'] or row['warning'] for row in audits.values()):
        raise ApiError(422, 'formula_check_failed', '新稿仍有公式需要修正，请核对后重新送审。')
    return proposal['content_sha'], fingerprint


def _submit_member(request, uid, form):
    with _db(request) as conn:
        conn.execute('BEGIN IMMEDIATE')
        member = _actor(conn, request)
        _check_staff_csrf(member, form)
        actor = member['forum_user_id']
        intent, payload, replay = _intent(conn, actor, form, uid)
        if replay:
            _case(conn, replay, actor)
            return replay
        since = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        if conn.execute('SELECT count(*) FROM campus_corrections WHERE user_id=? AND created_at>=?',
                        (actor, since)).fetchone()[0] >= 8:
            raise ApiError(429, 'rate_limited', '纠错提交过于频繁，请稍后再试。')
        location = _text(form, 'location', 250)
        body = _text(form, 'body', 4000)
        source = _text(form, 'source', 1000, required=form.get('kind') == 'evidence')
        if 'snapshot' in form:
            draft = getattr(request.app.state, 'expert_index', {}).get(uid)
            if not draft:
                raise ApiError(404, 'not_found', NOT_FOUND)
            if form['snapshot'] != request.app.state.expert_snapshot or 'version' in form:
                _conflict()
            case_id = 'dc-' + secrets.token_hex(12)
            conn.execute("""INSERT INTO reading_corrections
                (id,user_id,uid,snapshot,draft_title,location,body,source,state,created_at)
                VALUES (?,?,?,?,?,?,?,?,'received',?)""",
                (case_id,actor,uid,form['snapshot'],draft['title'],location,body,source,_now()))
            reading_corrections.record(conn, case_id, actor, 'submit', '', intent, payload)
            return case_id
        edition = _require_edition(conn, uid)
        if _number(form.get('version')) != edition['version']:
            _conflict()
        case_id = _new_case(conn, actor, edition, location, body, source, actor)
        _remember(conn, actor, intent, payload, case_id)
        return case_id


def _submit_action(request, case_id, form):
    action = form.get('action')
    if action not in ('take', 'propose', 'approve', 'reject', 'publish', 'accept', 'confirm'):
        raise ApiError(422, 'invalid_field', '无效的操作。')
    role = PUBLISH if action == 'publish' else REVIEW
    audited = _audit_for_publication(request, case_id, form) if action == 'publish' else None
    with _db(request) as conn:
        conn.execute('BEGIN IMMEDIATE')
        actor = _actor(conn, request, role)
        _check_staff_csrf(actor, form)
        actor_id = actor['forum_user_id']
        intent, payload, replay = _intent(conn, actor_id, form, case_id)
        if replay:
            _case(conn, case_id)
            return
        case = _case(conn, case_id)
        if case['revision'] != _number(form.get('revision')):
            _conflict()
        if case['snapshot']:
            if action == 'publish':
                _conflict()
            return reading_corrections.review(conn, request, case, actor_id, action, form, intent, payload)
        if action in ('accept','confirm'):
            _conflict()
        edition = _require_edition(conn, case['uid'])
        if action == 'publish':
            _publish(conn, case, actor_id, form, edition, audited)
        else:
            _review(conn, case, actor_id, action, form, edition)
        _remember(conn, actor_id, intent, payload, case_id)


def _listing(conn, request, actor, *, staff=False):
    roles = roles_of(actor)
    role = next((r for r in (REVIEW, PUBLISH, 'staff') if r in roles), None) if staff else None
    if staff and not role:
        raise ApiError(404, 'not_found', NOT_FOUND)
    path = '/staff/problem-corrections' if staff else '/account/problem-corrections'
    params = request.query_params
    state = params.get('state', 'pending' if role == REVIEW else 'awaiting_release' if role == PUBLISH else '')
    scope = params.get('scope', '')
    q = params.get('q', '').strip()
    offset = _number(params.get('offset', '0'))
    states = {k:v for k,v in LABELS.items() if k != 'withdrawn'}
    if role == PUBLISH:
        states = {k:states[k] for k in ('awaiting_release','fixed')}
    if (state not in ('', 'pending', *states) or scope not in ('', 'main', 'draft')
            or len(q)>100 or CONTROL.search(q)):
        raise ApiError(422, 'invalid_field', '请检查筛选条件。')
    where, args = ["c.state<>'withdrawn'"], []
    if not staff:
        where.append('c.user_id=?')
        args.append(actor['forum_user_id'])
    elif role == PUBLISH:
        where.append("c.snapshot IS NULL AND c.state IN ('awaiting_release','fixed')")
    if scope:
        where.append('c.snapshot IS ' + ('NOT NULL' if scope=='draft' else 'NULL'))
    if q:
        where.append('(instr(lower(c.id),lower(?)) OR instr(lower(c.uid),lower(?)))')
        args.extend((q,q))
    match = ' AND '.join(where)
    counts = dict(conn.execute(f'SELECT c.state,count(*) FROM campus_corrections c WHERE {match} GROUP BY c.state',args))
    pending = ('received','reviewing','awaiting_release')
    counts[''] = sum(counts.values())
    counts['pending'] = sum(counts.get(k,0) for k in pending)
    if state == 'pending':
        where.append("c.state IN ('received','reviewing','awaiting_release')")
    elif state:
        where.append('c.state=?')
        args.append(state)
    total = counts.get(state,0)
    size = 50
    offset = min(offset, max(0,(total-1)//size)*size)
    order = 'c.created_at,c.id' if staff else 'c.created_at DESC,c.id DESC'
    rows = conn.execute(f"""SELECT c.id,c.uid,c.snapshot,c.state,c.created_at,c.seen_version,
                            COALESCE(c.draft_title,e.title) AS title
                            FROM campus_corrections c LEFT JOIN trial_editions e
                            ON e.uid=c.uid AND e.version=c.seen_version
                            WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?""",
                        [*args,size,offset]).fetchall()

    def url(start, selected=state):
        return path + '?' + urlencode(dict(q=q, scope=scope, state=selected, offset=start))

    return dict(items=rows, labels=LABELS, state=state, q=q, scope=scope, path=path, total=total,
                tabs=[(v,counts.get(k,0),url(0,k),k==state) for k,v in
                      {'pending':'待办','':'全部',**states}.items()],
                previous=url(max(0,offset-size)) if offset else None,
                more=url(offset+size) if offset+size<total else None,
                details=role != 'staff', access_role=role, page=offset//size+1)


def install(app):
    from site_app import campus_audit, campus_users, news_delivery_admin
    news_delivery_admin.install(app)
    campus_users.install(app)
    campus_audit.install(app)

    @app.get('/api/v1/trial-staff-access')
    def trial_staff_access(request: Request, role: str):
        if role not in (REVIEW, PUBLISH, 'staff', campus_users.MANAGER):
            raise ApiError(404, 'not_found', NOT_FOUND)
        with _db(request) as conn:
            actor = _actor(conn, request, role)
            return {'handle': actor['handle']}

    @app.get('/problems/{uid}/correction')
    def correction_form(request: Request, uid: str, version: int):
        with _db(request) as conn:
            actor = _actor(conn, request)
            edition = _require_edition(conn, uid)
            if edition['version'] != version:
                _conflict()
        if request.query_params.get('kind') == 'evidence':
            return _html(request, 'campus_progress_form.html',
                         {'uid': uid, 'edition': edition, 'csrf': actor['csrf'], 'intent': _new_intent()})
        return _html(request, 'trial_correction_form.html',
                     {'uid': uid, 'edition': edition, 'csrf': actor['csrf'], 'intent': _new_intent()})

    @app.post('/problems/{uid}/correction')
    async def correction_submit(request: Request, uid: str):
        form = await _form(request)
        case_id = await run_in_threadpool(_submit_member, request, uid, form)
        return RedirectResponse(_receipt_url(case_id), status_code=303)

    @app.get('/account/problem-corrections')
    def correction_receipts(request: Request):
        with _db(request) as conn:
            actor = _actor(conn, request)
            context = _listing(conn, request, actor)
        return _html(request, 'trial_correction_receipts.html', context)

    @app.get('/account/problem-corrections/{case_id}')
    def correction_receipt(request: Request, case_id: str):
        with _db(request) as conn:
            actor = _actor(conn, request)
            item = _case(conn, case_id, actor['forum_user_id'])
            edition = current(conn, item['uid'])
        return _html(request, 'trial_correction_receipts.html', {'item': item, 'edition': edition, 'labels': LABELS})

    @app.get('/staff/problem-corrections')
    def correction_queue(request: Request):
        with _db(request) as conn:
            actor = _actor(conn, request)
            context = _listing(conn, request, actor, staff=True)
        return _html(request, 'trial_correction_queue.html', context)

    @app.get('/staff/problem-corrections/{case_id}')
    def correction_detail(request: Request, case_id: str):
        with _db(request) as conn:
            actor = _actor(conn, request)
            roles = roles_of(actor)
            item = _case(conn, case_id)
            review = REVIEW in roles
            publish = not item['snapshot'] and PUBLISH in roles and item['state'] in ('awaiting_release', 'fixed')
            if not (review or publish):
                raise ApiError(404, 'not_found', NOT_FOUND)
            if item['snapshot']:
                if not review:
                    raise ApiError(404, 'not_found', NOT_FOUND)
                edition = current(conn, item['uid'])
                original = (request.app.state.expert_index.get(item['uid'])
                            if item['snapshot'] == getattr(request.app.state, 'expert_snapshot', None) else None)
                history = conn.execute("""SELECT action,actor,reason,created_at FROM reading_correction_events
                    WHERE case_id=? ORDER BY id""", (case_id,)).fetchall()
                return _html(request, 'trial_correction_detail.html', {
                    'item':item, 'edition':edition, 'original':original, 'history':history,
                    'review':True, 'publish':False, 'labels':LABELS, 'csrf':actor['csrf'], 'intent':_new_intent()})
            edition = _require_edition(conn, item['uid'])
            original = conn.execute('SELECT title,markdown FROM trial_editions WHERE uid=? AND version=?',
                                    (item['uid'], item['seen_version'])).fetchone()
            from site_app.research_metadata_l188 import readable_title
            sources = [dict(row, title=readable_title(row['title'])) for row in conn.execute(
                'SELECT title,locator,href FROM sources WHERE problem_uid=? ORDER BY id', (item['uid'],))]
            proposal = conn.execute('SELECT * FROM trial_editions WHERE uid=? AND version=?',
                                    (item['uid'], item['proposal_version'])).fetchone()
            history = conn.execute('''SELECT action,actor,reason,created_at FROM trial_correction_events
                WHERE case_id=? ORDER BY id''', (case_id,)).fetchall() if review else []
        proposal_diff = None
        if proposal:
            differences = []
            if proposal['title'] != edition['title']:
                differences.extend(difflib.unified_diff([edition['title']], [proposal['title']],
                                                        fromfile='当前标题', tofile='修订标题', lineterm=''))
            differences.extend(difflib.unified_diff(
                edition['markdown'].splitlines(), proposal['markdown'].splitlines(),
                fromfile=f"当前第 {edition['version']} 版 Markdown",
                tofile=f"修订第 {proposal['version']} 版 Markdown", lineterm=''))
            proposal_diff = '\n'.join(differences) or '当前版与修订版没有可见的逐行文字差异。'
        return _html(request, 'trial_correction_detail.html',
                     {'item': item, 'edition': edition, 'original': original, 'sources': sources, 'proposal': proposal,
                      'proposal_diff': proposal_diff, 'history': history, 'review': review, 'publish': publish,
                      'labels': LABELS, 'csrf': actor['csrf'], 'intent': _new_intent()})

    @app.post('/staff/problem-corrections/{case_id}')
    async def correction_action(request: Request, case_id: str):
        await run_in_threadpool(_check_can_submit_action, request)
        form = await _form(request, max_bytes=384 * 1024)
        await run_in_threadpool(_submit_action, request, case_id, form)
        return RedirectResponse(f'/staff/problem-corrections/{quote(case_id, safe="")}', status_code=303)

    @app.get('/staff/workbench')
    def workbench(request: Request):
        with _db(request) as conn:
            _actor(conn, request, 'staff')
            from site_app.campus_library import station
            overview = station(conn, getattr(request.app.state, 'campus_library', None))
            today = traffic_report(conn)['rows'][0]
        return _html(request, 'trial_workbench.html', {'today': today, 'overview': overview})

    @app.get('/staff/traffic')
    def traffic(request: Request, days: int = 7, offset: int = 0):
        with _db(request) as conn:
            _actor(conn, request, 'staff')
            if days not in (7, 30) or not 0 <= offset <= 36500 or offset % days:
                raise ApiError(422, 'invalid_field', '请选择有效的日期范围。')
            data = traffic_report(conn, days, offset)
            if not data['rows']:
                raise ApiError(404, 'not_found', NOT_FOUND)
            today = traffic_report(conn)['rows'][0] if offset else data['rows'][0]
        return _html(request, 'trial_traffic.html', {'stats': data, 'today': today})

    @app.get('/staff/contact/{contact_id}/trial-transfer')
    def transfer_page(request: Request, contact_id: str):
        with _db(request) as conn:
            actor = _actor(conn, request, 'staff')
            _transfer_source(conn, contact_id)
            item = conn.execute("SELECT id,uid,state FROM trial_corrections WHERE contact_id=? AND state<>'withdrawn'",
                                (contact_id,)).fetchone()
            choices = conn.execute('''SELECT r.uid,r.version,e.title
                FROM trial_releases r JOIN trial_editions e USING(uid,version) ORDER BY r.uid''').fetchall()
        return _html(request, 'trial_transfer.html', {'contact_id': contact_id, 'item': item, 'choices': choices,
                     'csrf': actor['csrf'], 'intent': _new_intent(), 'labels': LABELS})

    @app.post('/staff/contact/{contact_id}/trial-transfer')
    async def transfer_submit(request: Request, contact_id: str):
        form = await _form(request)
        await run_in_threadpool(_transfer_case, request, contact_id, form)
        return RedirectResponse(f'/staff/contact/{quote(contact_id, safe="")}/trial-transfer', status_code=303)


def _transfer_source(conn, contact_id):
    row = conn.execute("SELECT user_id FROM contact_cases WHERE id=? AND category='content'", (contact_id,)).fetchone()
    if not row:
        raise ApiError(404, 'not_found', NOT_FOUND)
    return row


def _transfer_case(request, contact_id, form):
    with _db(request) as conn:
        conn.execute('BEGIN IMMEDIATE')
        actor = _actor(conn, request, 'staff')
        _check_staff_csrf(actor, form)
        actor_id = actor['forum_user_id']
        contact = _transfer_source(conn, contact_id)
        intent, payload, replay = _intent(conn, actor_id, form, contact_id)
        if replay:
            return
        if conn.execute('SELECT 1 FROM trial_corrections WHERE contact_id=?', (contact_id,)).fetchone():
            raise ApiError(409, 'already_transferred', '这条反馈已经交给题卡审校。')
        uid, separator, version = form.get('target', '').rpartition(':')
        if not separator:
            raise ApiError(422, 'invalid_field', '请选择题目及版本。')
        edition = _require_edition(conn, uid)
        if edition['version'] != _number(version):
            _conflict()
        case_id = _new_case(conn, contact['user_id'], edition, _text(form, 'location', 250),
                            _text(form, 'body', 4000), _text(form, 'source', 1000, required=False),
                            actor_id, contact_id)
        _remember(conn, actor_id, intent, payload, case_id)
