import re

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.main import create_app

TOPIC = 102            # 合成主题，作者 user-a / lin-an
OTHER_TOPIC = 103      # 同一作者的另一公开主题，用于校验失败用例
AUTHOR_EMAIL = 'lin.an@campus.example'
READER_EMAIL = 'qiao.bei@outside.example'
PASSWORD = 'fixture-password'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'topic-polls.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-topic-polls-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login_web(client, email):
    response = client.post('/login', data={'email': email, 'password': PASSWORD}, follow_redirects=False)
    assert response.status_code == 303, response.text
    return csrf_from_page(client)


def csrf_from_page(client, topic=TOPIC):
    html = client.get(f'/discussions/{topic}').text
    match = re.search(r'name="pollCsrf" value="([^"]+)"', html)
    if match is None:  # 截止后隐藏投票表单，改从赞同表单取同一会话 CSRF
        match = re.search(r'name="likeCsrf" value="([^"]+)"', html)
    assert match, '讨论页未注入投票 CSRF'
    return match.group(1)


def create_poll(client, csrf, *, question='这个证明的关键一步是否清楚？',
                options=('清楚', '需要补充细节'), days='', topic=TOPIC):
    data = {'pollCsrf': csrf, 'pollQuestion': question, 'pollDays': days}
    for index in range(6):
        data[f'pollOption{index}'] = options[index] if index < len(options) else ''
    return client.post(f'/discussions/{topic}/poll', data=data, follow_redirects=False)


def vote(client, csrf, option, topic=TOPIC):
    return client.post(f'/discussions/{topic}/poll/vote',
                       data={'pollCsrf': csrf, 'option': str(option)}, follow_redirects=False)


def poll_html(client, topic=TOPIC):
    html = client.get(f'/discussions/{topic}').text
    assert 'id="topic-poll"' in html
    return html.split('id="topic-poll"', 1)[1].split('</section>', 1)[0]


def poll_row(client, topic=TOPIC):
    with connect(client.app.state.settings.db_path) as conn:
        return conn.execute('SELECT * FROM topic_polls WHERE topic_id = ?', (topic,)).fetchone()


def vote_rows(client):
    with connect(client.app.state.settings.db_path) as conn:
        return conn.execute('SELECT * FROM poll_votes ORDER BY voter_id').fetchall()


def test_author_creates_single_poll(client):
    csrf = login_web(client, AUTHOR_EMAIL)
    assert '这个主题还没有投票' in poll_html(client)
    response = create_poll(client, csrf)
    assert response.status_code == 303
    assert response.headers['cache-control'] == 'private, no-store'
    row = poll_row(client)
    assert row['author_id'] == 'user-a'
    assert row['question'] == '这个证明的关键一步是否清楚？'
    assert row['closes_at'] is None
    html = poll_html(client)
    assert '这个证明的关键一步是否清楚？' in html and '清楚' in html and '需要补充细节' in html
    assert '共 0 人投票' in html and '投票后可见分项结果' in html
    assert create_poll(client, csrf).status_code == 409


def test_option_validation_rejects_too_few_and_duplicates(client):
    csrf = login_web(client, AUTHOR_EMAIL)
    too_few = create_poll(client, csrf, options=('只有一个',), topic=OTHER_TOPIC)
    assert too_few.status_code == 422
    duplicate = create_poll(client, csrf, options=('赞成', '赞成'), topic=OTHER_TOPIC)
    assert duplicate.status_code == 422
    assert poll_row(client, OTHER_TOPIC) is None
    with connect(client.app.state.settings.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM topic_polls').fetchone()[0] == 0


def test_non_author_and_unverified_author_cannot_create_poll(client):
    assert client.post(f'/discussions/{TOPIC}/poll',
                       data={'pollCsrf': 'x', 'pollQuestion': 'q'}, follow_redirects=False).status_code == 401
    reader = login_web(client, READER_EMAIL)
    assert create_poll(client, reader).status_code == 404
    assert poll_row(client) is None
    with connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET email_verified = 0 WHERE forum_user_id = 'user-a'")
        conn.commit()
    client.cookies.clear()
    unverified = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, unverified, topic=OTHER_TOPIC).status_code == 403
    assert poll_row(client, OTHER_TOPIC) is None


