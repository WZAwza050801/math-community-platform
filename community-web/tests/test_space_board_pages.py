"""Member-only whiteboard views and live presence."""
from contextlib import closing
import time

from site_app import space_live_board
from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_live_board import stroke
from test_space_workroom import draw
from test_trial_corrections import editions


def test_board_and_collaboration_share_access_and_marks(editions):
    c, out = editions
    room = pair(c)
    board = room + '/board'
    live = board + '/collaborate'
    assert live in visit(c, 'member', room).text
    for path in (board, live):
        result = visit(c, 'peer', path)
        assert result.status_code == 200 and 'no-store' in result.headers['cache-control']
        assert 'data-work="board"' in result.text and 'data-symbols' in result.text
        assert '/account/share/board/' in result.text
        assert ('data-viewers' in result.text) == (path == live)
        assert ('data-labels' in result.text) == (path == live)
        assert visit(c, 'staff', path).status_code == 404
    assert live in visit(c, 'member', board).text
    assert '返回数学白板' in visit(c, 'peer', live).text
    data = stroke(action='add', tool='math', text='x^2', points=[[300, 150]])
    for _ in range(2):
        assert draw(c, 'peer', board + '/state', **data).status_code == 200
    state = visit(c, 'member', board + '/state').json()
    assert state['seq'] == len(state['marks']) == 1 and state['marks'][0]['text'] == 'x^2'
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', live).status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', live).status_code == 404


def test_pending_invite_and_roster_boundaries(editions):
    c, _ = editions
    room = pair(c)
    other = create_space(c)
    assert post(c, 'member', 'invite', path=other).status_code == 303
    assert visit(c, 'peer', other + '/board/collaborate').status_code == 404
    assert visit(c, 'peer', other + '/board/live?once=1').status_code == 404

    def roster(who, path):
        response = visit(c, who, path + '/board/live?once=1')
        assert response.status_code == 200 and 'no-store' in response.headers['cache-control']
        viewers = response.json()['viewers']
        assert all(set(v) == {'handle', 'nickname'} for v in viewers)
        return [v['handle'] for v in viewers]

    assert roster('member', room) == ['member']
    assert roster('peer', room) == ['member', 'peer']
    assert roster('peer', room) == ['member', 'peer']
    assert roster('member', other) == ['member']
    assert roster('member', room) == ['member', 'peer']
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert roster('member', room) == ['member']


def test_block_hides_both_presence_and_unfinished_strokes(editions):
    c, out = editions
    room = pair(c)
    befriend(c, 'reviewer')
    assert post(c, 'member', 'invite', handle='reviewer', path=room).status_code == 303
    assert post(c, 'reviewer', 'join', path=room).status_code == 303
    live = room + '/board/live'
    for actor in ('peer', 'reviewer'):
        assert visit(c, actor, live + '?once=1').status_code == 200
        assert draw(c, actor, live, **stroke()).status_code == 200
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('reviewer','peer')")
    for actor in ('peer', 'reviewer'):
        data = visit(c, actor, live + '?once=1').json()
        assert [v['handle'] for v in data['viewers']] == [actor]
        assert not data['strokes']
    assert len(visit(c, 'member', live + '?once=1').json()['viewers']) == 3


def test_presence_expires_without_removing_saved_marks(editions, monkeypatch):
    c, _ = editions
    board = pair(c) + '/board'
    path = board + '/live?once=1'
    assert draw(c, 'peer', board + '/state', **stroke(action='add')).status_code == 200
    monkeypatch.setattr(space_live_board, 'PRESENCE_TTL', .25)
    assert len(visit(c, 'peer', path).json()['viewers']) == 1
    assert len(visit(c, 'member', path).json()['viewers']) == 2
    time.sleep(.35)
    result = visit(c, 'member', path).json()
    assert [v['handle'] for v in result['viewers']] == ['member']
    assert result['seq'] == 1 and not result['strokes']
