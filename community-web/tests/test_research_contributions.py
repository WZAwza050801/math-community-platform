import base64
import html
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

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


CONTRIBUTION_KINDS = ['subquestion', 'partial_result', 'counterexample', 'literature', 'attempt']


@pytest.fixture
def filtered_client(client):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        for community_id, visibility in [('filter-other', 'public'), ('filter-private', 'private')]:
            conn.execute("""INSERT INTO communities
                (id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod)
                VALUES (?,?,'合成筛选','合成筛选','合成专题',999,?,0,0)""",
                (community_id, community_id, visibility))

        def add(topic_id, contribution, topic_kind='proof_attempt', state='published', visibility='public', community='nt'):
            conn.execute("""INSERT INTO topics
                (id,community_id,title,author_id,state,visibility,published_at,last_public_activity_at,
                 views,views_known,reply_count,like_count,version,topic_kind)
                SELECT ?,?,?,author_id,?,?, '2026-11-30T00:00:00Z', '2026-11-30T00:00:00Z',
                 0,1,0,0,1,? FROM topics WHERE id=102""",
                (topic_id, community, f'合成筛选主题 {topic_id}', state, visibility, topic_kind))
            conn.execute('INSERT INTO topic_research_contributions (topic_id,kind) VALUES (?,?)',
                         (topic_id, contribution))

        for index, contribution in enumerate(CONTRIBUTION_KINDS):
            start = 6000 + index * 10
            for offset, topic_kind in enumerate(['discussion', 'proof_attempt', 'new_question', None]):
                add(start + offset, contribution, topic_kind)
            for offset, state in enumerate(['pending', 'returned', 'withdrawn'], 4):
                add(start + offset, contribution, state=state)
            add(start + 7, contribution, visibility='private')
            add(start + 8, contribution, community='filter-other')
            add(start + 9, contribution, community='filter-private')
        # One matching pin and 46 ordinary matches, plus the small matrix above.
        for topic_id in range(7000, 7047):
            add(topic_id, 'attempt')
        conn.execute('UPDATE communities SET pinned_topic_ids=? WHERE id=?',
                     (json.dumps([7000, 7000, 6001, 6000, 6048, 6049, 6044, 6045, 6046, 6047, 9999]), 'nt'))
    return client


def rendered_topic_ids(text):
    return [int(value) for value in re.findall(r'data-topic-id="(\d+)"', text)]


def community_next(text):
    match = re.search(r'href="([^"]+)"[^>]*data-community-next', text)
    return html.unescape(match.group(1)) if match else None


@pytest.mark.parametrize('contribution', CONTRIBUTION_KINDS)
def test_community_filters_all_five_contributions_and_public_boundaries(filtered_client, contribution):
    client = filtered_client
    params = {'researchContributionKind': contribution, 'sort': 'new', 'limit': 50}
    response = client.get('/api/v1/communities/number-theory', params=params)
    assert response.status_code == 200
    listing = response.json()
    expected = {6000 + CONTRIBUTION_KINDS.index(contribution) * 10 + i for i in range(4)}
    if contribution == 'attempt':
        expected.update(range(7000, 7047))
    items = listing['pinned'] + listing['items']
    assert {item['id'] for item in items} == expected
    assert all(item['researchContributionKind'] == contribution for item in items)
    assert listing['matchedTopicCount'] == len(expected)
    assert listing['topicCount'] > listing['matchedTopicCount']
    for topic_kind, offset in [('discussion', 0), ('proof_attempt', 1), ('new_question', 2), ('unlabeled', 3)]:
        params['kind'] = topic_kind
        filtered = client.get('/api/v1/communities/number-theory', params=params).json()
        wanted = {6000 + CONTRIBUTION_KINDS.index(contribution) * 10 + offset}
        if contribution == 'attempt' and topic_kind == 'proof_attempt':
            wanted.update(range(7000, 7047))
        assert {item['id'] for item in filtered['pinned'] + filtered['items']} == wanted
        assert filtered['matchedTopicCount'] == len(wanted)
        page = client.get('/communities/number-theory', params=params)
        assert page.status_code == 200
        assert set(rendered_topic_ids(page.text)) <= wanted
        assert re.search(fr'<option value="{contribution}"\s+selected', page.text)
        assert f'当前条件命中 {len(wanted)}' in page.text
    assert client.get('/api/v1/communities/filter-private', params=params).status_code == 404
    assert client.get('/communities/filter-private', params=params).status_code == 404


@pytest.mark.parametrize('path', ['/api/v1/communities/number-theory', '/communities/number-theory'])
@pytest.mark.parametrize('value', ['', 'proof', 'null', 'ALL', 'attempt ', '0'])
def test_community_rejects_explicit_invalid_contribution(client, path, value):
    response = client.get(path, params={'researchContributionKind': value})
    assert response.status_code == 422
    if path.startswith('/api/'):
        assert response.json()['error']['code'] == 'invalid_field'
    else:
        assert '研究贡献筛选无效' in response.text


