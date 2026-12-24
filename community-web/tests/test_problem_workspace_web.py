import re
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'problem-workspace-web.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'problem-workspace-web-isolated-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(instance, email='lin.an@campus.example'):
    response = instance.post('/login', data={'email': email, 'password': 'fixture-password'}, follow_redirects=False)
    assert response.status_code == 303


def csrf(page, selector=None):
    text = page.text
    if selector:
        attribute = selector.strip('[]')
        form = re.search(fr'<form\b[^>]*\b{re.escape(attribute)}\b[^>]*>.*?</form>', text, re.DOTALL)
        assert form is not None
        text = form.group(0)
    field = re.search(r'name="csrf" value="([^"]+)"', text)
    assert field is not None
    return field.group(1)


def note_id(page):
    match = re.search(r'data-note-id="([^"]+)"', page.text)
    assert match is not None
    return match.group(1)


def test_notes_create_update_conflict_draft_and_private_headers(client):
    guest = client.get('/account/notes', follow_redirects=False)
    assert guest.status_code == 303 and guest.headers['location'] == '/login?next=/account/notes'
    assert guest.headers['cache-control'] == 'private, no-store'
    login(client)
    assert 'href="/account/notes"' in client.get('/account').text
    empty = client.get('/account/notes')
    assert empty.status_code == 200 and empty.headers['cache-control'] == 'private, no-store'
    token = csrf(empty, '[data-note-create]')
    invalid = client.post('/account/notes', data={
        'csrf': token, 'problemUid': 'Q-A', 'body': ' ',
    })
    assert invalid.status_code == 422 and invalid.headers['cache-control'] == 'private, no-store'
    created = client.post('/account/notes', data={
        'csrf': token, 'problemUid': 'Q-A', 'body': '第一版',
    }, follow_redirects=False)
    assert created.status_code == 303 and created.headers['cache-control'] == 'private, no-store'
    page = client.get('/account/notes')
    assert '第一版' in page.text and 'href="/problems/Q-A"' in page.text
    identifier = note_id(page)
    updated = client.post(f'/account/notes/{identifier}', data={
        'csrf': token, 'expectedRevision': '1', 'body': '第二版', 'action': 'update',
    }, follow_redirects=False)
    assert updated.status_code == 303
    conflict = client.post(f'/account/notes/{identifier}', data={
        'csrf': token, 'expectedRevision': '1', 'body': '未提交草稿', 'action': 'update',
    })
    assert conflict.status_code == 409 and conflict.headers['cache-control'] == 'private, no-store'
    assert '未提交草稿' in conflict.text and '第二版' in conflict.text
    assert 'data-current-revision="2"' in conflict.text
    note_section = re.search(
        fr'<section[^>]*data-note-id="{re.escape(identifier)}".*?</section>', conflict.text, re.DOTALL,
    ).group(0)
    assert re.search(r'name="expectedRevision" value="2"', note_section)
    with closing(connect(client.app.state.settings.db_path)) as db:
        row = db.execute('SELECT body,revision FROM problem_notes WHERE id=?', (identifier,)).fetchone()
        assert tuple(row) == ('第二版', 2)
    resolved = client.post(f'/account/notes/{identifier}', data={
        'csrf': token, 'expectedRevision': '2', 'body': '未提交草稿', 'action': 'update',
    }, follow_redirects=False)
    assert resolved.status_code == 303
    assert 'data-revision="3"' in client.get('/account/notes').text


def test_cross_account_note_actions_are_404_and_old_form_is_rejected(client):
    login(client)
    token = csrf(client.get('/account/notes'), '[data-note-create]')
    assert client.post('/account/notes', data={
        'csrf': token, 'problemUid': 'Q-A', 'body': '甲的私密正文',
    }, follow_redirects=False).status_code == 303
    identifier = note_id(client.get('/account/notes'))
    old_form = {
        'csrf': token, 'expectedRevision': '1', 'body': '换号覆盖', 'action': 'update',
    }
    login(client, 'qiao.bei@outside.example')
    stale = client.post(f'/account/notes/{identifier}', data=old_form)
    assert stale.status_code == 403 and '甲的私密正文' not in stale.text
    other_token = csrf(client.get('/account/notes'), '[data-note-create]')
    for action in ('update', 'rebase', 'delete'):
        response = client.post(f'/account/notes/{identifier}', data={
            'csrf': other_token, 'expectedRevision': '1', 'body': '乙不可见', 'action': action,
        })
        assert response.status_code == 404
        assert '甲的私密正文' not in response.text and '乙不可见' not in response.text
    with closing(connect(client.app.state.settings.db_path)) as db:
        assert db.execute('SELECT body FROM problem_notes WHERE id=?', (identifier,)).fetchone()[0] == '甲的私密正文'
    login(client)
    fresh_token = csrf(client.get('/account/notes'), '[data-note-create]')
    deleted = client.post(f'/account/notes/{identifier}', data={
        'csrf': fresh_token, 'expectedRevision': '1', 'action': 'delete',
    }, follow_redirects=False)
    assert deleted.status_code == 303
    assert identifier not in client.get('/account/notes').text


