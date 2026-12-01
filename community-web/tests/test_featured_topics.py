import concurrent.futures
import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'features.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-featured-topics-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for topic_id in (8101, 8102, 8103, 8104):
                db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,"
                           "last_public_activity_at,views,views_known,reply_count,like_count,version) "
                           "VALUES (?,'nt',?,'user-a','published','public','2026-11-20T00:00:00Z',"
                           "'2026-11-20T00:00:00Z',1,1,1,1,1)", (topic_id, f'精选讨论{topic_id}'))
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    return {'Authorization': 'Bearer ' + response.json()['token']}


def feature(client, staff, topic_id, reason='适合讨论', source='站务编辑', rank=1):
    return client.post(f'/api/v1/staff/discussions/{topic_id}/actions', headers=staff, json={
        'action': 'feature', 'reason': reason, 'source': source, 'rank': rank, 'expectedVersion': 1,
        'expectedFeatureVersion': 0, 'intentId': f'feature-topic-{topic_id}'})


def test_feature_permission_replay_home_navigation_and_visibility(client):
    staff = login(client, 's1@campus.example')
    user = login(client, 'qiao.bei@outside.example')
    assert feature(client, user, 8101).status_code == 403
    first = feature(client, staff, 8101, reason='精选理由甲', source='编辑来源甲', rank=1)
    assert first.status_code == 200
    assert feature(client, staff, 8101, reason='精选理由甲', source='编辑来源甲', rank=1).json() == first.json()
    assert feature(client, staff, 8102, reason='精选理由乙', source='编辑来源乙', rank=2).status_code == 200
    page = client.get('/')
    assert '精选讨论8101' in page.text and '精选理由甲' in page.text and '编辑来源甲' in page.text
    assert 'id="featured-reading"' not in client.get('/', headers={'X-Demo-Forum': 'down'}).text
    second = client.get('/?featured=1')
    assert '精选讨论8102' in second.text and '精选理由乙' in second.text and '编辑来源乙' in second.text
    assert 'aria-current="page"' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=8101")
    after = client.get('/')
    assert '精选讨论8101' not in after.text and '精选理由甲' not in after.text
    assert '精选讨论8102' in after.text


def test_recommendations_are_stable_unique_and_revalidate_visibility(client):
    staff = login(client, 's1@campus.example')
    assert feature(client, staff, 8101).status_code == 200
    first = client.get('/discussions/8102?recommendSeed=0').text
    repeat = client.get('/discussions/8102?recommendSeed=0').text
    assert '可能错过' in first and '精选讨论8102</a>' not in first
    import re
    pattern = r'data-recommended-topic="(\d+)"'
    ids = re.findall(pattern, first)
    assert len(ids) == len(set(ids)) == 3 and ids == re.findall(pattern, repeat)
    changed = re.findall(pattern, client.get('/discussions/8102?recommendSeed=1').text)
    assert changed != ids
    filtered = client.get('/discussions/8102?window=1&order=newest&recommendSeed=0').text
    assert 'window=1&amp;order=newest&amp;recommendSeed=1#recommendations' in filtered
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=?", (int(ids[0]),))
    assert ids[0] not in re.findall(pattern, client.get('/discussions/8102?recommendSeed=0').text)


def test_feature_version_conflict_and_withdraw(client):
    staff = login(client, 's1@campus.example')
    created = feature(client, staff, 8101)
    assert created.status_code == 200
    endpoint = '/api/v1/staff/discussions/8101/actions'
    body = {'action': 'unfeature', 'reason': '', 'expectedVersion': created.json()['version'],
            'expectedFeatureVersion': 0, 'intentId': 'withdraw-feature-stale-001'}
    assert client.post(endpoint, headers=staff, json=body).status_code == 409
    body['expectedFeatureVersion'] = created.json()['featureVersion']
    body['intentId'] = 'withdraw-feature-test-001'
    assert client.post(endpoint, headers=staff, json=body).status_code == 200
    assert 'id="featured-reading"' not in client.get('/').text


def test_feature_time_window_source_escaping_and_schema_conflict(client, tmp_path):
    staff = login(client, 's1@campus.example')
    body = {'action': 'feature', 'reason': '<script>bad</script>', 'source': '编辑 <来源>', 'rank': 1,
            'startsAt': '2026-11-24T08:00:00Z', 'endsAt': '2026-11-25T08:00:00Z', 'expectedVersion': 1,
            'expectedFeatureVersion': 0, 'intentId': 'timed-feature-test-001'}
    assert client.post('/api/v1/staff/discussions/8101/actions', headers=staff, json=body).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-24T07:59:59Z' WHERE key='stats_as_of'")
    assert 'id="featured-reading"' not in client.get('/').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-24T08:00:00Z' WHERE key='stats_as_of'")
    page = client.get('/').text
    assert '&lt;script&gt;bad&lt;/script&gt;' in page and '编辑 &lt;来源&gt;' in page
    assert '<script>bad</script>' not in page
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-25T08:00:00Z' WHERE key='stats_as_of'")
    assert 'id="featured-reading"' not in client.get('/').text
    assert '&lt;script&gt;bad&lt;/script&gt;' not in client.get('/discussions/8102').text
    from site_app.db import SCHEMA, connect, init_db
    path = tmp_path / 'feature-conflict.sqlite'
    with connect(path) as db:
        db.executescript(SCHEMA)
        db.execute('CREATE TABLE topic_features (topic_id INTEGER PRIMARY KEY, note TEXT)')
        db.execute("INSERT INTO topic_features VALUES (1,'keep')")
        db.commit()
    with pytest.raises(RuntimeError):
        init_db(path)
    with connect(path) as db:
        assert db.execute('SELECT note FROM topic_features').fetchone()['note'] == 'keep'
        assert 'reply_locked_at' not in {row['name'] for row in db.execute('PRAGMA table_info(topics)')}


def test_concurrent_feature_edits_and_hidden_community(client):
    staff_a = login(client, 's1@campus.example')
    staff_b = login(client, 's2@campus.example')
    barrier = threading.Barrier(2)
    def save(headers, intent):
        barrier.wait()
        return client.post('/api/v1/staff/discussions/8101/actions', headers=headers, json={
            'action': 'feature', 'reason': '推荐理由', 'source': '编辑来源', 'rank': 1,
            'expectedVersion': 1, 'expectedFeatureVersion': 0, 'intentId': intent})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        left = pool.submit(save, staff_a, 'race-feature-a-001')
        right = pool.submit(save, staff_b, 'race-feature-b-001')
        assert sorted((left.result().status_code, right.result().status_code)) == [200, 409]
    assert 'id="featured-reading"' in client.get('/').text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM topic_moderation_actions WHERE topic_id=8101').fetchone()[0] == 1
        db.execute("UPDATE communities SET visibility='private' WHERE id='nt'")
    assert 'id="featured-reading"' not in client.get('/').text
