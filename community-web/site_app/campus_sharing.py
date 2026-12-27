"""Campus-only sharing. Links never carry read authority or grant membership."""
from datetime import UTC, datetime
import re
from secrets import token_hex
from time import time

from fastapi import Request
from fastapi.responses import RedirectResponse

from site_app.campus_friends import contact, directory, friends, notify, relation
from site_app.campus_inbox import local_time
from site_app.campus_spaces import ROOT, member, render, room_for
from site_app.errors import ApiError
from site_app.messages import _blocked, send_message, start_conversation
from site_app.read_api import _public_topic
from site_app.trial_editions import current
from site_app.writes import (_body, _check_staff_csrf, _db, _now, _private_error,
                             _require_posting_allowed, _run)

SHARE = '/account/share/'
JOIN = '/account/join/'
LABELS = {'problem': '数学题目', 'paper': '论文', 'discussion': '讨论', 'room': '研究空间', 'board': '数学白板'}
SCHEMA = """
CREATE TABLE IF NOT EXISTS space_share_invites (
    room TEXT PRIMARY KEY REFERENCES research_rooms(id) ON DELETE CASCADE,
    code TEXT NOT NULL UNIQUE, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS space_join_requests (
    code TEXT NOT NULL REFERENCES space_share_invites(code) ON DELETE CASCADE,
    actor TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
    friendship INTEGER NOT NULL REFERENCES campus_friends(id) ON DELETE CASCADE,
    PRIMARY KEY(code,actor)
);
CREATE INDEX IF NOT EXISTS join_requests_friend ON space_join_requests(friendship);
CREATE TRIGGER IF NOT EXISTS clear_request_on_invitation AFTER INSERT ON research_people BEGIN
    DELETE FROM space_join_requests WHERE actor=NEW.actor
        AND code=(SELECT code FROM space_share_invites WHERE room=NEW.room);
END;
"""


def unavailable():
    raise ApiError(404, 'not_found', '内容或邀请已失效，或你暂时没有查看权限。')


def forbidden():
    raise ApiError(403, 'forbidden', '请确认好友关系、空间成员身份和操作权限。')


def changed():
    raise ApiError(409, 'changed', '邀请或申请状态已变化，请刷新后再试。')


def excerpt(markdown):
    # Keep complete paragraphs so a length cutoff cannot bisect a formula.
    body = re.sub(r'<!--.*?-->', '', markdown, flags=re.S).strip()
    body = re.sub(r'^#{1,6}\s+[^\n]+\n+', '', body)
    parts = []
    for part in re.split(r'\n\s*\n', body):
        if part.startswith(('#', '```', '![', '|')) or len('\n'.join(parts)) + len(part) > 550:
            break
        parts.append(part.strip())
        if len('\n'.join(parts)) >= 200:
            break
    return '\n\n'.join(parts)


def source(conn, request, user, kind, ref):
    actor = user['forum_user_id']
    if kind not in LABELS or not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', ref):
        unavailable()
    archive = getattr(request.app.state, 'trial_research_archive', None)
    item = dict(kind=kind, ref=ref, label=LABELS[kind], private=kind in ('room', 'board'))
    if kind == 'problem':
        edition = current(conn, ref)
        if not edition:
            unavailable()
        item.update(path='/problems/'+ref, title=edition['title'], edition=edition,
                    summary=excerpt(edition['markdown']))
        if archive:
            item['paper'] = next((p for p in archive.papers(request)
                                  if any(q['uid'] == ref for q in p['items'])), None)
    elif kind == 'paper':
        if not archive:
            unavailable()
        paper = archive.paper(request, ref)
        item.update(path='/papers/'+paper['ref'], title=paper['title'])
    elif kind == 'discussion':
        if not re.fullmatch(r'[1-9][0-9]{0,17}', ref):
            unavailable()
        topic = _public_topic(conn, int(ref))
        if not topic or _blocked(conn, actor, topic['author_id']):
            unavailable()
        item.update(path='/discussions/'+ref, title=topic['title'])
    else:
        room = room_for(conn, actor, ref)
        path = ROOT+'/'+ref
        item.update(path=path+('/board' if kind == 'board' else ''), title=room['title'],
                    owner=room['owner'] == actor)
    return item


