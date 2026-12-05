"""L189 W8-04: anonymous identity, real HTML submissions and isolated migrations.

Every database is synthetic and lives under pytest's tmp_path. Public identity is
checked separately from the stored account so masking cannot replace authorship.
"""

import re
import sqlite3
from html import unescape
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient

from site_app.db import init_db
from site_app.main import create_app


AUTHOR = 'lin.an@campus.example'
READER = 'qiao.bei@outside.example'
STAFF = 's1@campus.example'
REAL_NICKNAME = 'W804实名作者甲'
MASKED_AUTHOR = {'handle': 'anonymous', 'nickname': '匿名用户'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'anonymous-w804.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'w804-isolated-synthetic-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            db.execute('UPDATE communities SET topic_premod=0, reply_premod=0')
            db.execute("UPDATE users SET nickname=? WHERE forum_user_id='user-a'", (REAL_NICKNAME,))
        yield instance


def login(client, email=AUTHOR, *, cookie=False):
    result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert result.status_code == 200
    headers = {'Authorization': 'Bearer ' + result.json()['token']}
    if not cookie:
        client.cookies.clear()
    return headers


class _Form(HTMLParser):
    """Collect the actual successful input controls from one rendered form."""

    def __init__(self, html, action):
        super().__init__()
        self.action = action
        self.active = False
        self.found = False
        self.inputs = {}
        self.data = {}
        self.feed(html)
        assert self.found, f'Expected a form targeting {action}'

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form':
            self.active = attrs.get('action') == self.action
            self.found |= self.active
        elif self.active and tag == 'input' and attrs.get('name'):
            self.inputs[attrs['name']] = attrs
            if 'disabled' not in attrs and (attrs.get('type') not in {'checkbox', 'radio'} or 'checked' in attrs):
                self.data[attrs['name']] = attrs.get('value', '')

    def handle_endtag(self, tag):
        if tag == 'form':
            self.active = False


def form_paths(kind):
    target = '/communities/number-theory/compose' if kind == 'topic' else '/discussions/102/reply'
    return target, target


def rendered_form(client, kind):
    page_path, target = form_paths(kind)
    page = client.get(page_path)
    assert page.status_code == 200
    assert page.headers['cache-control'] == 'private, no-store'
    return _Form(page.text, target)


def api_payload(kind, intent, **extra):
    body = {'sourceMarkdown': 'W804合成正文-' + intent, 'intentId': intent}
    if kind == 'topic':
        body.update(communityId='number-theory', title='W804合成主题-' + intent)
    return {**body, **extra}


def api_target(kind):
    return '/api/v1/discussions' if kind == 'topic' else '/api/v1/discussions/102/replies'


def create_post(client, kind='reply', *, headers=None, intent='w804-created-floor', **extra):
    if headers is None:
        headers = login(client)
    response = client.post(api_target(kind), headers=headers, json=api_payload(kind, intent, **extra))
    assert response.status_code == 200, response.text
    return response.json()


def stored_post(client, *, intent=None, topic=None, number=None):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        if intent is not None:
            row = db.execute('SELECT * FROM posts WHERE intent_id=?', (intent,)).fetchone()
        else:
            row = db.execute('SELECT * FROM posts WHERE topic_id=? AND post_number=?', (topic, number)).fetchone()
    assert row is not None
    return dict(row)


def read_post(client, topic, number, *, headers=None, window=False):
    path = f'/api/v1/discussions/{topic}' + ('/post-window' if window else '')
    response = client.get(path, headers=headers or {}, params={'postNumber': number})
    assert response.status_code == 200, response.text
    assert 'no-store' in response.headers['cache-control']
    return next(post for post in response.json()['posts'] if post['postNumber'] == number)


def floor_html(page, number):
    marker = f'<section class="floor" id="post-{number}">'
    assert marker in page.text
    return page.text.split(marker, 1)[1].split('<div class="floor-no">', 1)[0]


@pytest.mark.parametrize('kind', ['topic', 'reply'])
@pytest.mark.parametrize('anonymous', [False, True])
def test_real_html_form_default_and_explicit_anonymous_persist_real_author(client, kind, anonymous):
    login(client, cookie=True)
    form = rendered_form(client, kind)
    checkbox = form.inputs['anonymous']
    assert checkbox['type'] == 'checkbox' and checkbox['value'] == '1'
    assert 'checked' not in checkbox and 'anonymous' not in form.data
    data = {**form.data, 'sourceMarkdown': 'W804真实表单正文', 'title': 'W804真实表单主题'}
    if anonymous:
        data['anonymous'] = checkbox['value']
    response = client.post(form_paths(kind)[1], data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    post = stored_post(client, intent=data['intentId'])
    assert post['author_id'] == 'user-a'
    assert post['anonymous'] == int(anonymous)
    assert post['source_markdown'] == data['sourceMarkdown']
    client.cookies.clear()
    projected = read_post(client, post['topic_id'], post['post_number'])
    assert projected['anonymous'] is anonymous
    assert projected['author'] == (MASKED_AUTHOR if anonymous else {'handle': 'lin-an', 'nickname': REAL_NICKNAME})
    repeated = client.post(form_paths(kind)[1], data=data, headers=login(client), follow_redirects=False)
    assert repeated.status_code == 403  # Old cookie CSRF cannot be replayed as another session.
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE intent_id=?', (data['intentId'],)).fetchone()[0] == 1


@pytest.mark.parametrize('kind', ['topic', 'reply'])
@pytest.mark.parametrize('flag', [None, False, True])
def test_api_default_public_and_explicit_flag_receipt_replay_and_conflict(client, kind, flag):
    headers = login(client)
    extra = {} if flag is None else {'anonymous': flag}
    payload = api_payload(kind, 'w804-api-flag', **extra)
    first = client.post(api_target(kind), headers=headers, json=payload)
    assert first.status_code == 200, first.text
    post = stored_post(client, intent=payload['intentId'])
    assert (post['author_id'], post['anonymous']) == ('user-a', int(flag is True))
    if flag:
        assert first.json()['anonymous'] is True
    repeat = client.post(api_target(kind), headers=headers, json=payload)
    assert repeat.status_code == 200 and repeat.json() == first.json()
    conflict = client.post(api_target(kind), headers=headers, json={**payload, 'anonymous': not bool(flag)})
    assert conflict.status_code == 409 and conflict.json()['error']['code'] == 'intent_conflict'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE intent_id=?', (payload['intentId'],)).fetchone()[0] == 1
    assert stored_post(client, intent=payload['intentId'])['anonymous'] == post['anonymous']


@pytest.mark.parametrize('viewer', [None, AUTHOR, READER, STAFF])
@pytest.mark.parametrize('window', [False, True])
def test_json_and_html_mask_identity_even_for_author_and_staff(client, viewer, window):
    created = create_post(client, 'topic', anonymous=True)
    headers = login(client, viewer) if viewer else {}
    post = read_post(client, created['topicId'], 1, headers=headers, window=window)
    assert post['anonymous'] is True and post['author'] == MASKED_AUTHOR
    assert REAL_NICKNAME not in str(post) and 'user-a' not in str(post) and 'lin-an' not in str(post)
    params = {'postNumber': 1} if window else {}
    page = client.get(f"/discussions/{created['topicId']}", params=params, headers=headers)
    assert page.status_code == 200
    floor = floor_html(page, 1)
    assert '匿名用户' in floor and 'anonymous-badge' in floor
    assert REAL_NICKNAME not in floor and 'lin-an' not in floor and 'user-a' not in floor
    assert '· 楼主' not in floor and '只看' not in floor and '/account/blocks' not in floor
    correct_path = f"/discussions/{created['topicId']}/posts/1/correct"
    assert (correct_path in floor) is (viewer == AUTHOR)
    if viewer:
        assert page.headers['cache-control'] == 'private, no-store'
        assert f'action="/discussions/{created["topicId"]}/report"' in floor


def test_distinct_accounts_get_identical_unlinkable_public_identity(client):
    first = create_post(client, anonymous=True, intent='w804-author-one')
    second = create_post(client, headers=login(client, READER), anonymous=True, intent='w804-author-two')
    assert read_post(client, 102, first['postNumber'])['author'] == MASKED_AUTHOR
    assert read_post(client, 102, second['postNumber'])['author'] == MASKED_AUTHOR
    assert stored_post(client, intent='w804-author-one')['author_id'] == 'user-a'
    assert stored_post(client, intent='w804-author-two')['author_id'] == 'user-b'


def test_quote_reply_form_and_persisted_quote_share_anonymous_identity(client):
    source = create_post(client, 'topic', anonymous=True, intent='w804-quote-source')
    topic = source['topicId']
    login(client, READER, cookie=True)
    target = f'/discussions/{topic}/reply'
    page = client.get(target, params={'postNumber': 1})
    assert page.status_code == 200
    assert '引用 匿名用户' in page.text and 'anonymous-badge' in page.text
    assert REAL_NICKNAME not in page.text and 'lin-an' not in page.text
    form = _Form(page.text, target)
    data = {**form.data, 'sourceMarkdown': 'W804引用匿名首楼', 'anonymous': '1'}
    response = client.post(target, data=data, follow_redirects=False)
    assert response.status_code == 303
    post = stored_post(client, intent=data['intentId'])
    assert (post['author_id'], post['anonymous'], post['quote_topic_id'], post['quote_post_number']) == ('user-b', 1, topic, 1)
    client.cookies.clear()
    projected = read_post(client, topic, post['post_number'])
    quote = projected['quoteRef']
    assert projected['author'] == MASKED_AUTHOR and quote['author'] == MASKED_AUTHOR
    assert quote['excerpt'] == api_payload('topic', 'w804-quote-source')['sourceMarkdown']
    assert quote['state'] == 'visible'
    assert REAL_NICKNAME not in str(projected) and 'lin-an' not in str(projected)
    html = floor_html(client.get(f'/discussions/{topic}'), post['post_number'])
    assert '匿名用户' in html and REAL_NICKNAME not in html
    assert f'/discussions/{topic}?postNumber=1#post-1' in html


def test_cross_topic_quote_and_inline_quote_preview_never_expose_source_account(client):
    source = create_post(client, 'topic', anonymous=True, intent='w804-inline-source')
    topic = source['topicId']
    reader = login(client, READER)
    markdown = f'W804行内引用 :floor[{topic}:1:1]:'
    preview = client.post('/api/v1/content/preview', headers=reader, json={'sourceMarkdown': markdown})
    assert preview.status_code == 200
    assert '匿名用户' in preview.json()['html']
    assert REAL_NICKNAME not in preview.text and 'lin-an' not in preview.text
    created = create_post(client, headers=reader, intent='w804-cross-quote', sourceMarkdown=markdown,
                          quoteRef={'topicId': topic, 'postNumber': 1})
    for window in (False, True):
        post = read_post(client, 102, created['postNumber'], window=window)
        assert post['quoteRef']['author'] == MASKED_AUTHOR
        assert '匿名用户' in str(post['blocks'])
        assert REAL_NICKNAME not in str(post) and 'lin-an' not in str(post)
    html = floor_html(client.get('/discussions/102'), created['postNumber'])
    assert '匿名用户' in html and REAL_NICKNAME not in html and 'lin-an' not in html
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=? AND post_number=1", (topic,))
    withdrawn = read_post(client, 102, created['postNumber'])
    assert withdrawn['quoteRef']['state'] == 'withdrawn'
    assert 'author' not in withdrawn['quoteRef']
    assert '匿名用户' not in str(withdrawn['blocks']) and REAL_NICKNAME not in str(withdrawn)


@pytest.mark.parametrize(('author', 'anonymous_opening'), [('lin-an', True), ('lin-an', False), ('op', False)])
@pytest.mark.parametrize('order', ['oldest', 'newest'])
def test_account_filters_exclude_anonymous_floors(client, author, anonymous_opening, order):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET author_id='user-a' WHERE id=102")
        db.execute("UPDATE posts SET author_id='user-a',state='published',anonymous=CASE WHEN post_number=2 THEN 0 ELSE 1 END WHERE topic_id=102")
        db.execute('UPDATE posts SET anonymous=? WHERE topic_id=102 AND post_number=1', (int(anonymous_opening),))
    params = {'author': author, 'order': order}
    response = client.get('/api/v1/discussions/102/post-window', params=params)
    assert response.status_code == 200
    result = response.json()
    expected = [2] if anonymous_opening else [1, 2]
    assert [post['postNumber'] for post in result['posts']] == (expected if order == 'oldest' else expected[::-1])
    assert all(not post['anonymous'] for post in result['posts'])
    html = client.get('/discussions/102', params=params)
    assert html.status_code == 200 and 'id="post-2"' in html.text
    assert ('id="post-1"' in html.text) is (not anonymous_opening)
    assert 'id="post-3"' not in html.text
    assert client.get('/api/v1/discussions/102/post-window', params={'author': 'anonymous'}).status_code == 422


@pytest.mark.parametrize('author', ['lin-an', 'qiao-bei', 'op'])
def test_anonymous_deep_link_resets_any_account_filter_without_confirming_authorship(client, author):
    created = create_post(client, anonymous=True, intent='w804-deep-link')
    number = created['postNumber']
    params = {'postNumber': number, 'author': author}
    response = client.get('/api/v1/discussions/102/post-window', params=params)
    assert response.status_code == 200
    result = response.json()
    assert result['filterReset'] is True and result['author'] == 'all' and result['targetState'] == 'visible'
    target = next(post for post in result['posts'] if post['postNumber'] == number)
    assert target['author'] == MASKED_AUTHOR
    assert target['publicUrl'] == f'http://testserver/discussions/102?postNumber={number}#post-{number}'
    html = client.get('/discussions/102', params=params)
    floor = floor_html(html, number)
    assert '匿名用户' in floor and REAL_NICKNAME not in floor and 'lin-an' not in floor
    assert f'/discussions/102?postNumber={number}#post-{number}' in floor


def test_anonymous_opening_suppresses_op_badge_on_same_authors_public_reply(client):
    opening = create_post(client, 'topic', anonymous=True, intent='w804-op-opening')
    topic = opening['topicId']
    public = client.post(f'/api/v1/discussions/{topic}/replies', headers=login(client),
                         json=api_payload('reply', 'w804-op-public-reply'))
    assert public.status_code == 200
    page = client.get(f'/discussions/{topic}?window=1')
    assert '· 楼主' not in floor_html(page, 1)
    reply_floor = floor_html(page, public.json()['postNumber'])
    assert REAL_NICKNAME in reply_floor and '· 楼主' not in reply_floor


def test_html_profile_contributions_exclude_anonymous_topics_and_replies(client):
    hidden_topic = create_post(client, 'topic', anonymous=True, intent='w804-profile-hidden-topic')
    visible_topic = create_post(client, 'topic', intent='w804-profile-public-topic')
    hidden_reply = create_post(client, anonymous=True, intent='w804-profile-hidden-reply')
    visible_reply = create_post(client, intent='w804-profile-public-reply')
    response = client.get('/users/lin-an')
    assert response.status_code == 200 and 'no-store' in response.headers['cache-control']
    assert f"/discussions/{hidden_topic['topicId']}?" not in response.text
    assert f"/discussions/102?postNumber={hidden_reply['postNumber']}#" not in response.text
    assert f"/discussions/{visible_topic['topicId']}?postNumber=1#post-1" in response.text
    assert f"/discussions/102?postNumber={visible_reply['postNumber']}#" in response.text


def test_api_profile_contributions_do_not_link_anonymous_topic_to_real_account(client):
    anonymous = create_post(client, 'topic', anonymous=True, intent='w804-profile-api-anonymous')
    public = create_post(client, 'topic', intent='w804-profile-api-public')
    response = client.get('/api/v1/users/lin-an')
    assert response.status_code == 200
    ids = {item['topicId'] for item in response.json()['contributions']}
    assert public['topicId'] in ids
    assert anonymous['topicId'] not in ids
    assert api_payload('topic', 'w804-profile-api-anonymous')['title'] not in response.text


@pytest.mark.parametrize('viewer', [None, AUTHOR, READER, 'e@campus.example'])
def test_trace_page_denies_every_non_staff_viewer(client, viewer):
    created = create_post(client, anonymous=True)
    headers = login(client, viewer) if viewer else {}
    response = client.get('/staff/discussions/102', headers=headers)
    assert response.status_code in (401, 403)
    assert 'data-anonymous-trace=' not in response.text and REAL_NICKNAME not in response.text
    assert stored_post(client, topic=102, number=created['postNumber'])['author_id'] == 'user-a'


def test_staff_trace_retains_real_identity_including_withdrawn_floors_and_is_private(client):
    created = create_post(client, anonymous=True)
    number = created['postNumber']
    staff = login(client, STAFF)
    for state in ('published', 'withdrawn'):
        with sqlite3.connect(client.app.state.settings.db_path) as db:
            db.execute('UPDATE posts SET state=? WHERE topic_id=102 AND post_number=?', (state, number))
        response = client.get('/staff/discussions/102', headers=staff)
        assert response.status_code == 200
        assert response.headers['cache-control'] == 'private, no-store'
        trace = response.text.split(f'data-anonymous-trace="{number}"', 1)[1].split('</section>', 1)[0]
        assert '@lin-an' in trace and REAL_NICKNAME in trace
        assert '匿名' in response.text
    client.cookies.clear()
    assert client.get('/staff/discussions/102').status_code in (401, 403)


def test_staff_anonymous_trace_paginates_past_two_hundred_without_duplicates_or_omissions(client):
    opening = create_post(client, 'topic', anonymous=True, intent='w804-trace-many')
    topic = opening['topicId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.executemany(
            'INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version,anonymous) '
            'VALUES (?,?,?,?,?,?,1,1)',
            [(topic, number, 'user-a' if number % 2 else 'user-b', f'W804追溯合成{number}',
              'withdrawn' if number % 3 == 0 else 'pending' if number % 3 == 1 else 'published',
              '2026-12-03T00:00:00Z') for number in range(2, 207)],
        )
    staff = login(client, STAFF)
    first = client.get(f'/staff/discussions/{topic}', headers=staff)
    assert first.status_code == 200 and first.headers['cache-control'] == 'private, no-store'
    first_numbers = [int(value) for value in re.findall(r'data-anonymous-trace="(\d+)"', first.text)]
    assert first_numbers == list(range(1, 201))
    links = re.findall(r'href="([^"]*anonymousAfter=[^"]+)"', first.text)
    assert len(links) == 1
    next_href = unescape(links[0])
    assert f'/staff/discussions/{topic}?' in next_href and 'anonymousAfter=200' in next_href
    assert client.get(next_href, headers=login(client, READER)).status_code == 403
    second = client.get(next_href, headers=staff)
    assert second.status_code == 200 and second.headers['cache-control'] == 'private, no-store'
    second_numbers = [int(value) for value in re.findall(r'data-anonymous-trace="(\d+)"', second.text)]
    assert second_numbers == list(range(201, 207))
    assert set(first_numbers).isdisjoint(second_numbers)
    assert not re.search(r'href="[^"]*anonymousAfter=', second.text)
    assert '@lin-an' in second.text and '@qiao-bei' in second.text
    for number in second_numbers:
        entry = second.text.split(f'data-anonymous-trace="{number}"', 1)[1].split('</section>', 1)[0]
        assert f'第 {number} 楼' in entry and ('@lin-an' if number % 2 else '@qiao-bei') in entry


@pytest.mark.parametrize('cursor', ['-1', 'not-a-number', str(2**63)])
def test_staff_anonymous_trace_rejects_invalid_cursor(client, cursor):
    response = client.get('/staff/discussions/102', params={'anonymousAfter': cursor}, headers=login(client, STAFF))
    assert response.status_code == 422
    assert 'data-anonymous-trace=' not in response.text


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_pending_anonymous_queue_labels_real_author_and_approval_preserves_mask(client, kind):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('UPDATE communities SET topic_premod=1,reply_premod=1')
    author = login(client)
    pending = create_post(client, kind, headers=author, anonymous=True, intent='w804-pending-' + kind)
    assert pending['state'] == 'pending'
    topic = pending['topicId']
    number = pending['postNumber']
    post = stored_post(client, intent='w804-pending-' + kind)
    assert (post['author_id'], post['anonymous']) == ('user-a', 1)
    queue_path = '/staff/topics' if kind == 'topic' else '/staff/replies'
    assert client.get(queue_path, headers=author).status_code == 403
    client.cookies.clear()
    if kind == 'topic':
        assert client.get(f'/api/v1/discussions/{topic}').status_code == 404
    else:
        public = client.get(f'/api/v1/discussions/{topic}')
        assert public.status_code == 200
        assert all(item['postNumber'] != number for item in public.json()['posts'])
    staff = login(client, STAFF)
    queue = client.get(queue_path, headers=staff)
    assert queue.status_code == 200 and queue.headers['cache-control'] == 'private, no-store'
    source = api_payload(kind, 'w804-pending-' + kind)['sourceMarkdown']
    entry = next(section for section in queue.text.split('<section') if source in section)
    assert REAL_NICKNAME in entry and '匿名' in entry
    if kind == 'topic':
        path = f'/api/v1/staff/topics/{topic}/decision'
        decision = {'action': 'approve', 'expectedVersion': 1, 'intentId': 'w804-review-topic', 'reason': '合成审核通过'}
    else:
        path = f'/api/v1/staff/discussions/{topic}/posts/{number}/approve'
        decision = {'expectedPostVersion': 1, 'intentId': 'w804-review-reply', 'reason': '合成审核通过'}
    assert client.post(path, headers=author, json=decision).status_code == 403
    approved = client.post(path, headers=staff, json=decision)
    assert approved.status_code == 200 and approved.json()['state'] == 'published'
    assert client.post(path, headers=staff, json=decision).json() == approved.json()
    projected = read_post(client, topic, number)
    assert projected['anonymous'] is True and projected['author'] == MASKED_AUTHOR
    assert stored_post(client, topic=topic, number=number)['author_id'] == 'user-a'


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_html_csrf_rejects_missing_and_changed_session_preserves_anonymous_draft_then_replays_once(client, kind):
    login(client, cookie=True)
    form = rendered_form(client, kind)
    payload = {**form.data, 'anonymous': '1', 'title': 'W804换号草稿', 'sourceMarkdown': 'W804保留草稿 <匿名>'}
    target = form_paths(kind)[1]
    missing = client.post(target, data={key: value for key, value in payload.items() if key != 'writeCsrf'})
    assert missing.status_code == 403
    assert 'W804保留草稿 &lt;匿名&gt;' in missing.text
    assert 'checked' in _Form(missing.text, target).inputs['anonymous']
    login(client, READER, cookie=True)
    denied = client.post(target, data=payload)
    assert denied.status_code == 403 and 'W804保留草稿 &lt;匿名&gt;' in denied.text
    assert denied.headers['cache-control'] == 'private, no-store'
    returned = _Form(denied.text, target)
    assert 'checked' in returned.inputs['anonymous']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE intent_id=?', (payload['intentId'],)).fetchone()[0] == 0
    payload['writeCsrf'] = returned.data['writeCsrf']
    first = client.post(target, data=payload, follow_redirects=False)
    repeat = client.post(target, data=payload, follow_redirects=False)
    assert first.status_code == repeat.status_code == 303
    assert first.headers['location'] == repeat.headers['location']
    post = stored_post(client, intent=payload['intentId'])
    assert (post['author_id'], post['anonymous']) == ('user-b', 1)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE intent_id=?', (payload['intentId'],)).fetchone()[0] == 1


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_api_cookie_requires_csrf_for_anonymous_writes_and_bearer_replays_same_receipt(client, kind):
    bearer = login(client, cookie=True)
    csrf = rendered_form(client, kind).data['writeCsrf']
    payload = api_payload(kind, 'w804-cookie-write', anonymous=True)
    target = api_target(kind)
    assert client.post(target, json=payload).status_code == 403
    assert client.post(target, json=payload, headers={'X-CSRF-Token': 'invalid'}).status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute('SELECT COUNT(*) FROM posts WHERE intent_id=?', (payload['intentId'],)).fetchone()[0] == 0
    accepted = client.post(target, json=payload, headers={'X-CSRF-Token': csrf})
    assert accepted.status_code == 200 and accepted.json()['anonymous'] is True
    client.cookies.clear()
    replay = client.post(target, json=payload, headers=bearer)
    assert replay.status_code == 200 and replay.json() == accepted.json()
    post = stored_post(client, intent=payload['intentId'])
    assert (post['author_id'], post['anonymous']) == ('user-a', 1)


@pytest.mark.parametrize('kind', ['topic', 'reply'])
def test_anonymous_flag_does_not_bypass_email_verification(client, kind):
    response = client.post(api_target(kind), headers=login(client, 'wei.wei@campus.example'),
                           json=api_payload(kind, 'w804-unverified', anonymous=True))
    assert response.status_code == 403
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM posts WHERE intent_id='w804-unverified'").fetchone()[0] == 0


def test_only_real_author_can_correct_anonymous_floor_and_correction_keeps_anonymity(client):
    created = create_post(client, anonymous=True)
    number = created['postNumber']
    target = f'/api/v1/discussions/102/posts/{number}/corrections'
    payload = {'sourceMarkdown': 'W804匿名更正正文', 'reason': '补充合成假设', 'expectedVersion': 1,
               'intentId': 'w804-anonymous-correction'}
    assert client.post(target, headers=login(client, READER), json=payload).status_code == 404
    assert client.get(f'/discussions/102/posts/{number}/correct', headers=login(client, READER)).status_code == 404
    accepted = client.post(target, headers=login(client), json=payload)
    assert accepted.status_code == 200 and accepted.json()['state'] == 'published'
    post = stored_post(client, topic=102, number=number)
    assert (post['author_id'], post['anonymous'], post['version']) == ('user-a', 1, 2)
    public = read_post(client, 102, number)
    assert public['author'] == MASKED_AUTHOR and public['sourceMarkdown'] == payload['sourceMarkdown']


@pytest.mark.parametrize('order', ['oldest', 'newest'])
def test_op_filter_falls_back_to_all_when_opening_is_anonymous(client, order):
    opening = create_post(client, 'topic', anonymous=True, intent='w804-hidden-op')
    topic = opening['topicId']
    for email, intent in [(AUTHOR, 'w804-op-own-public'), (READER, 'w804-op-other-public')]:
        response = client.post(f'/api/v1/discussions/{topic}/replies', headers=login(client, email),
                               json=api_payload('reply', intent))
        assert response.status_code == 200
    filtered = client.get(f'/api/v1/discussions/{topic}/post-window', params={'author': 'op', 'order': order})
    unfiltered = client.get(f'/api/v1/discussions/{topic}/post-window', params={'author': 'all', 'order': order})
    assert filtered.status_code == unfiltered.status_code == 200
    result = filtered.json()
    assert result['author'] == 'all' and result['filterReset'] is True
    assert result['posts'] == unfiltered.json()['posts']
    assert len(result['posts']) == 3
    assert next(post for post in result['posts'] if post['postNumber'] == 1)['author'] == MASKED_AUTHOR
    page = client.get(f'/discussions/{topic}', params={'author': 'op', 'order': order})
    assert page.status_code == 200
    assert all(f'id="post-{number}"' in page.text for number in (1, 2, 3))
    assert '<option value="op"' not in page.text
    assert '· 楼主' not in page.text


@pytest.mark.parametrize('surface', ['community', 'saved', 'following-community', 'following-saved', 'feed'])
def test_blocking_candidate_account_does_not_remove_anonymous_topics_from_lists(client, surface):
    anonymous = create_post(client, 'topic', anonymous=True, intent='w804-list-anonymous')
    public = create_post(client, 'topic', intent='w804-list-public')
    reader = login(client, READER)
    assert client.get('/api/v1/me/bookmark-groups', headers=reader).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT OR IGNORE INTO community_follows VALUES ('user-b','nt','2026-12-01')")
        for topic in (anonymous['topicId'], public['topicId']):
            db.execute("INSERT INTO topic_bookmarks VALUES ('user-b',?,'default','2026-12-01')", (topic,))
    paths = {
        'community': ('/communities/number-theory', {'sort': 'new'}),
        'saved': ('/api/v1/me/bookmarks', {}),
        'following-community': ('/api/v1/me/following-feed', {'scope': 'community'}),
        'following-saved': ('/api/v1/me/following-feed', {'scope': 'saved'}),
        'feed': ('/api/v1/me/feed', {}),
    }
    path, params = paths[surface]

    def listing():
        response = client.get(path, params=params, headers=reader)
        assert response.status_code == 200, response.text
        if surface == 'community':
            return {int(value) for value in re.findall(r'data-topic-id="(\d+)"', response.text)}
        assert response.headers['cache-control'] == 'private, no-store'
        return {item['id'] for item in response.json()['items']}

    before = listing()
    assert anonymous['topicId'] in before and public['topicId'] in before
    assert client.put('/api/v1/me/blocks/lin-an', headers=reader).status_code == 200
    after = listing()
    assert anonymous['topicId'] in after
    if surface in {'community', 'saved'}:
        assert after == before  # These lists intentionally do not apply account blocks.
    else:
        assert public['topicId'] not in after  # Control: ordinary account blocking still works.
    assert client.delete('/api/v1/me/blocks/lin-an', headers=reader).status_code == 200
    assert listing() == before


def test_followed_author_feed_excludes_anonymous_topics_before_and_after_blocking(client):
    anonymous = create_post(client, 'topic', anonymous=True, intent='w804-follow-anonymous')
    public = create_post(client, 'topic', intent='w804-follow-public')
    reader = login(client, READER)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT OR IGNORE INTO user_follows VALUES ('user-b','user-a','2026-12-01')")
    for blocked in (False, True, False):
        action = client.put if blocked else client.delete
        assert action('/api/v1/me/blocks/lin-an', headers=reader).status_code == 200
        response = client.get('/api/v1/me/following-feed', params={'scope': 'author'}, headers=reader)
        assert response.status_code == 200
        ids = {item['id'] for item in response.json()['items']}
        assert anonymous['topicId'] not in ids
        assert (public['topicId'] in ids) is (not blocked)
        page = client.get('/account/following', params={'scope': 'author'}, headers=reader)
        assert page.status_code == 200
        assert api_payload('topic', 'w804-follow-anonymous')['title'] not in page.text


@pytest.mark.parametrize('notice_kind', ['reply', 'mention'])
@pytest.mark.parametrize('block_direction', ['recipient', 'sender'])
def test_anonymous_notification_delivery_and_visibility_ignore_candidate_account_blocks(client, notice_kind, block_direction):
    sender = login(client)
    reader = login(client, READER)
    topic = 102
    if notice_kind == 'reply':
        opening = create_post(client, 'topic', headers=reader, intent='w804-notification-recipient')
        topic = opening['topicId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute('DELETE FROM notifications')
    path = f'/api/v1/discussions/{topic}/replies'
    receipts = []
    for blocked in (False, True):
        if blocked:
            blocker = reader if block_direction == 'recipient' else sender
            handle = 'lin-an' if block_direction == 'recipient' else 'qiao-bei'
            assert client.put('/api/v1/me/blocks/' + handle, headers=blocker).status_code == 200
        payload = api_payload('reply', f'w804-notice-{notice_kind}-{int(blocked)}', anonymous=True,
                              sourceMarkdown='W804匿名通知 @qiao-bei' if notice_kind == 'mention' else 'W804匿名回复通知')
        sent = client.post(path, headers=sender, json=payload)
        assert sent.status_code == 200 and sent.json()['state'] == 'published'
        receipts.append(sent.json())
        notices = client.get('/api/v1/me/notifications', headers=reader)
        assert notices.status_code == 200 and notices.headers['cache-control'] == 'private, no-store'
        relevant = [item for item in notices.json()['items'] if item['topicId'] == topic
                    and item['postNumber'] in {receipt['postNumber'] for receipt in receipts}]
        assert len(relevant) == len(receipts)
        assert REAL_NICKNAME not in str(relevant) and 'lin-an' not in str(relevant)
        assert all(set(item) == {'id', 'body', 'topicId', 'postNumber', 'read'} for item in relevant)
    page = client.get('/account/notifications', headers=reader)
    assert page.status_code == 200 and REAL_NICKNAME not in page.text and 'lin-an' not in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        for receipt in receipts:
            rows = db.execute('SELECT kind FROM notifications WHERE user_id=? AND topic_id=? AND post_number=?',
                              ('user-b', topic, receipt['postNumber'])).fetchall()
            assert rows == [(notice_kind,)]


def test_existing_anonymous_flags_survive_repeated_schema_initialization(client):
    created = create_post(client, anonymous=True, intent='w804-preserve-migration')
    before = stored_post(client, intent='w804-preserve-migration')
    init_db(client.app.state.settings.db_path)
    init_db(client.app.state.settings.db_path)
    assert stored_post(client, intent='w804-preserve-migration') == before
    assert read_post(client, 102, created['postNumber'])['author'] == MASKED_AUTHOR


def test_legacy_database_migration_defaults_all_old_floors_public_and_is_idempotent(client):
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        before = db.execute('SELECT id,author_id,source_markdown FROM posts ORDER BY id').fetchall()
        db.execute('ALTER TABLE posts DROP COLUMN anonymous')
    init_db(path)
    init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,author_id,source_markdown FROM posts ORDER BY id').fetchall() == before
        assert db.execute('SELECT COUNT(*) FROM posts WHERE anonymous!=0 OR anonymous IS NULL').fetchone()[0] == 0
        column = next(row for row in db.execute('PRAGMA table_info(posts)') if row[1] == 'anonymous')
        assert column[2:5] == ('INTEGER', 1, '0')
    public = read_post(client, 102, 1)
    assert public['anonymous'] is False and public['author']['handle'] != 'anonymous'


@pytest.mark.parametrize('declaration', ['TEXT NOT NULL DEFAULT 0', 'INTEGER DEFAULT 0', 'INTEGER NOT NULL DEFAULT 1'])
def test_incompatible_anonymous_column_aborts_migration_without_touching_authorship(client, declaration):
    path = client.app.state.settings.db_path
    with sqlite3.connect(path) as db:
        before = db.execute('SELECT id,author_id,source_markdown FROM posts ORDER BY id').fetchall()
        db.execute('ALTER TABLE posts DROP COLUMN anonymous')
        db.execute(f'ALTER TABLE posts ADD COLUMN anonymous {declaration}')
    with pytest.raises(RuntimeError, match='匿名字段.*迁移已回滚'):
        init_db(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT id,author_id,source_markdown FROM posts ORDER BY id').fetchall() == before
        column = next(row for row in db.execute('PRAGMA table_info(posts)') if row[1] == 'anonymous')
        assert column[2] == declaration.split()[0]
