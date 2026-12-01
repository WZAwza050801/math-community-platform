import sqlite3
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db = tmp_path / 'long-thread.sqlite'
    script = Path(__file__).parents[1] / 'docs/worklog/l184/make-long-thread.py'
    subprocess.run([sys.executable, str(script), str(db), '--floors', '100'], check=True, capture_output=True)
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(db))
    monkeypatch.setenv('DEMO_FIXTURES', '0')
    monkeypatch.setenv('SESSION_SECRET', 'window-isolated-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def get_window(client, **params):
    response = client.get('/api/v1/discussions/102/post-window', params=params)
    assert response.status_code == 200, response.text
    assert 'no-store' in response.headers['cache-control']
    return response.json()


def numbers(page):
    return [post['postNumber'] for post in page['posts']]


def test_window_first_middle_last_and_gaps_leave_old_api_untouched(client):
    first = get_window(client)
    assert numbers(first) == list(range(1, 11)) + list(range(12, 22))
    assert first['previousHref'] is None and first['nextHref']
    middle = get_window(client, postNumber=60)
    assert 60 in numbers(middle) and 57 not in numbers(middle) and len(middle['posts']) == 20
    assert middle['targetState'] == 'visible' and middle['previousHref'] and middle['nextHref']
    last = get_window(client, postNumber=100)
    assert numbers(last)[-1] == 100 and len(last['posts']) == 20 and last['nextHref'] is None
    old = client.get('/api/v1/discussions/102', params={'postNumber': 57}).json()
    assert len(old['posts']) == 98 and old['targetState'] == 'withdrawn'
    assert all(item['postNumber'] != 57 for item in old['posts'])


def test_floor_share_and_notification_use_window_but_legacy_api_stays_stable(client):
    window = get_window(client, postNumber=70)
    floor = next(post for post in window['posts'] if post['postNumber'] == 70)
    assert floor['publicUrl'].endswith('/discussions/102?postNumber=70#post-70')
    old = client.get('/api/v1/discussions/102').json()
    assert next(post for post in old['posts'] if post['postNumber'] == 70)['publicUrl'].endswith('/discussions/102#post-70')
    page = client.get('/discussions/102?postNumber=70')
    assert 'href="/discussions/102?postNumber=70#post-70">这一楼的链接' in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("INSERT INTO notifications (id,user_id,body,topic_id,post_number,read_at,created_at) VALUES ('l184-link','user-a','测试通知',102,70,NULL,'2026-11-28T00:00:00Z')")
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'})
    notice = client.get('/account/notifications')
    assert 'href="/discussions/102?postNumber=70#post-70">打开第 70 楼' in notice.text
    csrf = re.search(r'name="csrf" value="([^"]+)"', notice.text).group(1)
    opened = client.post('/account/notifications/l184-link/read', data={'csrf': csrf}, follow_redirects=False)
    assert opened.status_code == 303 and opened.headers['location'] == '/discussions/102?postNumber=70#post-70'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=70")
    withdrawn = client.get(opened.headers['location'])
    assert '第 70 楼已经撤下' in withdrawn.text and 'id="post-70"' not in withdrawn.text


@pytest.mark.parametrize('order', ['oldest', 'newest'])
def test_pages_do_not_repeat_or_skip_visible_floors_in_either_order(client, order):
    expected = list(range(1, 101))
    expected.remove(11)
    expected.remove(57)
    if order == 'newest':
        expected.reverse()
    collected, after = [], None
    while True:
        page = get_window(client, order=order, **({'after': after} if after else {}))
        collected.extend(numbers(page))
        if not page['nextHref']:
            break
        after = numbers(page)[-1]
    assert collected == expected
    tail = get_window(client, order=order, before=collected[-1])
    assert numbers(tail) == collected[-21:-1]


def test_unavailable_target_does_not_reveal_content_or_attachments(client):
    for target, state in [(57, 'withdrawn'), (101, 'withdrawn'), (102, 'missing')]:
        page = get_window(client, postNumber=target)
        assert page['targetState'] == state
        assert target not in numbers(page)
        assert '撤回的合成正文不可公开' not in str(page) and '合成待审正文不可公开' not in str(page)
    assert '合成的受限正文' not in str(get_window(client, postNumber=50))


def test_author_filter_and_target_conflict_revert_to_unfiltered_window(client):
    page = get_window(client, author='lin-an')
    assert all(item['author']['handle'] == 'lin-an' for item in page['posts'])
    target = get_window(client, author='lin-an', postNumber=60)
    assert target['filterReset'] is True and target['author'] == 'all' and 60 in numbers(target)
    assert client.get('/api/v1/discussions/102/post-window', params={'author': 'missing-person'}).status_code == 422


def test_visibility_changes_between_page_requests_are_rechecked(client):
    first = get_window(client)
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=22")
    later = get_window(client, after=numbers(first)[-1])
    assert 22 not in numbers(later) and 23 in numbers(later)


def test_window_rechecks_viewer_permissions_after_reply_withdrawal(client):
    token = client.post('/api/v1/auth/login', json={'email': 'lin.an@campus.example', 'password': 'fixture-password'}).json()['token']
    client.cookies.clear()
    headers = {'Authorization': 'Bearer ' + token}
    assert '合成的受限正文' in str(client.get('/api/v1/discussions/102/post-window', params={'postNumber': 50}, headers=headers).json())
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number>1 AND author_id='user-a'")
    locked = client.get('/api/v1/discussions/102/post-window', params={'postNumber': 50}, headers=headers).json()
    assert '合成的受限正文' not in str(locked)


def test_web_window_navigation_and_legacy_hash_compatibility(client):
    first = client.get('/discussions/102', params={'window': 1})
    assert first.status_code == 200 and first.text.count('<section class="floor"') == 20
    assert '下一段' in first.text and '跳到楼层' in first.text
    assert '楼主' in first.text and '<time datetime=' in first.text
    assert 'id="post-1"' in first.text and 'id="post-22"' not in first.text
    target = client.get('/discussions/102', params={'postNumber': 70})
    assert target.status_code == 200 and target.text.count('<section class="floor"') == 20
    assert 'id="post-70"' in target.text and 'id="target-floor"' in target.text
    assert '上一段' in target.text and '下一段' in target.text
    assert 'id="post-1"' not in target.text
    missing = client.get('/discussions/102', params={'postNumber': 57})
    assert '第 57 楼已经撤下' in missing.text and '撤回的合成正文不可公开' not in missing.text
    old = client.get('/discussions/102')
    assert old.text.count('<section class="floor"') == 98 and 'id="post-70"' in old.text
    assert '分段阅读长帖' in old.text and '/discussions/102?window=1' in old.text


def test_web_author_filters_reverse_and_conflicting_target(client):
    first = client.get('/discussions/102', params={'window': 1})
    assert 'name="author"' in first.text and 'name="order"' in first.text
    assert '只看乔北' in first.text
    filtered = client.get('/discussions/102', params={'window': 1, 'author': 'op', 'order': 'newest'})
    assert filtered.status_code == 200 and '只看楼主' in filtered.text
    numbers = [int(value) for value in re.findall(r'<section class="floor" id="post-(\d+)"', filtered.text)]
    assert numbers == sorted(numbers, reverse=True) and 100 not in numbers and 99 in numbers
    assert 'author=op' in filtered.text and 'order=newest' in filtered.text
    conflict = client.get('/discussions/102', params={'window': 1, 'author': 'lin-an', 'postNumber': 60})
    assert '已切换为全部楼层' in conflict.text and 'id="post-60"' in conflict.text


def test_closed_author_has_no_broken_trace_link(client):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-b'")
    page = client.get('/discussions/102', params={'window': 1})
    assert page.status_code == 200 and '只看乔北' not in page.text
    assert client.get('/api/v1/discussions/102/post-window', params={'author': 'qiao-bei'}).status_code == 422


def test_window_like_state_is_private_per_reader_and_rechecked(client):
    guest = client.get('/discussions/102', params={'postNumber': 70}).text
    assert '登录后可以赞同' in guest and 'name="desired"' not in guest
    def login(email):
        result = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'}).json()
        client.cookies.clear()
        return {'Authorization': 'Bearer ' + result['token']}
    author = login('qiao.bei@outside.example')
    other = login('lin.an@campus.example')
    endpoint = '/api/v1/discussions/102/posts/70/like'
    assert client.post(endpoint, headers=other, json={'desired': True}).json()['likeCount'] == 1
    assert client.post(endpoint, headers=other, json={'desired': True}).json()['likeCount'] == 1
    page_a = client.get('/discussions/102', params={'postNumber': 70}, headers=other).text
    page_b = client.get('/discussions/102', params={'postNumber': 70}, headers=author).text
    floor_a = page_a.split('id="post-70"', 1)[1].split('</section>', 1)[0]
    floor_b = page_b.split('id="post-70"', 1)[1].split('</section>', 1)[0]
    assert '你已赞同这一楼' in floor_a and '你尚未赞同这一楼' in floor_b
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=70")
    assert client.post(endpoint, headers=other, json={'desired': True}).status_code == 404
    assert 'id="post-70"' not in client.get('/discussions/102', params={'postNumber': 70}).text


def test_like_form_returns_to_window_containing_the_floor(client):
    client.post('/login', data={'email': 'lin.an@campus.example', 'password': 'fixture-password'}, follow_redirects=False)
    page = client.get('/discussions/102', params={'postNumber': 70})
    token = re.search(r'name="likeCsrf" value="([^"]+)"', page.text).group(1)
    response = client.post('/discussions/102/posts/70/like', data={'likeCsrf': token, 'desired': '1'}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == '/discussions/102?postNumber=70#post-70'


@pytest.mark.parametrize('params', [
    {'after': 5, 'before': 9}, {'postNumber': 5, 'after': 2}, {'after': 0},
    {'limit': 0}, {'limit': 51}, {'order': 'random'}, {'author': '../secret'},
])
def test_invalid_window_request_is_rejected(client, params):
    assert client.get('/api/v1/discussions/102/post-window', params=params).status_code == 422
