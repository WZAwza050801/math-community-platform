"""Visibility, timeline cursors and shared notes in campus research spaces."""
from contextlib import closing
import re

from site_app.db import connect
from test_campus_social import SPACES, befriend, post, visit
from test_trial_corrections import editions


def create_space(c):
    response = post(c, 'member', 'create', path=SPACES, uid='a', title='几何读书会')
    assert response.status_code == 303
    return response.headers['location']


def test_room_directory_only_lists_available_editions_and_own_relations(editions):
    c, out = editions
    assert c.get(SPACES, follow_redirects=False).status_code == 303
    create = visit(c, 'member', SPACES + '?uid=a')
    assert 'value="a" selected' in create.text and 'value="b"' not in create.text
    assert 'no-store' in create.headers['cache-control']
    assert '原题目已不可用' in visit(c, 'member', SPACES + '?uid=b').text
    assert visit(c, 'member', SPACES + '?scope=unknown').status_code == 422
    room = create_space(c)
    befriend(c)
    assert post(c, 'member', 'note', path=room, revision=0, body='组内草稿').status_code == 303
    assert post(c, 'member', 'invite', path=room).status_code == 303

    def listing(who, scope):
        return visit(c, who, SPACES + '?scope=' + scope).text

    assert room in listing('member', 'owned') and room not in listing('member', 'joined')
    assert room not in listing('staff', 'all') and room not in listing('peer', 'joined')
    invite = listing('peer', 'invited')
    assert '几何读书会' in invite and f'action="{room}"' in invite and f'href="{room}"' not in invite
    assert '组内草稿' not in invite and '位成员' not in invite
    assert visit(c, 'peer', room).status_code == visit(c, 'peer', room + '/check').status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert '2 位成员' in listing('peer', 'joined') and room not in listing('peer', 'invited')
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert room not in listing('peer', 'all') and room not in listing('member', 'all')
    assert visit(c, 'member', room).status_code == 404


def test_visible_activity_cursor_is_independent_of_filter_and_paging(editions):
    c, out = editions
    room = create_space(c)
    for actor in ['peer', 'reviewer']:
        befriend(c, actor)
        assert post(c, 'member', 'invite', actor, path=room).status_code == 303
        assert post(c, actor, 'join', path=room).status_code == 303
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.executemany("""INSERT INTO research_entries(room,author,kind,body,created)
                          VALUES(?,'member','discuss',?,'2026-12-27T01:30:00Z')""",
                       [(room.rsplit('/', 1)[1], f'讨论第{i}条') for i in range(52)])
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','reviewer')")
    assert post(c, 'member', 'progress', path=room, body='已确认').status_code == 303
    latest = visit(c, 'peer', room + '/check').json()['latest']
    assert post(c, 'reviewer', 'discuss', path=room, body='不可见记录').status_code == 303
    assert visit(c, 'peer', room + '/check').json()['latest'] == latest
    first = visit(c, 'peer', room + '?kind=discuss').text
    assert first.count('data-event="discuss"') == 50 and '不可见记录' not in first and '已确认' not in first
    cursor = re.search(r'kind=discuss&amp;before=(\d+)', first)[1]
    older = visit(c, 'peer', room + '?kind=discuss&before=' + cursor).text
    assert older.count('data-event="discuss"') == 2 and '讨论第0条' in older
    assert all(f'data-latest="{latest}"' in page for page in [first, older])
    assert '已确认' in visit(c, 'peer', room + '?kind=progress').text
    for query in ['?kind=invalid', '?before=-1']:
        assert visit(c, 'peer', room + query).status_code == 422


def test_shared_note_markup_and_conflict_keep_both_versions_private(editions):
    c, _ = editions
    room = create_space(c)
    body = '## 边界条件\n\n$$x^2$$\n\n> 核对边界。\n\n<script>alert(1)</script>\n\n![图](https://example.invalid/x)'
    assert post(c, 'member', 'note', path=room, body=body, revision=0).status_code == 303
    latest = visit(c, 'member', room)
    assert '<blockquote>' in latest.text and 'formula-src' in latest.text
    assert '<script>alert(1)' not in latest.text and '<img src="https://example.invalid' not in latest.text
    assert 'no-store' in latest.headers['cache-control']
    stale = post(c, 'member', 'note', path=room, body='另一份待合并草稿', revision=0)
    assert stale.status_code == 409 and 'no-store' in stale.headers['cache-control']
    assert '另一份待合并草稿' in stale.text and '边界条件' in stale.text
    assert 'name="revision" value="1"' in stale.text and '另一份待合并草稿' not in visit(c, 'member', room).text
