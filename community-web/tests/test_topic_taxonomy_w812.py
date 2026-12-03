"""W8-12 后半：二级标签父子关系由服务端校验，旧标签与旧字段完全兼容。

覆盖：
- 建标签：slug 规则、重名 409、父必须存在且是根、不能挂第三层。
- 挂标签：只允许「根 + 它的直接子」或只有根；跨根、只给子不给父、停用标签一律拒绝。
- 显示：讨论页与专题列表出现「父 / 子」；未挂标签时整块不渲染，旧字段不变。
- 兼容：直接写库留下的「只剩子标签」历史数据仍能补出父标签显示。
- 权限：非站务看不到维护页，写操作 403；CSRF 缺失被拒。
"""

import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.main import create_app

PASSWORD = 'fixture-password'
STAFF_EMAIL = 's1@campus.example'
MEMBER_EMAIL = 'lin.an@campus.example'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'taxonomy.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-taxonomy-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login_web(client, email):
    response = client.post('/login', data={'email': email, 'password': PASSWORD}, follow_redirects=False)
    assert response.status_code == 303, response.text


def csrf_from_page(client, path='/staff/taxonomy'):
    html = client.get(path).text
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, f'{path} 未注入 CSRF'
    return match.group(1)


def create(client, csrf, slug, name, parent=''):
    return client.post('/staff/taxonomy/terms',
                       data={'csrf': csrf, 'slug': slug, 'name': name, 'parent': parent},
                       follow_redirects=False)


def makeup(client, csrf):
    """两根一子，供后续用例复用。"""
    assert create(client, csrf, 'analysis', '分析').status_code == 303
    assert create(client, csrf, 'geometry', '几何').status_code == 303
    assert create(client, csrf, 'inequality', '不等式', 'analysis').status_code == 303


def test_create_validates_slug_parent_and_depth(client):
    login_web(client, STAFF_EMAIL)
    csrf = csrf_from_page(client)
    assert create(client, csrf, 'Bad Slug', '坏标识').status_code == 422
    assert create(client, csrf, 'analysis', '分析').status_code == 303
    assert create(client, csrf, 'analysis', '重复').status_code == 409
    assert create(client, csrf, 'inequality', '不等式', 'missing').status_code == 422
    assert create(client, csrf, 'inequality', '不等式', 'analysis').status_code == 303
    # 第三层：拿子标签当父，应拒绝。
    assert create(client, csrf, 'cauchy', '柯西', 'inequality').status_code == 422
    # 空名称被拒。
    assert create(client, csrf, 'empty-name', '   ').status_code == 422
    tree = client.get('/staff/taxonomy').text
    assert '分析' in tree and '不等式' in tree


def test_assign_enforces_single_root_and_direct_child(client):
    login_web(client, STAFF_EMAIL)
    csrf = csrf_from_page(client)
    makeup(client, csrf)
    base = {'csrf': csrf, 'topicId': '102'}

    ok = client.post('/staff/taxonomy/assign', data={**base, 'parent': 'analysis', 'child': 'inequality'},
                     follow_redirects=False)
    assert ok.status_code == 303
    # 只给子不给父：拒绝。
    orphan = client.post('/staff/taxonomy/assign', data={**base, 'parent': '', 'child': 'inequality'},
                         follow_redirects=False)
    assert orphan.status_code == 422
    # 子不属于所选父：拒绝。
    wrong = client.post('/staff/taxonomy/assign', data={**base, 'parent': 'geometry', 'child': 'inequality'},
                        follow_redirects=False)
    assert wrong.status_code == 422
    # 父标签不存在 / 把子当父：拒绝。
    assert client.post('/staff/taxonomy/assign', data={**base, 'parent': 'inequality'},
                       follow_redirects=False).status_code == 422
    # 话题不存在：404。
    assert client.post('/staff/taxonomy/assign', data={'csrf': csrf, 'topicId': '999999', 'parent': 'analysis'},
                       follow_redirects=False).status_code == 404
    # 清空可恢复「未挂标签」。
    assert client.post('/staff/taxonomy/assign', data={**base, 'parent': ''},
                       follow_redirects=False).status_code == 303
    with connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM topic_taxonomy WHERE topic_id=102').fetchone()[0] == 0


