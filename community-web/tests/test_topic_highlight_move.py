import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'highlight.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-topic-highlight-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    return {'Authorization': 'Bearer ' + result.json()['token']}


def topic_version(client, topic_id):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        return db.execute('SELECT version FROM topics WHERE id=?', (topic_id,)).fetchone()[0]


def topic_row(client, topic_id):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        return db.execute('SELECT community_id,highlight,version FROM topics WHERE id=?', (topic_id,)).fetchone()


def act(client, headers, topic_id, **body):
    body.setdefault('reason', '')
    body.setdefault('expectedVersion', topic_version(client, topic_id))
    body['action'] = body.pop('action')
    return client.post(f'/api/v1/staff/discussions/{topic_id}/actions', headers=headers, json=body)


def test_highlight_accepts_controlled_palette_and_clears(client):
    staff = login(client, 's1@campus.example')
    user = login(client, 'qiao.bei@outside.example')
    body = {'action': 'highlight', 'highlight': 'amber', 'reason': '', 'expectedVersion': topic_version(client, 102),
            'intentId': 'highlight-topic-test-001'}
    assert client.post('/api/v1/staff/discussions/102/actions', json=body, headers=user).status_code == 403
    result = client.post('/api/v1/staff/discussions/102/actions', json=body, headers=staff)
    assert result.status_code == 200
    assert result.json()['highlight'] == 'amber'
    assert topic_row(client, 102)['highlight'] == 'amber'
    # 同一请求标识重放返回同一结果，不重复写审计
    again = client.post('/api/v1/staff/discussions/102/actions', json=body, headers=staff)
    assert again.json() == result.json()
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM topic_moderation_actions WHERE action='highlight'").fetchone()[0] == 1
    cleared = client.post('/api/v1/staff/discussions/102/actions', headers=staff, json={
        'action': 'unhighlight', 'reason': '', 'expectedVersion': result.json()['version'],
        'intentId': 'unhighlight-topic-test-001'})
    assert cleared.status_code == 200
    assert cleared.json()['highlight'] is None
    assert topic_row(client, 102)['highlight'] is None


@pytest.mark.parametrize('bad', ['red', '#ff0000', 'AMBER', '', None, ['amber']])
def test_highlight_rejects_values_outside_palette(client, bad):
    staff = login(client, 's1@campus.example')
    response = act(client, staff, 102, action='highlight', highlight=bad, intentId='bad-highlight-test-001')
    assert response.status_code == 422
    assert topic_row(client, 102)['highlight'] is None
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        snapshot = db.execute('SELECT version FROM topics WHERE id=102').fetchone()[0]
    assert snapshot == topic_version(client, 102)


def test_highlight_is_stable_and_surfaces_in_list_and_thread(client):
    staff = login(client, 's1@campus.example')
    result = act(client, staff, 102, action='highlight', highlight='teal',
                 reason='站务高亮', intentId='stable-highlight-test-001')
    assert result.status_code == 200
    board = client.get('/api/v1/communities/number-theory').json()
    listed = [item for item in board['items'] + board['pinned'] if item['id'] == 102]
    assert listed and listed[0]['highlight'] == 'teal'
    # 稳定链接不变；讨论页仍可读取同一主题
    detail = client.get('/api/v1/discussions/102').json()
    assert detail['topic']['id'] == 102
    assert detail['topic']['highlight'] == 'teal'
    assert detail['topic']['publicUrl'].endswith('/discussions/102')
    page = client.get('/discussions/102')
    assert page.status_code == 200
    assert 'data-highlight="teal"' in page.text
    assert '高亮 · 青蓝' in page.text
    assert '不表示数学结论或推荐等级' in page.text
    community = client.get('/communities/number-theory')
    assert community.status_code == 200
    assert 'data-highlight="teal"' in community.text
    assert '高亮 · 青蓝' in community.text