def destinations(conn, actor, item):
    rooms = conn.execute("""SELECT r.id,r.title,r.uid FROM research_rooms r JOIN research_people p
                            ON p.room=r.id WHERE p.actor=? AND p.joined=1 ORDER BY r.updated DESC""", (actor,))
    contacts = [row for row in directory(conn, actor) if row['accepted']]
    if item['private']:
        members = {r[0] for r in conn.execute("""SELECT u.handle FROM research_people p JOIN users u
                   ON u.forum_user_id=p.actor WHERE room=? AND joined=1""", (item['ref'],))}
        contacts = [row for row in contacts if row['handle'] in members]
    return dict(contacts=contacts, spaces=[r for r in rooms if current(conn, r['uid'])])


def forward(conn, user, item, data):
    actor = user['forum_user_id']
    note = str(data.get('note', '')).strip()
    if len(note) > 500:
        raise ApiError(422, 'invalid_field', '附言最多 500 字。')
    # Never copy a private title, roster, note or board into a different audience.
    caption = '仅原空间成员可打开' if item['private'] else ' '.join(item['title'].split())[:320]
    body = f"分享了{item['label']}\n{item['path']}\n{caption}" + ('\n'+note if note else '')
    if data['action'] == 'friend':
        handle = str(data.get('handle', '')).strip().lower()
        peer = contact(conn, actor, handle)
        if not friends(conn, actor, peer):
            forbidden()
        if item['private'] and not conn.execute(
                'SELECT 1 FROM research_people WHERE room=? AND actor=? AND joined=1',
                (item['ref'], peer)).fetchone():
            forbidden()
        thread = start_conversation(conn, user, handle)
        send_message(conn, user, thread, body)
        return '/account/messages/'+thread+'#chat'
    rid = str(data.get('dest', ''))
    room_for(conn, actor, rid)
    paper = item['ref'] if item['kind'] == 'paper' else ''
    now = _now()
    entry = conn.execute('INSERT INTO research_entries(room,author,kind,body,paper,created) VALUES(?,?,?,?,?,?)',
                         (rid, actor, 'paper' if paper else 'discuss', body, paper, now)).lastrowid
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (now, rid))
    return ROOT+'/'+rid+'#entry-'+str(entry)


def invitation_panel(conn, rid, origin):
    row = conn.execute('SELECT * FROM space_share_invites WHERE room=? AND expires>?', (rid, time())).fetchone()
    if not row:
        return {}
    pending = conn.execute("""SELECT u.handle,u.nickname FROM space_join_requests j JOIN users u
                           ON u.forum_user_id=j.actor WHERE code=? ORDER BY u.handle""", (row['code'],)).fetchall()
    return dict(code=row['code'], invite=origin+JOIN+row['code'], pending=pending,
                expiry=local_time(datetime.fromtimestamp(row['expires'], UTC).isoformat()))


def manage(conn, user, item, data):
    if not item.get('owner'):
        forbidden()
    rid, actor, action = item['ref'], user['forum_user_id'], data.get('action')
    if action in ('issue', 'revoke') and 'previous' in data:
        # Do not discard applications that arrived after the owner reviewed the list.
        panel = invitation_panel(conn, rid, '')
        handles = ','.join(p['handle'] for p in panel.get('pending', ()))
        if data['previous'] != panel.get('code', '') or data.get('reviewed', '') != handles:
            changed()
    if action == 'issue':
        conn.execute('DELETE FROM space_share_invites WHERE room=?', (rid,))
        conn.execute('INSERT INTO space_share_invites VALUES(?,?,?)', (rid, token_hex(16), int(time())+86400))
    else:
        code = str(data.get('code', ''))
        active = conn.execute('SELECT 1 FROM space_share_invites WHERE room=? AND code=? AND expires>?',
                              (rid, code, time())).fetchone()
        if not active:
            changed()
        if action == 'revoke':
            conn.execute('DELETE FROM space_share_invites WHERE room=?', (rid,))
        elif action in ('approve', 'reject'):
            peer = contact(conn, actor, data.get('handle', ''))
            if not friends(conn, actor, peer) or not conn.execute(
                    'DELETE FROM space_join_requests WHERE code=? AND actor=?', (code, peer)).rowcount:
                changed()
            if action == 'approve':
                if not conn.execute('INSERT OR IGNORE INTO research_people VALUES(?,?,1)', (rid, peer)).rowcount:
                    changed()
                notify(conn, peer, 'joined:'+rid, '你的研究空间加入申请已通过。')
            else:
                notify(conn, peer, 'joined', '你的研究空间加入申请未通过。')
        else:
            forbidden()
    return SHARE+item['kind']+'/'+rid+'#invite'