def test_community_default_all_and_legacy_snapshot_compatibility(filtered_client):
    client = filtered_client
    path = '/api/v1/communities/number-theory'
    params = {'sort': 'new', 'limit': 2}
    default = client.get(path, params=params).json()
    explicit = client.get(path, params={**params, 'kind': 'all', 'researchContributionKind': 'all'}).json()
    assert default == explicit
    assert default['topicCount'] == default['matchedTopicCount']
    token = json.loads(base64.urlsafe_b64decode(default['nextCursor']))
    assert token['signature'] == 'community:number-theory:new'
    assert client.get(path, params={**params, 'researchContributionKind': 'all', 'cursor': default['nextCursor']}).status_code == 200
    kind_only = client.get(path, params={**params, 'kind': 'discussion'}).json()
    assert json.loads(base64.urlsafe_b64decode(kind_only['nextCursor']))['signature'] == 'community:number-theory:new:kind:discussion'
    assert all(item['topicKind'] == 'discussion' for item in kind_only['pinned'] + kind_only['items'])
    page = client.get('/communities/number-theory', params={'researchContributionKind': 'all'}).text
    assert 'name="researchContributionKind"' in page
    assert re.search(r'<option value="all"\s+selected>全部贡献', page)


def test_community_filtered_pagination_deduplicates_pins_before_slicing(filtered_client):
    client = filtered_client
    params = {'sort': 'new', 'kind': 'proof_attempt', 'researchContributionKind': 'attempt'}
    expected = {6041, *range(7000, 7047)}
    api_ids = []
    cursor = None
    page_sizes = []
    while True:
        response = client.get('/api/v1/communities/number-theory', params={**params, **({'cursor': cursor} if cursor else {})})
        assert response.status_code == 200
        listing = response.json()
        assert [item['id'] for item in listing['pinned']] == [7000]
        assert listing['matchedTopicCount'] == 48
        page_sizes.append(len(listing['items']))
        api_ids.extend(item['id'] for item in listing['items'])
        cursor = listing['nextCursor']
        if not cursor:
            break
    assert page_sizes == [20, 20, 7]
    assert len(api_ids) == len(set(api_ids)) == 47
    assert set(api_ids) | {7000} == expected and 7000 not in api_ids
    page = client.get('/communities/number-theory', params=params)
    html_ids = rendered_topic_ids(page.text)
    assert len(html_ids) == 21 and html_ids[0] == 7000
    while link := community_next(page.text):
        query = parse_qs(urlsplit(link).query)
        assert query['kind'] == ['proof_attempt'] and query['researchContributionKind'] == ['attempt']
        page = client.get(link)
        html_ids.extend(rendered_topic_ids(page.text))
    assert set(html_ids) == expected and len(html_ids) == 48
    assert '没有更多了' in page.text


def test_community_cursor_isolated_by_both_filters_sort_and_community(filtered_client):
    client = filtered_client
    path = '/api/v1/communities/number-theory'
    params = {'sort': 'new', 'kind': 'proof_attempt', 'researchContributionKind': 'attempt'}
    cursor = client.get(path, params=params).json()['nextCursor']
    assert cursor
    for changes in [{'researchContributionKind': 'subquestion'}, {'researchContributionKind': 'all'},
                    {'kind': 'discussion'}, {'kind': 'all'}, {'sort': 'activity'}]:
        response = client.get(path, params={**params, **changes, 'cursor': cursor})
        assert response.status_code == 409 and response.json()['error']['code'] == 'snapshot_expired'
    assert client.get('/api/v1/communities/filter-other', params={**params, 'cursor': cursor}).status_code == 409
    for legacy_params in [{'sort': 'new'}, {'sort': 'new', 'kind': 'proof_attempt'}]:
        legacy = client.get(path, params=legacy_params).json()['nextCursor']
        assert client.get(path, params={**params, 'cursor': legacy}).status_code == 409
    assert client.get(path, params={**params, 'cursor': cursor}).status_code == 200


def test_community_withdrawn_snapshot_segment_can_continue(filtered_client):
    client = filtered_client
    params = {'sort': 'new', 'kind': 'proof_attempt', 'researchContributionKind': 'attempt'}
    first = client.get('/communities/number-theory', params=params)
    link = community_next(first.text)
    second_ids = rendered_topic_ids(client.get(link).text)
    assert len(second_ids) == 20
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.executemany("UPDATE topics SET state='withdrawn' WHERE id=?", [(topic_id,) for topic_id in second_ids])
    second = client.get(link)
    assert second.status_code == 200 and rendered_topic_ids(second.text) == []
    assert '本段内容已不可见，可以继续查看下一页' in second.text
    third = client.get(community_next(second.text))
    assert third.status_code == 200 and len(rendered_topic_ids(third.text)) == 7
    assert '当前条件命中 28' in third.text
    api = client.get('/api/v1/communities/number-theory', params={**params, 'cursor': parse_qs(urlsplit(link).query)['cursor'][0]}).json()
    assert api['items'] == [] and api['nextCursor'] and api['matchedTopicCount'] == 28


