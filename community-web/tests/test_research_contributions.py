import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import init_db
from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'site.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as result:
        yield result


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['token']}


@pytest.mark.parametrize(('kind', 'label'), [
    ('subquestion', '子问题'), ('partial_result', '局部结果'), ('counterexample', '反例'),
    ('literature', '文献补充'), ('attempt', '尝试记录'),
])
def test_contribution_follows_existing_review_and_publication(client, kind, label):
    author = login(client, 'lin.an@campus.example')
    payload = {'communityId': 'number-theory', 'title': '合成研究贡献', 'sourceMarkdown': '合成证据',
               'topicKind': 'discussion', 'researchContributionKind': kind, 'intentId': 'research-' + kind}
    response = client.post('/api/v1/discussions', headers=author, json=payload)
    assert response.status_code == 200
    topic_id = response.json()['topicId']
    assert response.json()['researchContributionKind'] == kind
    assert client.post('/api/v1/discussions', headers=author, json=payload).json() == response.json()
    assert client.post('/api/v1/discussions', headers=author,
                       json={**payload, 'researchContributionKind': 'different'}).status_code == 409
    assert client.get(f'/api/v1/discussions/{topic_id}').status_code == 404
    assert label in client.get('/staff/topics', headers=login(client, 's1@campus.example')).text
    mine = client.get('/api/v1/me/posts', headers=author).json()['topics']
    assert next(item for item in mine if item['topicId'] == topic_id)['researchContributionKind'] == kind
    status = client.get('/api/v1/me/submissions/topic/' + payload['intentId'], headers=author).json()
    assert status['researchContributionKind'] == kind
    staff = login(client, 's1@campus.example')
    assert client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff,
                       json={'action': 'approve', 'reason': '合成审核', 'expectedVersion': 1,
                             'intentId': 'approve-research-' + kind}).status_code == 200
    topic = client.get(f'/api/v1/discussions/{topic_id}').json()['topic']
    assert topic['topicKind'] == 'discussion'
    assert topic['researchContributionKind'] == kind
    items = client.get('/api/v1/communities/number-theory?sort=new').json()['items']
    assert next(item for item in items if item['id'] == topic_id)['researchContributionKind'] == kind
    assert label in client.get(f'/discussions/{topic_id}').text
    assert label in client.get('/communities/number-theory?sort=new').text


def test_invalid_and_legacy_values(client):
    author = login(client, 'lin.an@campus.example')
    base = {'communityId': 'number-theory', 'title': '旧客户端', 'sourceMarkdown': '正文'}
    response = client.post('/api/v1/discussions', headers=author, json={**base, 'intentId': 'legacy-research'})
    assert response.status_code == 200
    assert 'researchContributionKind' not in response.json()
    assert 'researchContributionKind' not in client.get('/api/v1/discussions/102').json()['topic']
    for index, value in enumerate(['', 'proof', 1, False, [], {}]):
        response = client.post('/api/v1/discussions', headers=author,
                               json={**base, 'intentId': f'invalid-research-{index}', 'researchContributionKind': value})
        assert response.status_code == 422


def test_upgrade_keeps_legacy_topic_unclassified(tmp_path):
    path = tmp_path / 'site.sqlite'
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute('DROP TABLE IF EXISTS topic_research_contributions')
        conn.execute("INSERT INTO topics (id, community_id, title, author_id, state, visibility, views_known, version) "
                     "VALUES (42, 'old', '旧主题', 'old-user', 'pending', 'public', 0, 1)")
    init_db(path)
    init_db(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT title FROM topics WHERE id = 42').fetchone() == ('旧主题',)
        assert conn.execute('SELECT * FROM topic_research_contributions').fetchall() == []


def test_website_category_survives_validation_failure(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/communities/number-theory/compose?researchContributionKind=partial_result')
    assert '局部结果' in page.text
    assert 'name="researchContributionKind" value="partial_result"' in page.text
    assert 'action="/communities/number-theory/compose"' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/communities/number-theory/compose?researchContributionKind=partial_result', data={
        'title': '分类测试', 'sourceMarkdown': '', 'writeCsrf': csrf, 'intentId': 'html-research',
        'researchContributionKind': 'partial_result',
    })
    assert response.status_code == 422
    assert '分类测试' in response.text
    assert 'name="researchContributionKind" value="partial_result"' in response.text