def test_problem_favorites_are_separate_from_discussion_groups(client):
    login(client)
    page = client.get('/account/bookmarks')
    token = csrf(page, '[data-problem-favorite-create]')
    for _ in range(2):
        saved = client.post('/account/bookmarks/problems/save', data={
            'csrf': token, 'action': 'save', 'problemUid': 'Q-A',
        }, follow_redirects=False)
        assert saved.status_code == 303 and saved.headers['cache-control'] == 'private, no-store'
    page = client.get('/account/bookmarks')
    assert page.text.count('data-problem-favorite="Q-A"') == 1
    assert '已收藏的公开讨论' in page.text and '收藏分组' in page.text
    group = client.post('/account/bookmarks/groups', data={
        'csrf': token, 'action': 'create', 'name': '数论',
    }, follow_redirects=False)
    assert group.status_code == 303
    assert '数论' in client.get('/account/bookmarks').text
    removed = client.post('/account/bookmarks/problems/save', data={
        'csrf': token, 'action': 'remove', 'problemUid': 'Q-A',
    }, follow_redirects=False)
    assert removed.status_code == 303
    assert 'data-problem-favorite="Q-A"' not in client.get('/account/bookmarks').text
    with closing(connect(client.app.state.settings.db_path)) as db:
        assert db.execute("SELECT COUNT(*) FROM bookmark_groups WHERE name='数论'").fetchone()[0] == 1


def test_withdrawal_hides_source_but_preserves_own_note_and_restores_favorite(client):
    login(client)
    token = csrf(client.get('/account/notes'), '[data-note-create]')
    client.post('/account/notes', data={'csrf': token, 'problemUid': 'Q-A', 'body': '撤权后仍可编辑'})
    identifier = note_id(client.get('/account/notes'))
    favorite_token = csrf(client.get('/account/bookmarks'), '[data-problem-favorite-create]')
    client.post('/account/bookmarks/problems/save', data={
        'csrf': favorite_token, 'problemUid': 'Q-A', 'action': 'save',
    })
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        problem = dict(db.execute("SELECT * FROM problems WHERE problem_uid='Q-A'").fetchone())
        title = problem['title']
        db.execute("DELETE FROM problems WHERE problem_uid='Q-A'")
    withdrawn = client.get('/account/notes')
    assert withdrawn.status_code == 200 and '撤权后仍可编辑' in withdrawn.text
    assert title not in withdrawn.text and '题目当前不可读' in withdrawn.text
    assert 'href="/problems/Q-A"' not in withdrawn.text
    assert 'data-problem-favorite="Q-A"' not in client.get('/account/bookmarks').text
    updated = client.post(f'/account/notes/{identifier}', data={
        'csrf': token, 'expectedRevision': '1', 'body': '撤权后的第二版', 'action': 'update',
    }, follow_redirects=False)
    assert updated.status_code == 303
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        db.execute('''INSERT INTO problems VALUES(
            :problem_uid,:title,:statement,:assumptions,:overall_status,:scope_kind,:parent_uid,:classifications
        )''', problem)
    restored = client.get('/account/notes')
    assert title in restored.text and '撤权后的第二版' in restored.text
    assert 'data-problem-favorite="Q-A"' in client.get('/account/bookmarks').text


def test_invalid_note_revision_and_missing_favorite_do_not_write(client):
    login(client)
    token = csrf(client.get('/account/notes'), '[data-note-create]')
    missing = client.post('/account/notes', data={
        'csrf': token, 'problemUid': 'Q-NOT-FOUND', 'body': '不能保存',
    })
    assert missing.status_code == 404 and '不能保存' in missing.text
    favorite_token = csrf(client.get('/account/bookmarks'), '[data-problem-favorite-create]')
    favorite = client.post('/account/bookmarks/problems/save', data={
        'csrf': favorite_token, 'problemUid': 'Q-NOT-FOUND', 'action': 'save',
    })
    assert favorite.status_code == 404 and favorite.headers['cache-control'] == 'private, no-store'
    with closing(connect(client.app.state.settings.db_path)) as db:
        assert db.execute('SELECT COUNT(*) FROM problem_notes').fetchone()[0] == 0
        assert db.execute('SELECT COUNT(*) FROM problem_favorites').fetchone()[0] == 0