def test_community_links_forms_and_expired_refresh_preserve_both_filters(filtered_client):
    client = filtered_client
    params = {'sort': 'new', 'kind': 'proof_attempt', 'researchContributionKind': 'attempt'}
    first = client.get('/communities/number-theory', params=params)
    next_href = community_next(first.text)
    assert next_href
    second = client.get(next_href)
    sort_links = re.findall(r'<a href="([^"]+)"[^>]*>(?:最新|最近活动)</a>', second.text)
    side_links = re.findall(r'<a class="side" href="([^"]+)"', first.text + second.text)
    assert len(sort_links) == 2 and side_links
    for href in sort_links + side_links:
        query = parse_qs(urlsplit(html.unescape(href)).query)
        assert query['kind'] == ['proof_attempt'] and query['researchContributionKind'] == ['attempt']
        assert 'cursor' not in query
    assert {parse_qs(urlsplit(html.unescape(href)).query)['sort'][0] for href in sort_links} == {'new', 'activity'}
    form = re.search(r'<form method="get" action="/communities/number-theory">(.*?)</form>', second.text, re.S).group(1)
    assert 'name="kind"' in form and 'name="researchContributionKind"' in form
    assert 'name="sort" value="new"' in form and 'name="cursor"' not in form
    assert form.count('<option') == 11
    assert '分类由作者自选，不表示数学审核' in second.text
    for cursor in ['invalid', parse_qs(urlsplit(next_href).query)['cursor'][0]]:
        if cursor != 'invalid':
            with sqlite3.connect(client.app.state.settings.db_path) as conn:
                conn.execute('DELETE FROM list_snapshot')
        expired = client.get('/communities/number-theory', params={**params, 'cursor': cursor})
        assert expired.status_code == 409 and rendered_topic_ids(expired.text) == []
        assert '当前条件命中' not in expired.text
        refresh = html.unescape(re.search(r'href="([^"]+)">刷新列表', expired.text).group(1))
        assert parse_qs(urlsplit(refresh).query) == {key: [value] for key, value in params.items()}
        assert client.get(refresh).status_code == 200


def test_community_empty_combinations_and_unavailable_count(filtered_client):
    client = filtered_client
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE topics SET state='withdrawn' WHERE id=6001")
    params = {'kind': 'proof_attempt', 'researchContributionKind': 'subquestion'}
    listing = client.get('/api/v1/communities/number-theory', params=params).json()
    assert listing['matchedTopicCount'] == 0 and listing['topicCount'] > 0
    assert listing['pinned'] == listing['items'] == []
    page = client.get('/communities/number-theory', params=params)
    assert '当前主题类型与研究贡献组合暂无公开主题' in page.text
    assert '当前条件命中 0' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE topics SET state='withdrawn' WHERE id BETWEEN 6000 AND 6009")
    contribution_empty = client.get('/communities/number-theory', params={'researchContributionKind': 'subquestion'})
    assert '该研究贡献分类暂无公开主题' in contribution_empty.text
    for path in ['/api/v1/communities/number-theory', '/communities/number-theory']:
        unavailable = client.get(path, params=params, headers={'x-demo-forum': 'down'})
        assert unavailable.status_code == 200
        if path.startswith('/api/'):
            assert unavailable.json()['topicsState'] == 'unavailable'
            assert unavailable.json()['matchedTopicCount'] is None
        else:
            assert '讨论暂时不能核对' in unavailable.text
            assert '当前条件命中' not in unavailable.text
            assert '暂无公开主题' not in unavailable.text


def test_community_filter_requires_its_own_template_capability(filtered_client, monkeypatch):
    import site_app.main as main

    client = filtered_client
    assert client.app.state.research_contributions  # Existing save capability cannot enable this picker.
    original = main._page

    def older_process(request, name, context):
        if name == 'community.html':
            for key in ['researchContributionFilterSupported', 'researchContributionKinds',
                        'researchContributionKind', 'newestHref', 'activityHref']:
                context.pop(key, None)
            context['researchContributionSupported'] = True
            context['topicKindSupported'] = True
        return original(request, name, context)

    monkeypatch.setattr(main, '_page', older_process)
    page = client.get('/communities/number-theory', params={'kind': 'proof_attempt'})
    assert page.status_code == 200 and 'name="kind"' in page.text
    assert 'name="researchContributionKind"' not in page.text
    assert '当前条件命中' not in page.text
    assert 'kind=proof_attempt' in page.text