def test_capability_and_older_server_template(client):
    assert client.get('/api/v1/capabilities').json()['researchContributionKinds'] == [
        'subquestion', 'partial_result', 'counterexample', 'literature', 'attempt']
    del client.app.state.research_contributions
    page = client.get('/communities/number-theory/compose?researchContributionKind=attempt')
    assert 'name="researchContributionKind"' not in page.text
    assert '研究贡献分类（可选）' not in page.text


def test_classified_submission_keeps_problem_link(client):
    assert client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'},
                       follow_redirects=False).status_code == 303
    page = client.get('/communities/number-theory/compose?problemUid=Q-A&researchContributionKind=subquestion')
    assert 'problemUid=Q-A&amp;researchContributionKind=partial_result' in page.text
    csrf = re.search(r'name="writeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/communities/number-theory/compose', follow_redirects=False, data={
        'title': '与问题关联的子问题', 'problemUid': 'Q-A', 'topicKind': 'discussion',
        'sourceMarkdown': '这是一个待审核的子问题。', 'writeCsrf': csrf, 'intentId': 'research-problem-link',
        'researchContributionKind': 'subquestion',
    })
    assert response.status_code == 303
    author = login(client, 'lin.an@campus.example')
    status = client.get('/api/v1/me/submissions/topic/research-problem-link', headers=author).json()
    assert status['researchContributionKind'] == 'subquestion'
    staff = login(client, 's1@campus.example')
    topic_id = status['topicId']
    assert client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff,
                       json={'action': 'approve', 'reason': '合成审核', 'expectedVersion': 1,
                             'intentId': 'approve-research-problem-link'}).status_code == 200
    assert 'Q-A' in client.get(f'/api/v1/discussions/{topic_id}').json()['problemUids']


def test_classification_survives_return_and_revision(client):
    author = login(client, 'lin.an@campus.example')
    staff = login(client, 's1@campus.example')
    created = client.post('/api/v1/discussions', headers=author, json={
        'communityId': 'number-theory', 'title': '待补充的结果', 'sourceMarkdown': '初稿',
        'researchContributionKind': 'partial_result', 'intentId': 'research-revision-initial',
    }).json()
    topic_id = created['topicId']
    returned = client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'return', 'reason': '补充条件', 'expectedVersion': 1, 'intentId': 'research-revision-return',
    })
    assert returned.status_code == 200
    revised = client.post(f'/api/v1/discussions/{topic_id}/revisions', headers=author, json={
        'sourceMarkdown': '补充条件后的稿件', 'expectedVersion': returned.json()['version'],
        'intentId': 'research-revision-resubmit',
    })
    assert revised.status_code == 200
    item = next(item for item in client.get('/api/v1/me/posts', headers=author).json()['topics']
                if item['topicId'] == topic_id)
    assert item['researchContributionKind'] == 'partial_result'
    assert client.post(f'/api/v1/staff/topics/{topic_id}/decision', headers=staff, json={
        'action': 'approve', 'reason': '公开讨论', 'expectedVersion': revised.json()['version'],
        'intentId': 'research-revision-approve',
    }).status_code == 200
    assert client.get(f'/api/v1/discussions/{topic_id}').json()['topic']['researchContributionKind'] == 'partial_result'


def test_personal_export_includes_only_own_contribution_classification(client):
    author = login(client, 'lin.an@campus.example')
    payload = {'communityId': 'number-theory', 'title': '本人的研究贡献', 'sourceMarkdown': '本人的待审正文',
               'researchContributionKind': 'partial_result', 'intentId': 'research-export-own'}
    own = client.post('/api/v1/discussions', headers=author, json=payload)
    assert own.status_code == 200
    other = login(client, 's1@campus.example')
    other_topic = client.post('/api/v1/discussions', headers=other, json={
        **payload, 'title': '他人的研究贡献', 'sourceMarkdown': '他人的待审正文',
        'researchContributionKind': 'counterexample', 'intentId': 'research-export-other',
    })
    assert other_topic.status_code == 200
    login(client, 'lin.an@campus.example')
    page = client.get('/account/export')
    fields = {key: re.search(fr'name="{key}" value="([^"]+)"', page.text).group(1)
              for key in ('csrf', 'handle')}
    response = client.post('/account/export', data={**fields, 'password': 'fixture-password'})
    assert response.status_code == 200
    own_post = next(post for post in response.json()['scope']['posts'] if post['topic_id'] == own.json()['topicId'])
    assert own_post['research_contribution_kind'] == 'partial_result'
    assert '他人的待审正文' not in response.text
    assert all(post['topic_id'] != other_topic.json()['topicId'] for post in response.json()['scope']['posts'])
