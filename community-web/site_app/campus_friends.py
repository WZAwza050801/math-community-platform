"""Bilateral friendships. Follows remain independent and private labels are per owner."""
from secrets import token_hex
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from site_app.campus_inbox import local_time
from site_app.errors import ApiError
from site_app.writes import (_body, _check_staff_csrf, _db, _html, _notify, _now, _private_error,
                             _require_user, _require_verified, _run, _user_by_handle)

ROOT = '/account/friends'
REQUESTS = ROOT + '/requests'
PAGE_SIZE = 20
SCHEMA = """
CREATE TABLE IF NOT EXISTS campus_friends (
    id INTEGER PRIMARY KEY,
    sender TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
    recipient TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
    accepted INTEGER NOT NULL DEFAULT 0 CHECK(accepted IN (0,1)),
    sent_at TEXT NOT NULL, CHECK(sender<>recipient)
);
CREATE UNIQUE INDEX IF NOT EXISTS friend_pair
ON campus_friends(min(sender,recipient),max(sender,recipient));
CREATE INDEX IF NOT EXISTS friend_sent ON campus_friends(sender);
CREATE INDEX IF NOT EXISTS friend_received ON campus_friends(recipient);
CREATE TABLE IF NOT EXISTS campus_friend_labels (
    relation INTEGER NOT NULL REFERENCES campus_friends(id) ON DELETE CASCADE,
    owner TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
    alias TEXT NOT NULL, circle TEXT NOT NULL, PRIMARY KEY(relation,owner)
);
CREATE TRIGGER IF NOT EXISTS friend_block AFTER INSERT ON blocks BEGIN
    DELETE FROM campus_friends WHERE (sender=NEW.blocker_id AND recipient=NEW.blocked_id)
       OR (sender=NEW.blocked_id AND recipient=NEW.blocker_id);
END;
CREATE TRIGGER IF NOT EXISTS friend_close AFTER UPDATE OF closed ON users WHEN NEW.closed=1 BEGIN
    DELETE FROM campus_friends WHERE sender=NEW.forum_user_id OR recipient=NEW.forum_user_id;
END;
"""


def relation(conn, actor, peer):
    return conn.execute('''SELECT * FROM campus_friends
        WHERE min(sender,recipient)=? AND max(sender,recipient)=?''', sorted((actor, peer))).fetchone()


def friends(conn, actor, peer):
    row = relation(conn, actor, peer)
    return bool(row and row['accepted'])


def notify(conn, recipient, category, text):
    _notify(conn, recipient, text, None, None, kind='legacy', event_key=category + ':' + token_hex(12))


def contact(conn, actor, handle):
    from site_app.messages import _blocked
    user = _user_by_handle(conn, str(handle).strip().removeprefix('@').lower())
    peer = user['forum_user_id']
    if peer == actor:
        raise ApiError(422, 'invalid_field', '请选择其他用户。')
    if user['closed'] or not user['email_verified'] or _blocked(conn, actor, peer):
        raise ApiError(403, 'unavailable', '暂时无法与这位用户建立联系。')
    return peer


def change(conn, actor, form):
    peer = contact(conn, actor, form.get('handle', ''))
    row = relation(conn, actor, peer)
    action = form.get('action')
    if action == 'request' and not row:
        if conn.execute("SELECT count(*) FROM campus_friends WHERE sender=? AND accepted=0",
                        (actor,)).fetchone()[0] >= 30:
            raise ApiError(429, 'pending', '请先处理已发出的申请。')
        conn.execute('INSERT INTO campus_friends(sender,recipient,sent_at) VALUES(?,?,?)', (actor, peer, _now()))
        notify(conn, peer, 'friend:request', '你收到了一条好友申请。')
    elif row and not row['accepted'] and peer == row['sender'] and action == 'accept':
        conn.execute('UPDATE campus_friends SET accepted=1 WHERE id=?', (row['id'],))
        notify(conn, peer, 'friend', '你的好友申请已通过。')
    elif row and row['accepted'] and action == 'label':
        alias, circle = (str(form.get(k, '')).strip() for k in ('alias', 'circle'))
        if len(alias) > 40 or len(circle) > 24:
            raise ApiError(422, 'invalid_field', '备注最多 40 字，分组最多 24 字。')
        conn.execute('INSERT OR REPLACE INTO campus_friend_labels VALUES(?,?,?,?)',
                     (row['id'], actor, alias, circle))
    elif row and action == ('remove' if row['accepted'] else 'cancel' if actor == row['sender'] else 'decline'):
        conn.execute('DELETE FROM campus_friends WHERE id=?', (row['id'],))
    else:
        raise ApiError(409, 'changed', '好友关系已变化或申请已存在，请返回好友列表确认。')


