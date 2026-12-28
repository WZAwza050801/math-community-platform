"""本人题目收藏与研究笔记；路由之外的持久领域层。"""
from __future__ import annotations

import secrets
import sqlite3

from site_app.errors import ApiError

MAX_NOTE_CHARS = 20_000


class RevisionConflict(Exception):
    """保留当前所有者的较新记录与本次未提交草稿。"""

    def __init__(self, note: dict, draft: dict):
        super().__init__('revision conflict')
        self.note = note
        self.draft = draft


def _now() -> str:
    from site_app.writes import _now as now
    return now()


def _actor(conn: sqlite3.Connection, owner: str):
    row = conn.execute(
        'SELECT closed,email_verified FROM users WHERE forum_user_id=?', (owner,),
    ).fetchone()
    if row is None or row['closed'] or not row['email_verified']:
        raise ApiError(403, 'forbidden', '当前账号不能使用个人题目工作区。')


def _source(conn: sqlite3.Connection, uid: str) -> dict | None:
    """与公开阅读一致：安装内测版后，没有有效发布指针即不可用。"""
    if conn.execute('SELECT 1 FROM problems WHERE problem_uid=?', (uid,)).fetchone() is None:
        return None
    from site_app.trial_editions import current, installed
    if not installed(conn):
        return {'available': True, 'version': 1}
    edition = current(conn, uid)
    return {'available': edition is not None, 'version': edition['version'] if edition else None}


def _required_source(conn: sqlite3.Connection, uid: str) -> dict:
    source = _source(conn, uid)
    if source is None or not source['available']:
        raise ApiError(404, 'not_found', '题目不存在或当前不可读。')
    return source


def _body(body: str) -> str:
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_NOTE_CHARS:
        raise ApiError(422, 'invalid_field', '笔记须为 1–20000 个字符。', {'body': '请输入有效笔记正文。'})
    return body


def save_favorite(conn: sqlite3.Connection, owner: str, uid: str) -> dict:
    _actor(conn, owner)
    _required_source(conn, uid)
    conn.execute(
        'INSERT OR IGNORE INTO problem_favorites(user_id,problem_uid,created_at) VALUES(?,?,?)',
        (owner, uid, _now()),
    )
    return {'saved': True, 'problemUid': uid}


def remove_favorite(conn: sqlite3.Connection, owner: str, uid: str) -> dict:
    _actor(conn, owner)
    removed = conn.execute(
        'DELETE FROM problem_favorites WHERE user_id=? AND problem_uid=?', (owner, uid),
    ).rowcount
    return {'saved': False, 'removed': bool(removed), 'problemUid': uid}


def _favorite_rows(conn: sqlite3.Connection, owner: str):
    return conn.execute(
        'SELECT problem_uid,created_at FROM problem_favorites WHERE user_id=? ORDER BY problem_uid',
        (owner,),
    ).fetchall()


def list_favorites(conn: sqlite3.Connection, owner: str) -> list[dict]:
    _actor(conn, owner)
    return [
        {'problemUid': row['problem_uid'], 'createdAt': row['created_at']}
        for row in _favorite_rows(conn, owner)
        if (_source(conn, row['problem_uid']) or {}).get('available')
    ]


def _note_row(conn: sqlite3.Connection, owner: str, note_id: str):
    row = conn.execute(
        'SELECT * FROM problem_notes WHERE user_id=? AND id=?', (owner, note_id),
    ).fetchone()
    if row is None:
        raise ApiError(404, 'not_found', '笔记不存在。')
    return row


def _note_view(conn: sqlite3.Connection, row) -> dict:
    source = _source(conn, row['problem_uid'])
    available = bool(source and source['available'])
    return {
        'noteId': row['id'],
        'problemUid': row['problem_uid'],
        'sourceVersion': row['source_version'],
        'body': row['body'],
        'revision': row['revision'],
        'updatedAt': row['updated_at'],
        'sourceAvailable': available,
        'sourceChanged': available and source['version'] != row['source_version'],
    }


