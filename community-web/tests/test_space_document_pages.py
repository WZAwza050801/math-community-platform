"""Read-only live document, collaborative editor and publication boundaries."""
from contextlib import closing

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_realtime import sync
from test_space_workroom import draw
from test_trial_corrections import editions


def test_reader_and_editor_are_separate_member_views(editions):
    c, out = editions
    room = create_space(c)
    editor = room+'/document'
    reader = editor+'/read'
    befriend(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    for path in (reader, reader+'/state', editor, editor+'/state', editor+'/export'):
        assert visit(c, 'peer', path).status_code == 404
    home = visit(c, 'member', room).text
    assert '多人协同编辑' in home and reader in home
    view = visit(c, 'member', reader)
    assert 'no-store' in view.headers['cache-control']
    assert '文档还是空的' in view.text and 'data-editor>' not in view.text
    assert 'codemirror.js' not in view.text and 'space-reader.js' in view.text
    assert visit(c, 'member', editor+'/export').status_code == 404
    page = visit(c, 'member', editor).text
    assert reader in page and 'data-editor>' in page and 'data-publish disabled' in page
    assert 'data-expand' in page and 'data-conflict' in page and '实时预览' in page
    assert 'space-document.js' in page and 'codemirror.js' in page
    assert not c.app.state.room_cursors
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute('SELECT * FROM room_documents').fetchall()


def test_live_reader_shows_only_synchronized_body_and_tracks_editor_presence(editions):
    c, _ = editions
    room = pair(c)
    editor = room+'/document'
    reader = editor+'/read'
    path = reader+'/state'
    state = visit(c, 'peer', path).json()
    assert not state['html'] and not state['editors']
    first = sync(c, 'member', editor+'/state', 0, [[[0, '## 正文', '', '面积 $A$', '',
        '<script>unsafe()</script>', '', '![图](https://example.invalid/a.png)']]], cursor=2)
    assert first.status_code == 200
    changed = visit(c, 'peer', path+'?known='+state['stamp'])
    packet = changed.json()
    assert 'no-store' in changed.headers['cache-control'] and packet['handle'] == 'peer'
    assert packet['editors'][0]['handle'] == 'member' and len(packet['editors']) == 1
    assert packet['version'] == 1 and 'formula-src' in packet['html'] and '正文' in packet['html']
    assert '<script>' not in packet['html'] and '<img' not in packet['html']
    assert '正文' in visit(c, 'peer', reader).text
    assert '正文' not in visit(c, 'peer', room+'/note').text
    same = visit(c, 'peer', path+'?known='+packet['stamp']).json()
    assert 'html' not in same and 'body' not in same
    assert len(c.app.state.room_cursors) == 1
    key = next(iter(c.app.state.room_cursors))
    c.app.state.room_cursors[key] = (1, 2, 0)
    assert not visit(c, 'peer', path+'?known='+packet['stamp']).json()['editors']
    export = visit(c, 'peer', editor+'/export')
    assert 'attachment' in export.headers['content-disposition'] and 'no-store' in export.headers['cache-control']
    assert export.content.decode() == visit(c, 'peer', editor+'/state').json()['body']
    assert post(c, 'member', 'remove', path=room).status_code == 303
    for suffix in ('/read', '/read/state', '/export', '/state', ''):
        assert visit(c, 'peer', editor+suffix).status_code == 404


def test_reader_follows_initial_note_then_tracks_independent_revisions(editions):
    c, _ = editions
    room = pair(c)
    path = room+'/document/state'
    read = room+'/document/read/state'
    before = visit(c, 'peer', read).json()
    assert post(c, 'member', 'note', path=room, revision=0, body='初稿').status_code == 303
    initial = visit(c, 'peer', read+'?known='+before['stamp']).json()
    assert '初稿' in initial['html'] and initial['matches']
    assert draw(c, 'peer', path, client='a'*32, changes=[[[2, '协同内容']]], version=0, base=1).status_code == 200
    state = visit(c, 'peer', read).json()
    assert not state['matches'] and not state['conflict']
    assert post(c, 'member', 'note', path=room, revision=1, body='独立新版').status_code == 303
    changed = visit(c, 'peer', read+'?known='+state['stamp']).json()
    assert changed['conflict'] and '协同内容' in changed['html'] and '独立新版' not in changed['html']
    assert draw(c, 'peer', path, action='publish', version=1, revision=2).status_code == 409
    assert draw(c, 'peer', path, action='publish', version=1, revision=2, merged=True).status_code == 200
    final = visit(c, 'member', read+'?known='+changed['stamp']).json()
    assert final['revision'] == 3 and final['matches'] and not final['conflict']
    assert '协同内容' in visit(c, 'member', room+'/note').text
