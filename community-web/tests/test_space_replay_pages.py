"""Board history and replay share saved events and enforce current membership."""
from contextlib import closing

from site_app.db import connect
from site_app.space_board import modify
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_workroom import draw
from test_trial_corrections import editions


def test_board_pages_links_empty_and_membership(editions):
    c, _ = editions
    room = pair(c)
    board = room+'/board'
    home = visit(c, 'member', room).text
    tools = visit(c, 'peer', board).text
    for path in (board+'/history', board+'/replay'):
        assert path in home and path in tools
        response = visit(c, 'peer', path)
        assert response.status_code == 200 and 'no-store' in response.headers['cache-control']
        assert 'data-restore' not in response.text and 'data-export="pdf" disabled' in response.text
        assert 'data-speed' in response.text and 'data-empty' in response.text
        assert visit(c, 'staff', path).status_code == 404
        assert visit(c, 'member', path+'?at=1').status_code == 404
    assert 'data-steps' in visit(c, 'member', board+'/history').text
    assert 'data-restore' in visit(c, 'member', board+'/history').text
    assert 'data-steps' not in visit(c, 'member', board+'/replay').text
    assert not visit(c, 'member', board+'/history/state?after=0').json()['events']
    assert post(c, 'member', 'remove', path=room).status_code == 303
    for path in ('/history', '/replay', '/history/state?after=0'):
        assert visit(c, 'peer', board+path).status_code == 404


def test_board_replay_position_and_snapshot(editions):
    c, _ = editions
    board = pair(c)+'/board'
    path = board+'/history/state'
    result = draw(c, 'peer', board+'/state', action='add', key='b'*32, tool='math', color='green',
                  points=[[500,300]], text='x^2')
    assert result.status_code == 200
    assert draw(c, 'member', board+'/state', action='erase', id=result.json()['id']).status_code == 200
    assert draw(c, 'peer', path, action='pin', seq=1, name='<b>第一步</b>').status_code == 200
    assert draw(c, 'member', path, action='pin', seq=1, name='其他').status_code == 409
    for page, other in [('history','replay'), ('replay','history')]:
        view = visit(c, 'peer', board+'/'+page+'?at=1')
        assert view.status_code == 200 and 'data-at="1"' in view.text
        assert board+'/'+other+'?at=1' in view.text and '<b>第一步</b>' not in view.text
    assert visit(c, 'member', create_space(c)+'/board/replay?at=1').status_code == 404
    chunk = visit(c, 'peer', path+'?after=1').json()
    assert chunk['older'] == 1 and chunk['base'][0]['text'] == 'x^2'
    assert chunk['events'][0]['mark']['gone'] and chunk['pins'][0]['seq'] == 1
    assert visit(c, 'peer', path+'?after=1&at=2').status_code == 422
    assert visit(c, 'peer', path+'?after=3').status_code == 404
    assert draw(c, 'peer', path, action='restore', seq=1, head=2).status_code == 403


def test_replay_handles_gaps_between_saved_segments(editions):
    c, out = editions
    room = pair(c)
    rid = room.rsplit('/',1)[-1]
    path = room+'/board/history/state'
    with closing(connect(out/'index.sqlite')) as db, db:
        row = db.execute('SELECT * FROM research_rooms WHERE id=?',(rid,)).fetchone()
        for i in range(165):
            modify(db,row,'member',dict(action='add',key=f'{i:032x}',tool='line',color='ink',points=[[i,0],[i,90]]))
        # Older installations only backfilled the last state per mark.
        db.execute('DELETE FROM room_board_events WHERE room=? AND seq IN (81,82,160)', (rid,))
    chunks = []
    after = 0
    for _ in range(3):
        packet = visit(c, 'peer', path+'?after='+str(after)).json()
        assert packet['older']==after and len(packet['base'])==len(chunks)
        assert 1 <= len(packet['events']) <= 80
        chunks.extend(event['seq'] for event in packet['events'])
        after = chunks[-1]
    assert chunks == [n for n in range(1,166) if n not in (81,82,160)]
    assert visit(c, 'peer', path+'?at=163').json()['older']==80