def create_note(conn: sqlite3.Connection, owner: str, uid: str, body: str) -> dict:
    _actor(conn, owner)
    source = _required_source(conn, uid)
    body = _body(body)
    note_id = 'note-' + secrets.token_urlsafe(12)
    conn.execute('''
        INSERT INTO problem_notes(id,user_id,problem_uid,source_version,body,revision,updated_at)
        VALUES(?,?,?,?,?,1,?)
    ''', (note_id, owner, uid, source['version'], body, _now()))
    return _note_view(conn, _note_row(conn, owner, note_id))


def get_note(conn: sqlite3.Connection, owner: str, note_id: str) -> dict:
    _actor(conn, owner)
    return _note_view(conn, _note_row(conn, owner, note_id))


def list_notes(conn: sqlite3.Connection, owner: str) -> list[dict]:
    _actor(conn, owner)
    rows = conn.execute(
        'SELECT * FROM problem_notes WHERE user_id=? ORDER BY updated_at DESC,id', (owner,),
    ).fetchall()
    return [_note_view(conn, row) for row in rows]


def update_note(conn: sqlite3.Connection, owner: str, note_id: str,
                expected_revision: int, body: str) -> dict:
    _actor(conn, owner)
    body = _body(body)
    row = _note_row(conn, owner, note_id)
    if row['revision'] != expected_revision:
        raise RevisionConflict(
            _note_view(conn, row), {'body': body, 'baseRevision': expected_revision},
        )
    changed = conn.execute('''
        UPDATE problem_notes SET body=?,revision=revision+1,updated_at=?
        WHERE user_id=? AND id=? AND revision=?
    ''', (body, _now(), owner, note_id, expected_revision)).rowcount
    if changed != 1:
        current = _note_row(conn, owner, note_id)
        raise RevisionConflict(
            _note_view(conn, current), {'body': body, 'baseRevision': expected_revision},
        )
    return _note_view(conn, _note_row(conn, owner, note_id))


def rebase_note(conn: sqlite3.Connection, owner: str, note_id: str,
                expected_revision: int) -> dict:
    _actor(conn, owner)
    row = _note_row(conn, owner, note_id)
    source = _required_source(conn, row['problem_uid'])
    if row['revision'] != expected_revision:
        raise RevisionConflict(_note_view(conn, row), {
            'body': row['body'], 'baseRevision': expected_revision,
            'requestedSourceVersion': source['version'],
        })
    changed = conn.execute('''
        UPDATE problem_notes SET source_version=?,revision=revision+1,updated_at=?
        WHERE user_id=? AND id=? AND revision=?
    ''', (source['version'], _now(), owner, note_id, expected_revision)).rowcount
    if changed != 1:
        current = _note_row(conn, owner, note_id)
        raise RevisionConflict(_note_view(conn, current), {
            'body': row['body'], 'baseRevision': expected_revision,
            'requestedSourceVersion': source['version'],
        })
    return _note_view(conn, _note_row(conn, owner, note_id))


def delete_note(conn: sqlite3.Connection, owner: str, note_id: str) -> dict:
    _actor(conn, owner)
    removed = conn.execute(
        'DELETE FROM problem_notes WHERE user_id=? AND id=?', (owner, note_id),
    ).rowcount
    return {'deleted': bool(removed)}


def export_workspace(conn: sqlite3.Connection, owner: str) -> dict[str, list[dict]]:
    """由账号导出在已验证身份和既有事务中调用；不重复检查登录态。"""
    favorites = []
    for row in _favorite_rows(conn, owner):
        if (_source(conn, row['problem_uid']) or {}).get('available'):
            favorites.append({'problem_uid': row['problem_uid'], 'created_at': row['created_at']})
    notes = []
    rows = conn.execute(
        'SELECT * FROM problem_notes WHERE user_id=? ORDER BY id', (owner,),
    ).fetchall()
    for row in rows:
        view = _note_view(conn, row)
        notes.append({
            'id': row['id'], 'problem_uid': row['problem_uid'],
            'source_version': row['source_version'], 'body': row['body'],
            'revision': row['revision'], 'updated_at': row['updated_at'],
            'source_available': view['sourceAvailable'], 'source_changed': view['sourceChanged'],
        })
    return {'problem_favorites': favorites, 'problem_notes': notes}