def scan(conn, user, code):
    row = conn.execute("""SELECT r.id,r.title,r.uid,r.owner,u.handle,i.expires FROM space_share_invites i
                           JOIN research_rooms r ON r.id=i.room JOIN users u ON u.forum_user_id=r.owner
                           WHERE i.code=? AND i.expires>? AND u.closed=0""", (code, time())).fetchone()
    actor = user['forum_user_id']
    if not row or _blocked(conn, actor, row['owner']) or not current(conn, row['uid']):
        unavailable()
    edge = relation(conn, actor, row['owner'])
    status = conn.execute('SELECT joined FROM research_people WHERE room=? AND actor=?',
                          (row['id'], actor)).fetchone()
    pending = conn.execute('SELECT 1 FROM space_join_requests WHERE code=? AND actor=?',
                           (code, actor)).fetchone()
    return dict(group=row, friendship=edge['id'] if edge and edge['accepted'] else None,
                status=status, pending=pending, csrf=user['csrf'],
                expiry=local_time(datetime.fromtimestamp(row['expires'], UTC).isoformat()))


def apply(conn, user, code, data):
    view = scan(conn, user, code)
    if not view['friendship'] or data.get('action') != 'apply':
        forbidden()
    if view['pending'] or view['status']:
        changed()
    conn.execute('INSERT INTO space_join_requests VALUES(?,?,?)', (code, user['forum_user_id'], view['friendship']))
    group = view['group']
    notify(conn, group['owner'], 'spacejoin:'+group['id'], '好友申请加入你的研究空间，请审核。')
    return JOIN+code


def install(app):
    @app.get(SHARE+'{kind}/{ref}')
    def sharing(request: Request, kind: str, ref: str):
        origin = request.app.state.settings.public_origin
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            item = source(conn, request, user, kind, ref)
            context = destinations(conn, user['forum_user_id'], item)
            context.update(item=item, csrf=user['csrf'], link=origin+item['path'])
            if item['private']:
                context.update(room=dict(id=ref), url=ROOT+'/'+ref)
            if item.get('owner'):
                context.update(invitation_panel(conn, ref, origin))
        return render(request, context, template='campus_share.html')

    @app.get(JOIN+'{code}')
    def invitation(request: Request, code: str):
        with _db(request) as conn:
            conn.execute('BEGIN')
            user = member(conn, request)
            try:
                context = scan(conn, user, code)
            except ApiError as exc:
                if exc.status != 404:
                    raise
                return render(request, {}, 404, template='campus_join.html')
        return render(request, context, template='campus_join.html')

    @app.post(SHARE+'{kind}/{ref}')
    @app.post(JOIN+'{code}')
    async def submit(request: Request):
        data = await _body(request)
        params = request.path_params
        try:
            with _db(request) as conn:
                def work():
                    user = member(conn, request)
                    _check_staff_csrf(user, data)
                    if data.get('action') not in ('revoke', 'reject'):
                        _require_posting_allowed(conn, user)
                    if 'code' in params:
                        return apply(conn, user, params['code'], data)
                    item = source(conn, request, user, params['kind'], params['ref'])
                    if data.get('action') in ('friend', 'space'):
                        return forward(conn, user, item, data)
                    return manage(conn, user, item, data)
                path = _run(conn, work)
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(path, status_code=303, headers={'Cache-Control': 'private, no-store'})