def test_dirty_highlight_value_is_not_exposed(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET highlight='chartreuse' WHERE id=102")
    board = client.get('/api/v1/communities/number-theory').json()
    listed = [item for item in board['items'] + board['pinned'] if item['id'] == 102]
    assert listed and 'highlight' not in listed[0]
    page = client.get('/discussions/102')
    assert page.status_code == 200
    assert 'data-highlight' not in page.text


def test_move_topic_is_transactional_and_clears_old_pin(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET pinned_topic_ids='[102]' WHERE id='nt'")
    before = topic_version(client, 102)
    result = act(client, staff, 102, action='move_topic', communityId='ht',
                 reason='专题调整', intentId='move-topic-test-001')
    assert result.status_code == 200
    assert result.json() == {'topicId': 102, 'version': before + 1, 'communityId': 'ht'}
    row = topic_row(client, 102)
    assert row['community_id'] == 'ht'
    assert row['version'] == before + 1
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        pins = json.loads(db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0])
        assert 102 not in pins
        assert db.execute("SELECT COUNT(*) FROM topic_moderation_actions WHERE action='move_topic'").fetchone()[0] == 1
    old_board = client.get('/api/v1/communities/number-theory').json()
    assert all(item['id'] != 102 for item in old_board['items'] + old_board['pinned'])
    new_board = client.get('/api/v1/communities/homotopy').json()
    assert any(item['id'] == 102 for item in new_board['items'] + new_board['pinned'])
    # 稳定链接继续指向同一主题，并显示新专题名
    detail = client.get('/api/v1/discussions/102').json()
    assert detail['topic']['communitySlug'] == 'homotopy'
    assert detail['topic']['publicUrl'].endswith('/discussions/102')


def test_move_topic_rejects_unknown_empty_and_same_destination(client):
    staff = login(client, 's1@campus.example')
    assert act(client, staff, 102, action='move_topic', communityId='nowhere',
               reason='x', intentId='move-unknown-test-001').status_code == 422
    assert act(client, staff, 102, action='move_topic', communityId='staff',
               reason='x', intentId='move-private-test-001').status_code == 422
    assert act(client, staff, 102, action='move_topic', communityId='nt',
               reason='x', intentId='move-same-test-001').status_code == 409
    assert act(client, staff, 102, action='move_topic', communityId='ht',
               reason='', intentId='move-noreason-test-001').status_code == 422
    assert act(client, staff, 102, action='move_topic', communityId='ht',
               reason='ok', intentId='move-stale-test-001',
               expectedVersion=topic_version(client, 102) - 1).status_code == 409
    assert topic_row(client, 102)['community_id'] == 'nt'


def test_move_topic_leaves_malformed_pin_data_alone(client):
    staff = login(client, 's1@campus.example')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE communities SET pinned_topic_ids='not json' WHERE id='nt'")
    response = act(client, staff, 102, action='move_topic', communityId='ht',
                   reason='专题调整', intentId='move-badpin-test-001')
    assert response.status_code == 409
    assert topic_row(client, 102)['community_id'] == 'nt'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT pinned_topic_ids FROM communities WHERE id='nt'").fetchone()[0] == 'not json'
        assert db.execute("SELECT COUNT(*) FROM topic_moderation_actions WHERE action='move_topic'").fetchone()[0] == 0


def test_staff_page_exposes_highlight_and_move_controls(client):
    with TestClient(create_app()) as session:
        session.post('/api/v1/auth/login', json={'email': 's1@campus.example', 'password': 'fixture-password'})
        page = session.get('/staff/discussions/102')
    assert page.status_code == 200
    assert 'name="highlight"' in page.text
    assert page.text.count('name="action" value="highlight"') == 1
    assert 'name="communityId"' in page.text
    assert 'name="action" value="move_topic"' in page.text
    assert '高亮：无' in page.text
    # 目标专题不含当前专题，也不含非公开专题
    assert '<option value="ht">' in page.text
    assert '<option value="nt">' not in page.text
    assert '<option value="staff">' not in page.text


def test_highlight_upgrade_validates_column_shape(tmp_path):
    from site_app.db import SCHEMA, connect, init_db
    old_schema = SCHEMA.replace(',\n  highlight TEXT\n', '\n')
    assert 'highlight TEXT' not in old_schema
    good = tmp_path / 'upgrade-highlight.sqlite'
    with connect(good) as db:
        db.executescript(old_schema)
        db.commit()
    init_db(good)
    with connect(good) as db:
        columns = {row['name']: row for row in db.execute('PRAGMA table_info(topics)')}
        assert columns['highlight']['type'] == 'TEXT'
        assert not columns['highlight']['notnull']
        assert columns['highlight']['dflt_value'] is None
    bad = tmp_path / 'bad-highlight.sqlite'
    with connect(bad) as db:
        db.executescript(old_schema)
        db.execute('ALTER TABLE topics ADD COLUMN highlight TEXT NOT NULL DEFAULT "amber"')
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(bad)
    with connect(bad) as db:
        columns = {row['name']: row for row in db.execute('PRAGMA table_info(topics)')}
        assert columns['highlight']['notnull'] == 1
