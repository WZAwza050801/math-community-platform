"""Transient board strokes share the same access rules as saved shapes."""
import time
from contextlib import closing

from site_app.db import connect
from test_space_workroom import draw
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def stroke(key='a', **kw):
    return dict(key=key * 32, action='preview', tool='pen', color='green',
                width=7, points=[[10, 15], [40, 80]]) | kw


def test_preview_before_commit_and_no_late_replay(editions):
    c, out = editions
    room = pair(c)
    board = room + '/board'
    live = board + '/live'
    assert draw(c, 'member', live, **stroke()).status_code == 200
    packet = visit(c, 'peer', live+'?once=1')
    assert 'no-store' in packet.headers['cache-control']
    live_stroke, = packet.json()['strokes']
    assert live_stroke['handle'] == 'member'
    assert live_stroke['points'] == [[10, 15], [40, 80]] and live_stroke['width'] == 7
    assert not visit(c, 'member', live+'?once=1').json()['strokes']
    with closing(connect(out / 'index.sqlite')) as db:
        assert not db.execute('SELECT 1 FROM room_marks').fetchone()
    assert draw(c, 'member', live, **stroke(points=[[3, 4], [90, 60]])).status_code == 200
    assert visit(c, 'peer', live+'?once=1').json()['strokes'][0]['points'][-1] == [90, 60]
    assert draw(c, 'member', board+'/state', **stroke(action='add')).status_code == 200
    assert draw(c, 'member', live, **stroke()).status_code == 200
    final = visit(c, 'peer', live+'?once=1').json()
    assert final['seq'] == 1 and not final['strokes']
    marks = visit(c, 'peer', board+'/state').json()['marks']
    assert len(marks) == 1 and marks[0]['width'] == 7


def test_live_boundaries_cancel_and_expiry(editions, monkeypatch):
    from site_app import space_live_board
    c, _ = editions
    room = pair(c)
    live = room + '/board/live'
    assert visit(c, 'staff', live).status_code == 404
    assert draw(c, 'staff', live, **stroke()).status_code == 404
    assert draw(c, 'peer', live, csrf='member', **stroke()).status_code == 403
    for bad in (dict(tool='text'), dict(width=200), dict(points=[[0, 751]]), dict(key='bad')):
        assert draw(c, 'peer', live, **(stroke() | bad)).status_code == 422
    assert draw(c, 'peer', live, **stroke('c')).status_code == 200
    assert draw(c, 'peer', live, **stroke('d')).status_code == 200
    assert draw(c, 'peer', live, action='cancel', key='c'*32).status_code == 200
    assert len(visit(c, 'member', live+'?once=1').json()['strokes']) == 1
    assert draw(c, 'peer', live, action='cancel', key='d'*32).status_code == 200
    assert not visit(c, 'member', live+'?once=1').json()['strokes']
    monkeypatch.setattr(space_live_board, 'LIFETIME', .15)
    draw(c, 'peer', live, **stroke('e'))
    time.sleep(.25)
    assert not visit(c, 'member', live+'?once=1').json()['strokes']


def test_preview_room_and_revocation(editions):
    c, out = editions
    room = pair(c)
    other = create_space(c)
    live = room + '/board/live'
    assert draw(c, 'peer', live, **stroke(tool='line')).status_code == 200
    assert not visit(c, 'member', other+'/board/live?once=1').json()['strokes']
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert not visit(c, 'member', live+'?once=1').json()['strokes']
    assert visit(c, 'peer', live+'?once=1').status_code == 404
    assert draw(c, 'peer', live, **stroke()).status_code == 404
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', live+'?once=1').status_code == 404
