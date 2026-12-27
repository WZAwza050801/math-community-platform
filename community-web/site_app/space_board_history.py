"""Append-only snapshots of saved board operations. Live previews stay ephemeral."""
import json

from site_app.campus_inbox import local_time
from site_app.errors import ApiError
from site_app.space_board import latest
from site_app.writes import _now

SCHEMA = """
CREATE TABLE IF NOT EXISTS room_board_events (
  room TEXT NOT NULL REFERENCES research_rooms(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL, mark INTEGER NOT NULL REFERENCES room_marks(id) ON DELETE CASCADE,
  shape TEXT, created TEXT NOT NULL, PRIMARY KEY(room,seq)
);
CREATE INDEX IF NOT EXISTS board_mark_events ON room_board_events(room,mark,seq);
INSERT OR IGNORE INTO room_board_events SELECT room,seq,id,shape,'' FROM room_marks;
CREATE TRIGGER IF NOT EXISTS board_add_history AFTER INSERT ON room_marks BEGIN
  INSERT INTO room_board_events VALUES(NEW.room,NEW.seq,NEW.id,NEW.shape,strftime('%Y-%m-%dT%H:%M:%SZ','now'));
END;
CREATE TRIGGER IF NOT EXISTS board_edit_history AFTER UPDATE OF seq ON room_marks BEGIN
  INSERT INTO room_board_events VALUES(NEW.room,NEW.seq,NEW.id,NEW.shape,strftime('%Y-%m-%dT%H:%M:%SZ','now'));
END;
CREATE TABLE IF NOT EXISTS room_board_pins (
  room TEXT NOT NULL, seq INTEGER NOT NULL, name TEXT NOT NULL, created TEXT NOT NULL,
  PRIMARY KEY(room,seq), FOREIGN KEY(room,seq) REFERENCES room_board_events(room,seq) ON DELETE CASCADE
);
"""


def before(conn, rid, seq):
    return conn.execute("""SELECT e.* FROM room_board_events e
        JOIN (SELECT mark,max(seq) AS last FROM room_board_events WHERE room=? AND seq<? GROUP BY mark) v
        ON v.mark=e.mark AND v.last=e.seq WHERE e.room=? AND e.shape IS NOT NULL ORDER BY e.seq""",
        (rid, seq, rid)).fetchall()


def check(conn, rid, seq):
    if type(seq) is not int or not 0 < seq < 2**63 or not conn.execute(
            'SELECT 1 FROM room_board_events WHERE room=? AND seq=?', (rid, seq)).fetchone():
        raise ApiError(404, 'missing', '未找到此白板版本。')


def mark(row):
    if row['shape'] is None:
        return dict(id=row['mark'], gone=True)
    return dict(id=row['mark'], **json.loads(row['shape']))


def page(conn, room, at, after=None):
    rid = room['id']
    head = latest(conn, rid)
    if after is not None:
        # Legacy boards can have gaps. Continue from the last actual event.
        if at:
            raise ApiError(422, 'invalid', '请选择一个回放起点。')
        if after:
            check(conn, rid, after)
        rows = conn.execute('SELECT * FROM room_board_events WHERE room=? AND seq>? ORDER BY seq LIMIT 80',
                            (rid, after)).fetchall()
        older = after
    else:
        if at:
            check(conn, rid, at)
        rows = conn.execute('SELECT * FROM room_board_events WHERE room=? AND seq<=? ORDER BY seq DESC LIMIT 81',
                            (rid, at or head)).fetchall()
        older = rows[80]['seq'] if len(rows)>80 else 0
        rows = reversed(rows[:80])
    events = [dict(seq=r['seq'], mark=mark(r), when=local_time(r['created']) or '历史笔迹') for r in rows]
    base = [mark(r) for r in before(conn, rid, events[0]['seq'])] if older and events else []
    pins = [dict(r) for r in conn.execute('SELECT seq,name FROM room_board_pins WHERE room=? ORDER BY seq DESC',
                                          (rid,))]
    return dict(head=head, base=base, events=events, older=older, pins=pins)


def edit(conn, room, user, data):
    from site_app.campus_spaces import text

    rid, seq = room['id'], data.get('seq')
    check(conn, rid, seq)
    if data.get('action') == 'pin':
        name = text(data, 'name', 48)
        if not conn.execute('INSERT OR IGNORE INTO room_board_pins VALUES(?,?,?,?)',
                            (rid, seq, name, _now())).rowcount:
            raise ApiError(409, 'exists', '此版本已有快照。')
        return dict(seq=seq)
    if data.get('action') != 'restore' or room['owner'] != user['forum_user_id']:
        raise ApiError(403, 'forbidden', '仅创建人可以恢复白板。')
    head = latest(conn, rid)
    if data.get('head') != head or seq == head:
        raise ApiError(409, 'changed', '白板已更新，请查看最新画布再决定是否恢复。')
    target = before(conn, rid, seq+1)
    now = _now()
    conn.execute('INSERT OR IGNORE INTO room_board_pins VALUES(?,?,?,?)', (rid, head, '恢复前的画布', now))
    # Restore through new sequence numbers, keeping the IDs, stroke ownership and
    # client keys. Incremental readers see only committed results.
    keep = {r['mark'] for r in target}
    for r in conn.execute('SELECT id FROM room_marks WHERE room=? AND shape IS NOT NULL', (rid,)).fetchall():
        if r['id'] not in keep:
            head += 1
            conn.execute('UPDATE room_marks SET seq=?,shape=NULL WHERE id=?', (head, r['id']))
    for row in target:
        head += 1
        conn.execute('UPDATE room_marks SET seq=?,shape=? WHERE id=?', (head, row['shape'], row['mark']))
    conn.execute('UPDATE research_rooms SET updated=? WHERE id=?', (now, rid))
    conn.execute('INSERT OR IGNORE INTO room_board_pins VALUES(?,?,?,?)', (rid, head, f'从第 {seq} 步恢复', now))
    return dict(seq=head)
