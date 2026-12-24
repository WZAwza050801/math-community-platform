import re
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.errors import ApiError
from site_app.main import create_app
from site_app.problem_editorial_store import digest
from site_app.problem_workspace import (
    RevisionConflict, create_note, delete_note, export_workspace, get_note,
    list_favorites, rebase_note, remove_favorite, save_favorite, update_note,
)
from site_app.trial_editions import SCHEMA as TRIAL_SCHEMA, content_digest


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'problem-workspace.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'problem-workspace-isolated-secret')
    with TestClient(create_app()) as instance:
        yield instance


def actors(client):
    path = client.app.state.settings.db_path
    with closing(connect(path)) as db:
        return tuple(db.execute(
            "SELECT forum_user_id FROM users WHERE email=?",
            (email,),
        ).fetchone()[0] for email in ('lin.an@campus.example', 'qiao.bei@outside.example'))


def login(client, email='lin.an@campus.example'):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200


def export_form(client):
    page = client.get('/account/export')
    assert page.status_code == 200
    fields = {key: re.search(fr'name="{key}" value="([^"]+)"', page.text).group(1)
              for key in ('csrf', 'handle')}
    return {**fields, 'password': 'fixture-password'}


def close_account(client):
    return client.post('/api/v1/account/closure', json={
        'email': 'lin.an@campus.example', 'password': 'fixture-password',
        'confirmation': '注销社区账号', 'intentId': 'workspace-closure-01',
    })


