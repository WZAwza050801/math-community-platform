"""Trial-wide shell and moderator controls, on disposable data only."""
from contextlib import closing
import json
import re

import pytest

from site_app.db import connect
from test_trial_corrections import editions


def seed(out):
    with closing(connect(out / 'index.sqlite')) as db, db:
        for person, roles in [('peer', ['news_editor']), ('reviewer2', ['staff', 'news_editor', 'archive_editor'])]:
            db.execute('UPDATE users SET roles=? WHERE handle=?', (json.dumps(roles), person))
        db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod)
                      VALUES('nav','nav','研究专题','数论','数论',881,'public',1,1)""")
        for i, title in enumerate(['素数间隔与筛法', '关于黎曼猜想的讨论', '零点分布的一个问题'], 901):
            state = 'published' if i == 901 else 'pending'
            db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version)
                          VALUES(?,'nav',?,'member',?,'public',0,1)""", (i, title, state))
            db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,source_markdown,state,created_at,version)
                          VALUES(?,?,1,'member',?,?,'2026-12-26T08:30:00Z',1)""", (i, i, '关于' + title + '，这里整理了几个待核对的细节。', state))
        db.execute("""INSERT INTO post_corrections(post_id,author_id,source_markdown,reason,expected_version,state,created_at)
                      VALUES(901,'member','补充筛法的适用范围。','补上前提条件',1,'pending','2026-12-26T09:30:00Z')""")
        db.execute("""INSERT INTO reports(id,reporter_id,topic_id,post_number,rule_code,note,state,version,intent_id,created_at)
                      VALUES('r-nav','peer',901,1,'spam','请核对引文和来源。','open',1,'intent-nav','2026-12-26T09:00:00Z')""")


@pytest.fixture
def station(editions):
    client, out = editions
    seed(out)
    client.cookies.set('session', 'staff')
    return client, out


def test_navigation_follows_roles_and_never_grants_access(station):
    client, _ = station
    for actor, allowed in [('member', set()), ('staff', {'workbench','traffic','topics','moderation','problem-corrections'}),
                           ('reviewer', {'problems','problem-corrections'}), ('publisher', {'problem-corrections'}),
                           ('peer', {'news'})]:
        client.cookies.set('session', actor)
        for path in ['/', '/account', '/problems', '/help', '/search?q=math']:
            r = client.get(path)
            assert r.status_code == 200 and 'data-private-identity' in r.text
            assert '全站导航' in r.text and 'data-campus-roles=' in r.text
            assert 'no-store' in r.headers['cache-control']
            nav = r.text.split('id="ac-side"', 1)[1].split('</aside>', 1)[0]
            for endpoint in ('workbench','traffic','topics','moderation','news','problems','problem-corrections'):
                assert (f'href="/staff/{endpoint}"' in nav) == (endpoint in allowed), (path, actor, endpoint)
        for endpoint in ('workbench','traffic','topics','news','problems','moderation','problem-corrections'):
            r = client.get('/staff/' + endpoint, follow_redirects=False)
            assert (r.status_code == 200) == (endpoint in allowed), (actor, endpoint)
            if endpoint not in allowed:
                assert '请核对引文' not in r.text and '关于黎曼猜想' not in r.text
    client.cookies.clear()
    assert '全站导航' not in client.get('/').text
    assert client.get('/staff/topics', follow_redirects=False).status_code == 303


def test_queue_selection_preserves_review_target_and_csrf(station):
    client, out = station
    page = client.get('/staff/topics?pick=902&category=数论')
    assert page.status_code == 200 and '待审 2' in page.text
    assert 'action="/staff/topics/902/decision"' in page.text and 'action="/staff/topics/903/decision"' not in page.text
    assert '关于零点分布的一个问题' not in page.text
    form = dict(re.findall(r'<input type="hidden" name="(csrf|expectedVersion|intentId)" value="([^"]+)"', page.text))
    form.update(action='return', reason='需要补充来源')
    url = '/staff/topics/902/decision'
    assert client.post(url, data=dict(form, csrf='peer')).status_code == 403
    assert client.post(url, data=form, follow_redirects=False).status_code == 303
    assert client.post(url, data=dict(form, intentId='check-old-version')).status_code == 409
    history = client.get('/staff/topics?state=needs_revision')
    assert '关于黎曼猜想的讨论' in history.text and '/decision"' not in history.text
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT state FROM topics WHERE id=903').fetchone()[0] == 'pending'
    assert '待审 1' in client.get('/staff/topics').text


def test_moderation_history_corrections_and_auxiliary_pages(station):
    client, _ = station
    for path in ('corrections','moderation','moderation?state=done','moderation?state=mine','replies',
                 'taxonomy','notices','workbench','contact','traffic','message-reports','problem-corrections'):
        r = client.get('/staff/' + path)
        assert r.status_code == 200 and 'class="station"' in r.text, path
    r = client.get('/staff/corrections')
    assert '补充筛法的适用范围' in r.text and '关于素数间隔与筛法' in r.text
    assert '请核对引文' in client.get('/staff/moderation').text
    client.cookies.set('session', 'reviewer')
    assert client.get('/staff/problems?cursor=invalid').status_code == 409
    client.cookies.set('session', 'member')
    assert client.get('/staff/problems?cursor=invalid', follow_redirects=False).status_code == 303


def test_another_reviewer_cannot_retarget_an_open_form(station):
    client, out = station
    path = '/staff/topics?pick=903'
    first = client.get(path).text
    stale = dict(re.findall(r'<input type="hidden" name="(csrf|expectedVersion|intentId)" value="([^"]+)"', first))
    client.cookies.set('session', 'reviewer2')
    current = client.get(path).text
    form = dict(re.findall(r'<input type="hidden" name="(csrf|expectedVersion|intentId)" value="([^"]+)"', current))
    url = '/staff/topics/903/decision'
    assert client.post(url, data=dict(form, action='return', reason='补充参考资料'), follow_redirects=False).status_code == 303
    client.cookies.set('session', 'staff')
    assert client.post(url, data=dict(stale, action='approve')).status_code == 409
    changed = client.get(path).text
    assert '请重新选择' in changed and '/decision"' not in changed
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT state FROM topics WHERE id=903').fetchone()[0] == 'needs_revision'
        assert db.execute('SELECT state FROM topics WHERE id=902').fetchone()[0] == 'pending'


def test_report_filters_and_mine_are_scoped_to_decision_author(station):
    client, _ = station
    assert '/staff/reports/r-nav/decision' not in client.get('/staff/moderation?category=申诉').text
    page = client.get('/staff/moderation?category=举报').text
    form = dict(re.findall(r'<input type="hidden" name="(csrf|expectedVersion|intentId)" value="([^"]+)"', page))
    result = client.post('/staff/reports/r-nav/decision', data=dict(form, action='close', reason='核实后关闭'),
                         follow_redirects=False)
    assert result.status_code == 303
    assert '核实后关闭' in client.get('/staff/moderation?state=mine').text
    client.cookies.set('session', 'reviewer2')
    assert '核实后关闭' not in client.get('/staff/moderation?state=mine').text
    assert '核实后关闭' in client.get('/staff/moderation?state=done').text
