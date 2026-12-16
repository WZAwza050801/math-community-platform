import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'profile-redesign.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'profile-redesign-test-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://testserver')
    with TestClient(create_app()) as test_client:
        yield test_client


def login(client, email):
    response = client.post(
        '/login',
        data={'email': email, 'password': 'fixture-password'},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_profile_page_renders_three_surfaces_with_progressive_filters(client):
    page = client.get('/users/lin-an')
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    html = page.text
    assert 'hx-shell profile-page' in html
    assert 'class="wrap reading profile-shell"' in html
    assert 'class="profile-head"' in html
    assert 'class="profile-main"' in html
    assert 'class="profile-side"' in html
    assert html.count('class="profile-card"') == 3
    # 无 JavaScript 时筛选条隐藏，列表行与类型标签仍完整可读。
    assert 'data-profile-filters hidden' in html
    assert 'data-profile-kind="topic"' in html
    assert 'class="profile-row"' in html
    assert '/static/profile-tabs.js?v=profile-r1' in html
    assert 'user-profile.css' not in html


def test_profile_forms_keep_follow_and_message_contract(client):
    login(client, 'qiao.bei@outside.example')
    html = client.get('/users/lin-an').text
    follow = re.search(
        r'<form class="profile-action-form" action="/users/lin-an/follow" method="post">\s*'
        r'<input type="hidden" name="csrf" value="([^"]+)">\s*'
        r'<input type="hidden" name="action" value="follow">',
        html,
    )
    assert follow, '关注表单字段契约改变'
    assert '>关注用户</button>' in html
    message = re.search(
        r'<form class="profile-action-form" action="/account/messages/start" method="post">\s*'
        r'<input type="hidden" name="msgCsrf" value="([^"]+)">\s*'
        r'<input type="hidden" name="handle" value="lin-an">',
        html,
    )
    assert message, '私信表单字段契约改变'
    assert '>发私信</button>' in html

    followed = client.post(
        '/users/lin-an/follow',
        data={'csrf': follow.group(1), 'action': 'follow'},
        follow_redirects=False,
    )
    assert followed.status_code == 303
    after = client.get('/users/lin-an').text
    assert 'name="action" value="unfollow"' in after
    assert '>取消关注用户</button>' in after


def test_profile_self_view_has_edit_link_and_no_follow_controls(client):
    login(client, 'qiao.bei@outside.example')
    html = client.get('/users/qiao-bei').text
    assert 'href="/account/profile">编辑我的资料</a>' in html
    assert '关注用户' not in html
    assert '/follow"' not in html


def test_profile_empty_state_hides_filters_and_pager(client):
    page = client.get('/users/wei-wei')
    assert page.status_code == 200
    html = page.text
    assert '还没有公开贡献。' in html
    assert 'data-profile-kind=' not in html
    assert 'data-profile-filters hidden' in html
    assert '返回第一页' not in html and '下一页' not in html
    assert '还没有填研究方向。' in html
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE users SET bio='' WHERE handle='wei-wei'")
    assert '暂无公开简介。' in client.get('/users/wei-wei').text