def install_trial_release(db, uid='Q-A'):
    from site_app.trial_editions import installed
    if not installed(db):
        db.executescript(TRIAL_SCHEMA)
    problem = db.execute('SELECT title,statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
    source_sha = digest(problem['statement'])
    content_sha = content_digest(problem['title'], problem['statement'])
    version = db.execute('SELECT coalesce(max(version),0)+1 FROM trial_editions WHERE uid=?', (uid,)).fetchone()[0]
    db.execute('INSERT INTO trial_editions VALUES(?,?,NULL,?,?,?,?,NULL,?)',
               (uid, version, problem['title'], problem['statement'], source_sha, content_sha, '2026-01-01'))
    if version == 1:
        db.execute("INSERT INTO trial_releases VALUES(?,?,'pending')", (uid, version))
        db.execute("INSERT INTO trial_release_config VALUES(1,'synthetic-workspace-selection')")
    else:
        db.execute('UPDATE trial_releases SET version=? WHERE uid=?', (version, uid))
    return version


def test_favorite_and_note_survive_logical_uid_projection(client):
    own, other = actors(client)
    path = client.app.state.settings.db_path
    with closing(connect(path)) as db, db:
        save_favorite(db, own, 'Q-A')
        save_favorite(db, own, 'Q-A')
        note = create_note(db, own, 'Q-A', '投影前后保留')
        assert len(list_favorites(db, own)) == 1
        assert list_favorites(db, other) == []
        assert remove_favorite(db, other, 'Q-A')['removed'] is False
        problem = dict(db.execute('SELECT * FROM problems WHERE problem_uid=?', ('Q-A',)).fetchone())
        db.execute('DELETE FROM problems WHERE problem_uid=?', ('Q-A',))
        assert list_favorites(db, own) == []
        assert get_note(db, own, note['noteId'])['sourceAvailable'] is False
        db.execute('''INSERT INTO problems VALUES(
            :problem_uid,:title,:statement,:assumptions,:overall_status,:scope_kind,:parent_uid,:classifications
        )''', problem)
        assert list_favorites(db, own) == [
            {'problemUid': 'Q-A', 'createdAt': list_favorites(db, own)[0]['createdAt']},
        ]
        assert get_note(db, own, note['noteId'])['sourceAvailable'] is True
    with closing(connect(path)) as reopened:
        assert len(list_favorites(reopened, own)) == 1
        assert get_note(reopened, own, note['noteId'])['body'] == '投影前后保留'


def test_note_owner_cas_conflict_draft_validation_and_delete(client):
    own, other = actors(client)
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        note = create_note(db, own, 'Q-A', '第一版')
        for operation in (
            lambda: get_note(db, other, note['noteId']),
            lambda: update_note(db, other, note['noteId'], 1, '越权正文'),
        ):
            with pytest.raises(ApiError) as denied:
                operation()
            assert denied.value.status == 404
        assert delete_note(db, other, note['noteId']) == {'deleted': False}
        current = update_note(db, own, note['noteId'], 1, '第二版')
        assert current['revision'] == 2
        with pytest.raises(RevisionConflict) as conflict:
            update_note(db, own, note['noteId'], 1, '未提交草稿')
        assert conflict.value.note['body'] == '第二版'
        assert conflict.value.draft == {'body': '未提交草稿', 'baseRevision': 1}
        assert get_note(db, own, note['noteId'])['body'] == '第二版'
        for invalid in ('', ' ', 'x' * 20001):
            with pytest.raises(ApiError) as rejected:
                update_note(db, own, note['noteId'], 2, invalid)
            assert rejected.value.status == 422
        resolved = update_note(db, own, note['noteId'], 2, conflict.value.draft['body'])
        assert resolved['revision'] == 3 and resolved['body'] == '未提交草稿'
        assert delete_note(db, own, note['noteId']) == {'deleted': True}
        with pytest.raises(ApiError):
            get_note(db, own, note['noteId'])


def test_release_version_rebase_withdrawal_and_export_recheck(client):
    own, _ = actors(client)
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        assert install_trial_release(db) == 1
        save_favorite(db, own, 'Q-A')
        note = create_note(db, own, 'Q-A', '版本笔记')
        assert note['sourceVersion'] == 1
        assert install_trial_release(db) == 2
        changed = get_note(db, own, note['noteId'])
        assert changed['sourceChanged'] is True and changed['sourceVersion'] == 1
        rebound = rebase_note(db, own, note['noteId'], 1)
        assert rebound['sourceVersion'] == 2 and rebound['revision'] == 2
        db.execute("DELETE FROM trial_releases WHERE uid='Q-A'")
        assert list_favorites(db, own) == []
        assert get_note(db, own, note['noteId'])['sourceAvailable'] is False
        for operation in (
            lambda: save_favorite(db, own, 'Q-A'),
            lambda: create_note(db, own, 'Q-A', '不可用时新建'),
            lambda: rebase_note(db, own, note['noteId'], 2),
        ):
            with pytest.raises(ApiError) as denied:
                operation()
            assert denied.value.status == 404
        updated = update_note(db, own, note['noteId'], 2, '撤权后编辑本人笔记')
        assert updated['revision'] == 3 and updated['sourceVersion'] == 2
        exported = export_workspace(db, own)
        assert exported['problem_favorites'] == []
        assert exported['problem_notes'][0]['body'] == '撤权后编辑本人笔记'
        assert exported['problem_notes'][0]['source_available'] is False
        db.execute("INSERT INTO trial_releases VALUES('Q-A',2,'pending')")
        assert list_favorites(db, own)[0]['problemUid'] == 'Q-A'


def test_account_export_contains_only_own_workspace_and_omits_conflict_drafts(client):
    own, other = actors(client)
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        save_favorite(db, own, 'Q-A')
        create_note(db, own, 'Q-A', 'OWN-WORKSPACE-NOTE')
        save_favorite(db, other, 'Q-B')
        create_note(db, other, 'Q-B', 'OTHER-WORKSPACE-PRIVATE')
    login(client)
    response = client.post('/account/export', data=export_form(client))
    assert response.status_code == 200 and response.headers['cache-control'] == 'private, no-store'
    scope = response.json()['scope']
    assert [row['problem_uid'] for row in scope['problem_favorites']] == ['Q-A']
    assert [row['body'] for row in scope['problem_notes']] == ['OWN-WORKSPACE-NOTE']
    assert 'OTHER-WORKSPACE-PRIVATE' not in response.text
    assert 'note_conflict_drafts' in response.json()['omitted']
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        db.execute("DELETE FROM problems WHERE problem_uid='Q-A'")
    withdrawn = client.post('/account/export', data=export_form(client)).json()['scope']
    assert withdrawn['problem_favorites'] == []
    assert withdrawn['problem_notes'][0]['source_available'] is False
    assert withdrawn['problem_notes'][0]['body'] == 'OWN-WORKSPACE-NOTE'


def test_closure_workspace_cleanup_is_transactional_and_preserves_other(client):
    own, other = actors(client)
    with closing(connect(client.app.state.settings.db_path)) as db, db:
        save_favorite(db, own, 'Q-A')
        create_note(db, own, 'Q-A', '本人注销清理')
        save_favorite(db, other, 'Q-B')
        create_note(db, other, 'Q-B', '他人注销保留')
        db.execute('''CREATE TRIGGER fail_workspace_closure BEFORE DELETE ON problem_notes
            WHEN OLD.body='本人注销清理'
            BEGIN SELECT RAISE(ABORT,'synthetic workspace closure failure'); END''')
    login(client)
    with pytest.raises(sqlite3.IntegrityError, match='synthetic workspace closure failure'):
        close_account(client)
    with closing(connect(client.app.state.settings.db_path)) as db:
        assert db.execute('SELECT closed FROM users WHERE forum_user_id=?', (own,)).fetchone()[0] == 0
        for table in ('problem_favorites', 'problem_notes', 'sessions'):
            column = 'forum_user_id' if table == 'sessions' else 'user_id'
            assert db.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (own,)).fetchone()[0] == 1
        db.execute('DROP TRIGGER fail_workspace_closure')
    assert close_account(client).status_code == 200
    with closing(connect(client.app.state.settings.db_path)) as db:
        for table in ('problem_favorites', 'problem_notes', 'sessions'):
            column = 'forum_user_id' if table == 'sessions' else 'user_id'
            assert db.execute(f'SELECT count(*) FROM {table} WHERE {column}=?', (own,)).fetchone()[0] == 0
            if table != 'sessions':
                assert db.execute(f'SELECT count(*) FROM {table} WHERE user_id=?', (other,)).fetchone()[0] == 1
        assert db.execute(
            "SELECT body FROM problem_notes WHERE user_id=?", (other,),
        ).fetchone()[0] == '他人注销保留'