def test_retired_terms_reject_new_assignments_but_keep_history(client):
    login_web(client, STAFF_EMAIL)
    csrf = csrf_from_page(client)
    makeup(client, csrf)
    assert client.post('/staff/taxonomy/assign', data={'csrf': csrf, 'topicId': '102', 'parent': 'analysis'},
                       follow_redirects=False).status_code == 303
    assert client.post('/staff/taxonomy/retire', data={'csrf': csrf, 'slug': 'analysis', 'retired': '1'},
                       follow_redirects=False).status_code == 303
    # 历史挂载照旧显示。
    page = client.get('/discussions/102').text
    assert 'thread-tags' in page and '分析' in page
    # 新的挂载被拒。
    assert client.post('/staff/taxonomy/assign', data={'csrf': csrf, 'topicId': '103', 'parent': 'analysis'},
                       follow_redirects=False).status_code == 422
    # 恢复后可再次挂载。
    assert client.post('/staff/taxonomy/retire', data={'csrf': csrf, 'slug': 'analysis', 'retired': '0'},
                       follow_redirects=False).status_code == 303
    assert client.post('/staff/taxonomy/assign', data={'csrf': csrf, 'topicId': '103', 'parent': 'analysis'},
                       follow_redirects=False).status_code == 303


def test_tags_render_on_discussion_and_community_without_touching_old_fields(client):
    login_web(client, STAFF_EMAIL)
    csrf = csrf_from_page(client)
    makeup(client, csrf)
    client.post('/staff/taxonomy/assign', data={'csrf': csrf, 'topicId': '102', 'parent': 'analysis', 'child': 'inequality'},
                follow_redirects=False)
    page = client.get('/discussions/102').text
    assert 'data-topic-tags' in page
    assert '分析' in page and '不等式' in page
    # 旧话题字段仍然原样输出。
    api = client.get('/api/v1/discussions/102').json()
    assert api['topic']['tags'] == {'parent': {'slug': 'analysis', 'name': '分析'},
                                    'child': {'slug': 'inequality', 'name': '不等式'}}
    assert 'topicKind' in api['topic']
    # 未挂标签的 103 页不出现标签块。
    untouched = client.get('/discussions/103').text
    assert 'data-topic-tags' not in untouched
    assert 'tags' not in client.get('/api/v1/discussions/103').json()['topic']
    # 专题列表页对已挂标签的话题显示标签。
    community_slug = api['topic']['communitySlug']
    listing = client.get('/communities/' + community_slug).text
    assert 'topic-tag' in listing and '不等式' in listing


def test_legacy_child_only_row_still_renders_parent(client):
    login_web(client, STAFF_EMAIL)
    csrf = csrf_from_page(client)
    makeup(client, csrf)
    db_path = client.app.state.settings.db_path
    # 模拟旧数据：只有子标签一行，没有父标签行。
    with sqlite3.connect(db_path) as db:
        db.execute("INSERT INTO topic_taxonomy (topic_id,slug) VALUES (102,'inequality')")
        db.commit()
    page = client.get('/discussions/102').text
    assert 'data-topic-tags' in page
    assert '分析' in page and '不等式' in page
    api = client.get('/api/v1/discussions/102').json()
    assert api['topic']['tags']['parent']['slug'] == 'analysis'
    assert api['topic']['tags']['child']['slug'] == 'inequality'


def test_non_staff_and_missing_csrf_are_rejected(client):
    assert client.get('/staff/taxonomy', follow_redirects=False).status_code == 303
    login_web(client, MEMBER_EMAIL)
    assert client.get('/staff/taxonomy').status_code == 403
    assert client.post('/staff/taxonomy/terms',
                       data={'csrf': '', 'slug': 'x', 'name': 'X'},
                       follow_redirects=False).status_code in {403, 422}
    login_web(client, STAFF_EMAIL)
    no_csrf = client.post('/staff/taxonomy/terms',
                          data={'slug': 'no-csrf', 'name': '无 CSRF'},
                          follow_redirects=False)
    assert no_csrf.status_code in {400, 403}
    with connect(client.app.state.settings.db_path) as conn:
        assert conn.execute("SELECT 1 FROM taxonomy_terms WHERE slug='no-csrf'").fetchone() is None
