"""Campus collections on synthetic release data, never on the live database."""
from contextlib import closing
import re

from site_app.db import connect, init_db
from site_app.trial_research_archive import document_ref
from test_trial_research_archive import archive_reading


ROOT = '/account/bookmarks'
REF = document_ref('shared')


def add_folder(client, name='几何'):
    created = client.post(ROOT + '/groups', data=dict(csrf='reader', action='create', name=name), follow_redirects=False)
    assert created.status_code == 303
    link = created.headers['location']
    assert link.startswith(ROOT + '/groups/group-')
    return link, link.split('/')[-1]


def change(client, kind, action, **extra):
    data = dict(csrf='reader', action=action, problemUid='a', paperRef=REF)
    data.update(extra)
    return client.post(ROOT + '/' + kind + 's/save', data=data, follow_redirects=False)


def test_collections_mixed_items_and_default_recovery(archive_reading):
    c, _, out = archive_reading
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("INSERT INTO problem_favorites VALUES ('reader','a','2026-10-01')")
        db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod)
                      VALUES('saved','saved','数学专题','分析','试读',989,'public',1,1)""")
        db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version)
                      VALUES(989,'saved','讨论样本','reader','published','public',0,1)""")
    assert '取消收藏' in c.get('/problems/a').text
    assert '收藏论文' in c.get('/papers/' + REF).text
    assert '默认' in c.get(ROOT).text
    assert change(c, 'paper', 'save').status_code == 303
    assert change(c, 'paper', 'save').status_code == 303
    assert '取消收藏' in c.get('/papers/' + REF).text
    assert c.post('/discussions/989/bookmark', data=dict(csrf='reader', action='save'),
                  follow_redirects=False).status_code == 303
    init_db(out / 'index.sqlite')
    page = c.get(ROOT)
    assert '全部 3' in page.text and 'no-store' in page.headers['cache-control']
    assert '研究题目 1' in page.text and '论文 1' in page.text and '讨论 1' in page.text
    assert 'href="/papers/' + REF + '?uid=a"' in page.text
    assert 'href="/discussions/989?window=1"' in page.text and 'None 条回复' not in page.text
    assert len(re.findall('<li data-kind=', c.get(ROOT + '?kind=paper').text)) == 1
    link, group = add_folder(c)
    assert '全部 0' in c.get(link).text
    for kind in ('paper', 'problem'):
        assert change(c, kind, 'move', groupId=group).headers['location'] == link
    assert c.post(ROOT + '/topics/989', data=dict(action='move', csrf='reader', groupId=group),
                  follow_redirects=False).headers['location'] == link
    assert '全部 3' in c.get(link).text and '全部 0' in c.get(ROOT + '/groups/default').text
    assert '全部 1' in c.get(link + '?q=讨论样本').text
    assert '确认删除分组' in c.get(link + '?manage=1').text
    assert '等周问题' in c.post(ROOT + '/groups', data=dict(csrf='reader', groupId=group,
                                                      action='rename', name='等周问题')).text
    assert c.post(ROOT + '/groups', data=dict(csrf='reader', groupId=group, action='delete')).status_code == 200
    assert c.get(link).status_code == 404
    assert '全部 3' in c.get(ROOT + '/groups/default').text
    with closing(connect(out / 'index.sqlite')) as db, db:
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
        db.execute("UPDATE topics SET visibility='private' WHERE id=989")
    assert '讨论样本' not in c.get(ROOT).text
    for kind in ('paper', 'problem'):
        assert change(c, kind, 'remove').status_code == 303
    assert '全部 0' in c.get(ROOT).text


def test_owner_source_and_replay_checks(archive_reading):
    c, _, out = archive_reading
    link, group = add_folder(c, '仅自己可见')
    assert change(c, 'paper', 'save', problemUid='unrelated').status_code == 404
    assert change(c, 'paper', 'save', csrf='other').status_code == 403
    assert change(c, 'problem', 'move', groupId=group).status_code == 404
    for kind in ('paper', 'problem'):
        assert change(c, kind, 'save').status_code == 303
        assert change(c, kind, 'move', groupId=group).status_code == 303
    recent = '/api/v1/me/bookmarks/recent-paper?uid=a&ref=' + REF
    assert c.get(recent).json()['locator'] == 'PDF 第 2 页'
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('peer','peer','peer@example.invalid','x','peer',1)""")
        db.execute("INSERT INTO sessions VALUES('peer','peer',1,'peer','2999-01-01T00:00:00Z')")
    c.cookies.set('session', 'peer')
    assert c.get(link).status_code == 404
    assert '仅自己可见' not in c.get(ROOT).text and '全部 0' in c.get(ROOT).text
    for kind in ('paper', 'problem'):
        assert change(c, kind, 'remove').status_code == 403
        assert change(c, kind, 'move', csrf='peer', groupId=group).status_code == 409
    assert c.post(ROOT + '/groups', data=dict(csrf='peer', groupId=group, action='delete')).status_code == 404
    c.cookies.set('session', 'reader')
    assert '全部 2' in c.get(link).text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert '全部 0' in c.get(link).text
    assert c.get(recent).status_code == 404
    assert change(c, 'paper', 'save').status_code == 404
    c.cookies.clear()
    for path in (link, ROOT):
        assert c.get(path, follow_redirects=False).status_code == 303
    assert c.get(recent).status_code == 401