def directory(conn, actor):
    return conn.execute("""SELECT u.nickname,u.handle,f.accepted,f.sender=? AS sent,f.sent_at,f.id,
                           coalesce(l.alias,'') AS alias,coalesce(l.circle,'') AS circle
                    FROM campus_friends f JOIN users u ON u.forum_user_id=CASE
                        WHEN f.sender=? THEN f.recipient ELSE f.sender END
                    LEFT JOIN campus_friend_labels l ON f.id=l.relation AND l.owner=?
                    WHERE (f.sender=? OR f.recipient=?) AND u.closed=0
                    ORDER BY circle,alias,u.nickname,u.handle""", (actor,) * 5).fetchall()


def _redirect(path):
    return RedirectResponse(path, status_code=303, headers={'Cache-Control': 'private, no-store'})


def _page(request, applying, handle, circle='', scope='received', page=1, error=None):
    with _db(request) as conn:
        user = _require_user(conn, request)
        rows = directory(conn, user['forum_user_id'])
    handle = handle.strip().removeprefix('@').lower()
    if scope not in {'received', 'sent'} or page < 1 or len(circle) > 24 or len(handle) > 33:
        raise ApiError(422, 'invalid_field', '请检查好友列表筛选条件。')

    # Profile and conversation links already use ?handle=... . Never send on GET.
    match = next((r for r in rows if r['handle'] == handle), None)
    if handle:
        if match and match['accepted']:
            if applying:
                return _redirect(ROOT + '?' + urlencode({'handle': handle}))
            circle = ''
        elif not applying:
            return _redirect(REQUESTS + '?' + urlencode({'handle': handle}))
        elif match:
            scope = 'sent' if match['sent'] else 'received'

    contacts = [r for r in rows if r['accepted']]
    pending = sorted((r for r in rows if not r['accepted']),
                     key=lambda r: (r['sent_at'], r['id']), reverse=True)
    received = [r for r in pending if not r['sent']]
    sent = [r for r in pending if r['sent']]
    active = received if scope == 'received' else sent
    if match:
        if match['accepted']:
            contacts.sort(key=lambda r: r['handle'] != handle)
        else:
            page = active.index(match) // PAGE_SIZE + 1
    pages = max(1, (len(active) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)
    shown = active[(page - 1) * PAGE_SIZE:page * PAGE_SIZE] if applying else received[:2]
    context = dict(
        csrf=user['csrf'], applying=applying, scope=scope, page=page, pages=pages,
        received=len(received), sent=len(sent), total=len(contacts),
        requests=[dict(r, when=local_time(r['sent_at'], True)) for r in shown],
        contacts=[r for r in contacts if not circle or r['circle'] == circle] if not applying else [],
        circles=sorted({r['circle'] for r in contacts if r['circle']}),
        circle=circle, handle=handle if not match else '', focus=handle if match else '',
        requestError=error.message if error else '',
    )
    response = _html(request, 'campus_friends.html', context, status=error.status if error else 200)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def install(app):
    @app.get(ROOT)
    @app.get(REQUESTS)
    def my_friends(request: Request, handle: str = '', circle: str = '', scope: str = 'received', page: int = 1):
        return _page(request, request.url.path == REQUESTS, handle, circle, scope, page)

    @app.post(ROOT)
    async def update_friends(request: Request):
        data = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_verified(user)
                _check_staff_csrf(user, data)
                _run(conn, lambda: change(conn, user['forum_user_id'], data))
        except ApiError as exc:
            if data.get('action') == 'request' and exc.code in {'not_found', 'invalid_field', 'unavailable', 'pending'}:
                return _page(request, True, str(data.get('handle', ''))[:33], error=exc)
            return _private_error(request, exc)
        action = data.get('action')
        if action in ('request', 'cancel'):
            return _redirect(REQUESTS + '?scope=sent')
        if action == 'decline':
            return _redirect(REQUESTS)
        if action in ('accept', 'label'):
            return _redirect(ROOT + '?' + urlencode({'handle': data['handle']}))
        return _redirect(ROOT)
