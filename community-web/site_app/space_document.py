"""Central ordering for CodeMirror operations, distinct from private and published notes."""
import json
import re
from time import monotonic

from site_app.campus_notes import preview
from site_app.errors import ApiError
from site_app.space_workroom import people
from site_app.writes import _now, _require_posting_allowed

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_documents (
    room TEXT PRIMARY KEY REFERENCES research_rooms(id) ON DELETE CASCADE,
    body TEXT NOT NULL, version INTEGER NOT NULL, base INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS room_doc_updates (
    room TEXT NOT NULL REFERENCES room_documents(room) ON DELETE CASCADE,
    version INTEGER NOT NULL, client TEXT NOT NULL, changes TEXT NOT NULL,
    PRIMARY KEY(room,version)
);
"""


def invalid():
    raise ApiError(422, 'invalid_edit', '编辑操作无效，或文档超过 16000 字。请保留本地副本。')


def apply_change(body, parts):
    """CodeMirror counts UTF-16 code units. Reject split surrogate pairs and partial edits."""
    if not isinstance(parts, list) or len(parts) > 32001:
        invalid()
    raw = body.encode('utf-16-le')
    pos = 0
    chunks = []
    try:
        for part in parts:
            replace = isinstance(part, list)
            if replace and not part:
                invalid()
            n = part[0] if replace else part
            if type(n) is not int or n < 0 or pos + 2*n > len(raw):
                invalid()
            chunk = raw[pos:pos+2*n].decode('utf-16-le')
            pos += 2*n
            if replace:
                if any(not isinstance(s, str) or '\r' in s or '\n' in s or '\x00' in s for s in part[1:]):
                    invalid()
                chunk = '\n'.join(part[1:])
                chunk.encode('utf-16-le')
            chunks.append(chunk)
    except UnicodeError:
        invalid()
    value = ''.join(chunks)
    if pos != len(raw) or len(value) > 16000:
        invalid()
    return value


def state(conn, room):
    row = conn.execute('SELECT * FROM room_documents WHERE room=?', (room['id'],)).fetchone()
    return dict(row) if row else dict(room=room['id'], version=0, base=room['revision'], body=room['note'])


def summary(room, doc):
    return dict(version=doc['version'], base=doc['base'], revision=room['revision'],
                matches=doc['body'].strip() == room['note'],
                published=room['note'] if room['revision'] != doc['base'] else None)


def reader(conn, request, room, actor, known=''):
    doc = state(conn, room)
    stamp = f"{doc['version']}-{doc['base']}-{room['revision']}"
    now = monotonic()
    cursors = request.app.state.room_cursors
    editors = []
    for handle, row in people(conn, room['id'], actor).items():
        point = cursors.get((room['id'], row['actor']))
        if point and now - point[2] <= 7:
            editors.append(dict(handle=handle, name=row['nickname']))
    if stamp == known:
        return dict(stamp=stamp, editors=editors)
    return dict(stamp=stamp, editors=editors, version=doc['version'], revision=room['revision'],
                conflict=doc['base'] != room['revision'], matches=doc['body'].strip() == room['note'],
                html=preview(doc['body']) if doc['body'].strip() else '', length=len(doc['body']))


def publish(conn, request, user, room, doc, data):
    from site_app.campus_spaces import update

    _require_posting_allowed(conn, user)
    if (data.get('version') != doc['version'] or data.get('revision') != room['revision']
            or (room['revision'] != doc['base'] and data.get('merged') is not True)):
        raise ApiError(409, 'changed', '笔记或文档已有更新，请对照后再发布。')
    if doc['body'].strip() == room['note']:
        raise ApiError(409, 'unchanged', '当前内容已发布。')
    update(conn, request, user, room['id'], dict(action='note', body=doc['body'], revision=room['revision']))
    conn.execute('UPDATE room_documents SET base=? WHERE room=?',
                 (room['revision']+1, room['id']))
    return dict(revision=room['revision']+1)


def sync(conn, request, user, room, data):
    doc = state(conn, room)
    if data.get('action') == 'publish':
        return publish(conn, request, user, room, doc, data)
    rid = room['id']
    version, edits, client = data.get('version'), data.get('changes'), data.get('client')
    if (type(version) is not int or not 0 <= version <= doc['version']
            or not isinstance(edits, list) or len(edits) > 64
            or not isinstance(client, str) or not re.fullmatch('[0-9a-f]{32}', client)):
        invalid()
    if (not doc['version'] and data.get('base') != doc['base']) or version < doc['version']-2000:
        raise ApiError(409, 'outdated', '原稿或同步窗口已变化，请下载本地副本，再重新打开文档合并。')

    # Stale writers first receive intervening operations. CodeMirror maps their unconfirmed
    # local changes over these before retrying, including a lost acknowledgement.
    if edits and version == doc['version']:
        _require_posting_allowed(conn, user)
        if not version:
            conn.execute('INSERT INTO room_documents VALUES(?,?,0,?)', (rid, doc['body'], doc['base']))
        for edit in edits:
            doc['body'] = apply_change(doc['body'], edit)
            doc['version'] += 1
            conn.execute('INSERT INTO room_doc_updates VALUES(?,?,?,?)',
                         (rid, doc['version'], user['handle']+':'+client, json.dumps(edit, separators=(',', ':'))))
        conn.execute('UPDATE room_documents SET version=?,body=? WHERE room=?', (doc['version'], doc['body'], rid))
        conn.execute('DELETE FROM room_doc_updates WHERE room=? AND version<=?', (rid, doc['version']-2000))
        conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (_now(), rid))

    updates = [dict(clientID=r['client'], changes=json.loads(r['changes'])) for r in conn.execute(
        'SELECT * FROM room_doc_updates WHERE room=? AND version>? ORDER BY version LIMIT 128', (rid, version))]
    cursors = request.app.state.room_cursors
    now = monotonic()
    for key, (_, _, stamp) in list(cursors.items()):
        if now-stamp > 7:
            cursors.pop(key, None)
    actor = user['forum_user_id']
    cursor = data.get('cursor')
    if (type(cursor) is int and 0 <= cursor <= 32000 and version+len(edits) == doc['version']
            and (not updates or updates[0]['clientID'] == user['handle']+':'+client)):
        cursors[rid, actor] = (doc['version'], cursor, now)
    peers = []
    for handle, row in people(conn, rid, actor).items():
        point = cursors.get((rid, row['actor']))
        if row['actor'] != actor and point:
            peers.append(dict(handle=handle, version=point[0], cursor=point[1]))
    return dict(**summary(room, doc), updates=updates, peers=peers)