def test_one_vote_per_account_change_vote_and_deadline(client):
    author = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, author).status_code == 303
    assert '共 0 人投票' in poll_html(client) and '投票后可见分项结果' in poll_html(client)
    client.cookies.clear()
    reader = login_web(client, READER_EMAIL)
    assert vote(client, reader, 0).status_code == 303
    html = poll_html(client)
    assert '你的一票：清楚' in html and '1 票 · 100%' in html
    assert vote(client, reader, 1).status_code == 303
    rows = vote_rows(client)
    assert len(rows) == 1 and rows[0]['option_index'] == 1
    html = poll_html(client)
    assert '你的一票：需要补充细节' in html and '共 1 人投票' in html
    assert vote(client, reader, 9).status_code == 422
    assert vote(client, reader, '').status_code == 422
    with connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE topic_polls SET closes_at = '2000-01-01T00:00:00Z' WHERE topic_id = ?", (TOPIC,))
        conn.commit()
    client.cookies.clear()
    author_again = login_web(client, AUTHOR_EMAIL)
    assert vote(client, author_again, 0).status_code == 409
    html = poll_html(client)
    assert '已截止' in html and '1 票 · 100%' in html


def test_guest_sees_totals_only_and_no_vote_form(client):
    author = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, author).status_code == 303
    client.cookies.clear()
    html = poll_html(client)
    assert '共 0 人投票' in html
    assert '登录后参与投票' in html
    assert 'name="option"' not in html
    assert '1 票' not in html


def test_polls_never_touch_reputation_or_verification_tables(client):
    author = login_web(client, AUTHOR_EMAIL)
    tables = ('decisions', 'ledger', 'reports', 'likes', 'notifications', 'posts', 'topics',
              'post_corrections', 'post_negative_feedback')
    with connect(client.app.state.settings.db_path) as conn:
        before = {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table}')] for table in tables}
    assert create_poll(client, author).status_code == 303
    client.cookies.clear()
    reader = login_web(client, READER_EMAIL)
    assert vote(client, reader, 0).status_code == 303
    with connect(client.app.state.settings.db_path) as conn:
        after = {table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table}')] for table in tables}
    assert before == after
    payload = client.get('/api/v1/discussions/102').json()
    assert all('poll' not in key.lower() for key in payload)
    assert all('poll' not in str(post).lower() for post in payload['posts'])


def test_deadline_is_set_on_creation_and_validated(client):
    csrf = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, csrf, days='3').status_code == 303
    row = poll_row(client)
    assert row['closes_at'] and row['closes_at'].endswith('Z')
    client.cookies.clear()
    csrf = login_web(client, AUTHOR_EMAIL)
    for bad in ('0', '31', '1.5', 'abc', '-1'):
        assert create_poll(client, csrf, days=bad, topic=OTHER_TOPIC).status_code == 422
    assert poll_row(client, OTHER_TOPIC) is None


def test_repeated_vote_attempts_keep_single_row(client):
    from concurrent.futures import ThreadPoolExecutor

    author = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, author).status_code == 303
    client.cookies.clear()
    reader = login_web(client, READER_EMAIL)

    def submit(index):
        return vote(client, reader, index).status_code

    with ThreadPoolExecutor(max_workers=3) as pool:
        statuses = list(pool.map(submit, (0, 1, 0)))
    assert all(status in (303, 409) for status in statuses), statuses
    rows = vote_rows(client)
    assert len(rows) == 1


def test_unverified_user_cannot_vote_even_with_valid_csrf(client):
    author = login_web(client, AUTHOR_EMAIL)
    assert create_poll(client, author).status_code == 303
    client.cookies.clear()
    with connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET email_verified = 0 WHERE forum_user_id = 'user-b'")
        conn.commit()
    login_web(client, READER_EMAIL)
    html = client.get(f'/discussions/{TOPIC}').text
    assert '验证邮箱后可以投票' in html
    assert 'name="option"' not in html
    csrf = re.search(r'name="likeCsrf" value="([^"]+)"', html).group(1)
    assert vote(client, csrf, 0).status_code == 403
    assert vote_rows(client) == []
