"""W8-12 前半：公开粉丝默认不披露，开启后才在资料页与名单页出现。

覆盖：
- 默认关闭：资料页无粉丝入口，名单页 404，账号页可切换。
- 开启后：资料页出现总数和入口，名单页列出仍公开、未互相屏蔽的账号。
- 关闭立即生效：总数与名单同时消失。
- 对称屏蔽两个方向都过滤；注销账号不出现。
- 匿名/他人不能通过直连名单页拿到未开启者的任何信息。
- 站务身份不绕过披露设置；CSRF 缺失被拒。
"""

import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.db import connect
from site_app.main import create_app

PASSWORD = 'fixture-password'
AUTHOR_EMAIL = 'lin.an@campus.example'   # user-a
FOLLOWER_EMAIL = 'qiao.bei@outside.example'  # user-b
STAFF_EMAIL = 's1@campus.example'        # user-s1


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'followers.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-followers-test-secret')
    with TestClient(create_app()) as instance:
        yield instance


def login_web(client, email):
    response = client.post('/login', data={'email': email, 'password': PASSWORD}, follow_redirects=False)
    assert response.status_code == 303, response.text


def csrf_from_page(client, path='/account/followers'):
    html = client.get(path).text
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, f'{path} 未注入 CSRF'
    return match.group(1)


def follow(db_path, follower_id, target_id, when='2026-12-03T00:00:00Z'):
    with sqlite3.connect(db_path) as db:
        db.execute('INSERT OR IGNORE INTO user_follows (user_id,target_id,created_at) VALUES (?,?,?)',
                   (follower_id, target_id, when))
        db.commit()


def block(db_path, blocker_id, blocked_id):
    with sqlite3.connect(db_path) as db:
        db.execute('INSERT OR IGNORE INTO blocks (blocker_id,blocked_id) VALUES (?,?)', (blocker_id, blocked_id))
        db.commit()


def disclosure(db_path, user_id):
    with connect(db_path) as conn:
        row = conn.execute('SELECT public FROM follower_disclosure WHERE user_id=?', (user_id,)).fetchone()
        return None if row is None else bool(row['public'])


def test_default_is_private_everywhere(client):
    db_path = client.app.state.settings.db_path
    follow(db_path, 'user-b', 'user-a')
    # 匿名：资料页不出现粉丝入口，名单页 404 且不给任何可推断信息。
    page = client.get('/users/lin-an')
    assert page.status_code == 200 and '公开粉丝' not in page.text
    denied = client.get('/users/lin-an/followers')
    assert denied.status_code == 404
    assert 'qiao-bei' not in denied.text and '乔北' not in denied.text
    assert disclosure(db_path, 'user-a') is None
    # 登录后的账号页可进入切换页，默认是「不公开」。
    login_web(client, AUTHOR_EMAIL)
    switcher = client.get('/account/followers')
    assert switcher.status_code == 200
    assert '当前：<strong>不公开</strong>' in switcher.text
    assert '开启公开' in switcher.text


def test_enable_shows_total_and_list_then_disable_removes_both(client):
    db_path = client.app.state.settings.db_path
    follow(db_path, 'user-b', 'user-a', '2026-12-03T01:00:00Z')
    follow(db_path, 'user-e', 'user-a', '2026-12-03T02:00:00Z')
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    response = client.post('/account/followers', data={'csrf': csrf, 'public': '1'}, follow_redirects=False)
    assert response.status_code == 303
    assert disclosure(db_path, 'user-a') is True
    page = client.get('/users/lin-an')
    assert '公开粉丝 2 人' in page.text
    assert '/users/lin-an/followers' in page.text
    listing = client.get('/users/lin-an/followers')
    assert listing.status_code == 200
    assert 'qiao-bei' in listing.text and 'jiang-he' in listing.text
    assert '共 2 人' in listing.text
    # 关闭后立即消失。
    csrf = csrf_from_page(client)
    assert client.post('/account/followers', data={'csrf': csrf, 'public': '0'},
                       follow_redirects=False).status_code == 303
    assert disclosure(db_path, 'user-a') is False
    assert '公开粉丝' not in client.get('/users/lin-an').text
    assert client.get('/users/lin-an/followers').status_code == 404


def test_symmetric_blocks_and_closed_accounts_never_listed(client):
    db_path = client.app.state.settings.db_path
    follow(db_path, 'user-b', 'user-a')
    follow(db_path, 'user-e', 'user-a')
    follow(db_path, 'user-r', 'user-a')
    login_web(client, AUTHOR_EMAIL)
    csrf = csrf_from_page(client)
    client.post('/account/followers', data={'csrf': csrf, 'public': '1'}, follow_redirects=False)
    # 本人屏蔽粉丝（user-a 屏蔽 user-b）、粉丝屏蔽本人（user-e 屏蔽 user-a），两个方向都应过滤。
    block(db_path, 'user-a', 'user-b')
    block(db_path, 'user-e', 'user-a')
    listing = client.get('/users/lin-an/followers').text
    assert 'qiao-bei' not in listing and 'jiang-he' not in listing
    assert 'ruan-dang' in listing
    assert '共 1 人' in listing
    # 注销账号同样不列出。
    with sqlite3.connect(db_path) as db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='user-r'")
        db.commit()
    listing = client.get('/users/lin-an/followers').text
    assert 'ruan-dang' not in listing
    assert '共 0 人' in listing


def test_other_users_and_staff_cannot_bypass_disclosure(client):
    db_path = client.app.state.settings.db_path
    follow(db_path, 'user-b', 'user-a')
    login_web(client, FOLLOWER_EMAIL)
    assert client.get('/users/lin-an/followers').status_code == 404
    assert '公开粉丝' not in client.get('/users/lin-an').text
    login_web(client, STAFF_EMAIL)
    assert client.get('/users/lin-an/followers').status_code == 404
    # 站务自己的切换页只返回站务本人的设置，不存在「代看他人名单」入口。
    staff_page = client.get('/account/followers')
    assert staff_page.status_code == 200
    assert 'qiao-bei' not in staff_page.text


def test_csrf_required_and_cache_private(client):
    login_web(client, AUTHOR_EMAIL)
    page = client.get('/account/followers')
    assert page.headers['cache-control'] == 'private, no-store'
    missing = client.post('/account/followers', data={'public': '1'}, follow_redirects=False)
    assert missing.status_code in {400, 403}
    assert client.get('/account/followers').status_code == 200
    # 未登录访问切换页跳转登录，不写任何数据。
    anonymous = TestClient(client.app)
    redirect = anonymous.get('/account/followers', follow_redirects=False)
    assert redirect.status_code == 303
    assert redirect.headers['location'].startswith('/login')
