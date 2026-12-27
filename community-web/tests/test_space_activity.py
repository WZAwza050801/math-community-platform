"""Access, timeline cursors and publishing inside a private research space."""
from contextlib import closing
import re
from types import SimpleNamespace

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def test_activity_paths_and_notifications(editions):
    c, out = editions
    room = pair(c)
    feed, compose = room + '/activity', room + '/compose'
    links = visit(c, 'member', room).text
    for path in (feed, compose):
        assert path in links
        result = visit(c, 'peer', path)
        assert result.status_code == 200 and 'no-store' in result.headers['cache-control']
        assert visit(c, 'staff', path).status_code == 404
    assert '发布第一条记录' in visit(c, 'peer', feed).text
    assert '<title>发布记录 · Mathesis</title>' in visit(c, 'peer', compose).text
    assert post(c, 'peer', 'draft', path=room+'/draft', body='draft-only-sentinel-762', base=0).status_code == 200
    body = '## 讨论问题\n\n$$x^2$$\n\n@peer @peer 组内文字\n\n<script>alert(1)</script>\n\n![图](https://example.invalid/x)'
    result = post(c, 'member', 'discuss', path=compose, body=body)
    assert result.status_code == 303
    target = result.headers['location']
    assert target.startswith(feed + '#entry-')
    ident = target.split('#entry-')[1]
    single = feed + '?entry=' + ident
    for path in (feed, single, feed + '?kind=discuss'):
        html = visit(c, 'peer', path).text
        assert '组内文字' in html and 'formula-src' in html
        assert '<script>alert(1)' not in html and '<img src="https://example.invalid' not in html
        assert 'draft-only-sentinel-762' not in html
        assert compose + '?reply=' + ident in html
    assert '@member </textarea>' in visit(c, 'peer', compose + '?reply=' + ident).text
    assert visit(c, 'member', compose + '?reply=' + ident).status_code == 404
    inbox = visit(c, 'peer', '/account/notifications?kind=mention')
    assert inbox.text.count('查看讨论') == 1 and '组内文字' not in inbox.text
    endpoint = re.search('action="(/account/notifications/[^"]+/read)"', inbox.text)[1]
    assert post(c, 'peer', 'read', path=endpoint).headers['location'] == single
    other = create_space(c)
    assert visit(c, 'member', other + '/activity?entry=' + ident).status_code == 404
    assert visit(c, 'member', other + '/compose?reply=' + ident).status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    for path in (feed, compose, single):
        assert visit(c, 'peer', path).status_code == 404
    assert post(c, 'peer', 'progress', path=compose, body='removed').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', compose).status_code == visit(c, 'member', feed).status_code == 404


def test_entry_publish_allowlist_and_paper_access(editions, monkeypatch):
    c, _ = editions
    room = pair(c)
    path, feed = room + '/compose', room + '/activity'
    assert visit(c, 'member', path + '?kind=note').status_code == 422
    assert visit(c, 'member', path + '?kind=paper').status_code == 422
    for action in ('note', 'restore', 'invite', 'dissolve', 'remove', 'join', 'other'):
        assert post(c, 'member', action, path=path, body='invalid', revision=0).status_code == 422
    for body in ('   ', 'x'*3001):
        assert post(c, 'peer', 'discuss', path=path, body=body).status_code == 422
    assert post(c, 'peer', 'progress', path=path, csrf='member', body='csrf').status_code == 403
    assert post(c, 'staff', 'progress', path=path, body='guest').status_code == 404
    assert visit(c, 'peer', room+'/check?panel=activity').json()['total'] == 0
    monkeypatch.setattr(c.app.state, 'trial_research_archive', SimpleNamespace(
        papers=lambda _request: [dict(ref='paper-ref', title='Article title')]), raising=False)
    assert 'Article title' in visit(c, 'peer', path + '?kind=paper').text
    assert post(c, 'peer', 'paper', path=path, paper='', body='no paper').status_code == 422
    assert post(c, 'peer', 'paper', path=path, paper='bad', body='no').status_code == 404
    assert post(c, 'peer', 'paper', path=path, paper='paper-ref', body='导读').status_code == 303
    assert '/papers/paper-ref' in visit(c, 'member', feed + '?kind=paper').text
    c.cookies.set('session', 'member')
    headers = {'X-Space-Entry': '1'}
    bad = c.post(path, headers=headers, data=dict(action='progress', csrf='member', body=' '))
    assert bad.status_code == 422 and 'no-store' in bad.headers['cache-control']
    result = c.post(path, headers=headers, data=dict(action='progress', csrf='member', body='已证明'))
    assert result.status_code == 200 and result.json()['href'].startswith(feed + '#entry-')
    assert 'no-store' in result.headers['cache-control']
    assert '已证明' in visit(c, 'peer', feed+'?kind=progress').text
    assert '导读' not in visit(c, 'peer', feed+'?kind=progress').text
    assert post(c, 'member', 'note', path=room, body='组内共享', revision=0).status_code == 303
    assert room+'/history' in visit(c, 'peer', feed+'?kind=note').text
    assert visit(c, 'peer', room+'/check?panel=activity').json()['total'] == 3


def test_activity_permissions_paging_and_blocks(editions):
    c, out = editions
    room = pair(c)
    feed, compose = room + '/activity', room + '/compose'
    befriend(c, 'reviewer')
    assert post(c, 'member', 'invite', 'reviewer', path=room).status_code == 303
    for path in (feed, compose):
        assert visit(c, 'reviewer', path).status_code == 404
    assert post(c, 'reviewer', 'discuss', path=compose, body='pending').status_code == 404
    assert post(c, 'reviewer', 'join', path=room).status_code == 303
    target = post(c, 'reviewer', 'discuss', path=compose, body='blocked-body').headers['location'].split('#entry-')[1]
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.executemany("""INSERT INTO research_entries(room,author,kind,body,created)
                          VALUES(?,'member','progress',?,'2026-12-27T01:30:00Z')""",
                       [(room.split('/')[-1], f'进展第{i}条') for i in range(52)])
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','reviewer')")
    assert visit(c, 'peer', feed + '?entry=' + target).status_code == 404
    assert visit(c, 'peer', compose + '?reply=' + target).status_code == 404
    assert '@reviewer' not in visit(c, 'peer', compose).text
    first = visit(c, 'peer', feed).text
    assert 'blocked-body' not in first and '共 52 条' in first
    assert first.count('data-event="progress"') == 50
    cursor = re.search(r'kind=all&amp;before=(\d+)', first)[1]
    older = visit(c, 'peer', feed + '?kind=all&before=' + cursor).text
    assert older.count('data-event="progress"') == 2 and '进展第0条' in older
    assert 'blocked-body' not in older
    assert 'blocked-body' in visit(c, 'member', feed+'?kind=discuss').text
    for query in ('?kind=other', '?before=-1'):
        assert visit(c, 'peer', feed + query).status_code == 422
    for key in ('0', '-1', '9'*30):
        assert visit(c, 'peer', feed + '?entry=' + key).status_code == 404
