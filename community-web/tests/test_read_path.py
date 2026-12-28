import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from site_app.config import ConfigError, Settings
from site_app.main import create_app
from site_app.ranking import top_ten


def _topic(topic_id, when, views=0, replies=0, likes=0, public=True):
    class Topic:
        pass

    topic = Topic()
    topic.id = topic_id
    topic.public_and_approved = public
    topic.last_public_activity = when
    topic.views = views
    topic.replies = replies
    topic.likes = likes
    return topic


def test_w13_only_three_and_boundary():
    as_of = datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    common = datetime(2026, 11, 24, 7, tzinfo=timezone.utc)
    edge = datetime(2026, 11, 17, 8, tzinfo=timezone.utc)
    outside = datetime(2026, 11, 17, 7, 59, 59, tzinfo=timezone.utc)
    topics = [
        _topic(101, common, views=99),
        _topic(102, common, replies=9),
        _topic(103, common, likes=9),
        _topic(114, outside, views=1000, replies=1000, likes=1000),
        _topic(113, common, views=10000, replies=10000, likes=10000, public=False),
        _topic(116, common, views=None),
    ]
    assert top_ten(topics, as_of) == [102, 101, 103]
    assert top_ten(topics + [_topic(112, edge)], as_of) == [102, 101, 103, 112]


def test_w02_health_and_home(client):
    assert client.get("/health/live").json() == {"status": "live"}
    page = client.get("/")
    assert page.status_code == 200
    assert "十大热帖" in page.text
    assert "学院简讯" in page.text
    assert '<time class="meta" datetime="2026-11-20T08:00:00Z">2026-11-20</time>' in page.text
    assert "HIDDEN-TITLE-113" not in page.text


def test_w13_home_order_and_outage(client):
    home = client.get("/api/v1/home")
    assert home.status_code == 200
    body = home.json()
    assert [item["id"] for item in body["topTopics"]] == [102, 101, 103, 104, 105, 106, 107, 108, 109, 110]
    assert "PRIVATE-FIXTURE-ONLY" not in home.text
    down = client.get("/api/v1/home", headers={"X-Demo-Forum": "down"})
    assert down.json()["topicsState"] == "unavailable"
    assert down.json()["topTopics"] == []
    assert down.json()["news"]
    assert "紧性假设是否还能省去" not in down.text


def test_w11_floor_formula_and_withdrawn_post(client):
    page = client.get("/discussions/102", params={"postNumber": 3})
    assert page.status_code == 200
    assert 'id="post-3"' in page.text
    assert "a_{20}" in page.text
    assert "$100" in page.text
    assert "FLOOR11-SECRET" not in page.text
    detail = client.get("/api/v1/discussions/102", params={"postNumber": 11}).json()
    assert detail["targetState"] == "withdrawn"
    assert "FLOOR11-SECRET" not in json.dumps(detail, ensure_ascii=False)


def test_w09_problem_alias_and_timeline(client):
    detail = client.get("/api/v1/problems/Q-A").json()
    assert detail["overallStatusLabel"] == "当前状态待核验"
    assert [event["id"] for event in detail["events"]] == ["E1", "E2", "E3"]
    assert detail["events"][0]["occurredOn"] == "2024"
    assert detail["events"][0]["occurredOn"] != "2024-01-01"
    alias = client.get("/api/v1/problems/Q-OLD").json()
    assert alias["problemUid"] == "Q-A"
    assert alias["aliasUsed"] == "Q-OLD"
    page = client.get("/problems/Q-OLD", follow_redirects=False)
    assert page.status_code == 302
    assert page.headers["location"] == "/problems/Q-A"
    missing = client.get("/api/v1/problems/Q-NO-SUCH")
    assert missing.status_code == 404


def test_public_evidence_keeps_scope_verification_source_and_correction(client):
    detail = client.get('/api/v1/problems/Q-A').json()
    assert detail['overallStatus'] == 'pending_verification'
    events = {event['id']: event for event in detail['events']}
    assert events['E1']['typeLabel'] == '作者主张'
    assert events['E1']['scopeLabel'] == '原题总体'
    assert events['E1']['verificationStatusLabel'] == '已提交，待核验'
    assert events['E2']['scopeLabel'] == '特例'
    assert events['E2']['verificationStatusLabel'] == '已接纳'
    assert events['E2']['safeSourceHref'] == '/sources/source-02'
    assert events['E2']['supersededByIds'] == ['E3']
    assert events['E3']['typeLabel'] == '撤回'
    assert events['E3']['supersedesId'] == 'E2'
    html = client.get('/problems/Q-A').text
    assert '当前状态待核验' in html
    assert '特例' in html and '已接纳' in html and '撤回' in html
    assert 'E3' in html and '特例说明' in html
    assert 'href="/sources/source-02?fromProblem=Q-A"' in html

    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE events SET source_href = ? WHERE id = 'E2'", ('javascript:alert(1)',))
        conn.execute("UPDATE sources SET href = ? WHERE id = 'source-01'", ('javascript:alert(2)',))
        conn.commit()
    event = next(item for item in client.get('/api/v1/problems/Q-A').json()['events'] if item['id'] == 'E2')
    assert event['sourceHref'] == 'javascript:alert(1)'
    assert event['safeSourceHref'] is None
    html = client.get('/problems/Q-A').text
    assert 'href="javascript:alert(1)"' not in html
    assert 'href="javascript:alert(2)"' not in html
    assert 'javascript:alert(2)' in html


def test_exported_fixture_includes_each_evidence_source_and_valid_routes(client, tmp_path):
    from site_app.export_contract import export_contract

    target = tmp_path / 'demo.json'
    export_contract(target)
    fixture = json.loads(target.read_text(encoding='utf-8'))
    sources = {source['id']: source for source in fixture['sourceDetails']}
    assert sources['source-01']['problemUid'] == 'Q-A'
    assert sources['source-02']['problemUid'] == 'Q-B'
    assert fixture['routes']['wechat'] == 'pages/discussion/detail?topicId=102&postNumber=3'
    assert fixture['problemQA']['overallStatus'] == 'pending_verification'
    assert 'PRIVATE-FIXTURE-ONLY' not in target.read_text(encoding='utf-8')


def test_public_source_api(client):
    source = client.get("/api/v1/sources/source-01")
    assert source.status_code == 200
    assert source.json()["id"] == "source-01"
    assert source.json()["problemUid"] == "Q-A"
    assert source.json()["href"] == "/sources/source-01"
    assert source.json()["note"] == "来源说明未提供。"
    assert client.get("/api/v1/sources/unknown-source").status_code == 404


def test_search_news_exposes_slug_separately_from_database_id(client):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE news SET slug = ? WHERE id = ?", ('independent-news-slug', 'news-demo-01'))
        conn.commit()
    result = client.get('/api/v1/search', params={'q': '数论'}).json()
    news = next(item for item in result['items'] if item['kind'] == 'news' and item['id'] == 'news-demo-01')
    assert news['slug'] == 'independent-news-slug'
    assert client.get('/api/v1/news/' + news['slug']).status_code == 200


def test_source_navigation_keeps_real_problem_and_visited_floor(client):
    discussion = client.get('/discussions/102', params={'postNumber': 4}).text
    assert 'href="/problems/Q-A?topicId=102&amp;postNumber=4"' in discussion

    problem = client.get('/problems/Q-A', params={'topicId': 102, 'postNumber': 4}).text
    assert 'href="/sources/source-02?fromProblem=Q-A&amp;topicId=102&amp;postNumber=4"' in problem
    assert 'href="/discussions/102?postNumber=4#post-4"' in problem

    source = client.get('/sources/source-02', params={
        'fromProblem': 'Q-A', 'topicId': 102, 'postNumber': 4,
    }).text
    assert 'href="/problems/Q-A?topicId=102&amp;postNumber=4"' in source
    assert '来源关联问题：' in source and 'href="/problems/Q-B"' in source
    assert 'href="/discussions/102?postNumber=4#post-4"' in source
    assert '返回讨论第 4 楼' in source


def test_source_navigation_rejects_unrelated_or_withdrawn_return_targets(client):
    # source-01 has an actual association in the demo, not an intrinsic 102#3 link.
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("DELETE FROM topic_problems WHERE problem_uid = 'Q-A'")
        conn.commit()
    direct = client.get('/sources/source-01').text
    assert '/discussions/102' not in direct
    forged = client.get('/sources/source-02', params={
        'fromProblem': 'Q-A', 'topicId': 102, 'postNumber': 4,
    }).text
    assert '/discussions/102' not in forged
    assert 'href="/problems/Q-A"' in forged  # E2 still cites this source.
    unrelated = client.get('/sources/source-01', params={'fromProblem': 'Q-B'}).text
    assert 'href="/problems/Q-B"' not in unrelated


def test_website_does_not_offer_return_to_withdrawn_floor(client):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE posts SET state = 'withdrawn' WHERE topic_id = 102 AND post_number = 4")
        conn.commit()
    params = {'fromProblem': 'Q-A', 'topicId': 102, 'postNumber': 4}
    source = client.get('/sources/source-02', params=params).text
    assert '返回讨论第 4 楼' not in source
    assert 'href="/problems/Q-A"' in source
    floor = client.get('/discussions/102', params={'postNumber': 4}).text
    assert '已经撤下' in floor


def test_source_detail_preserves_original_address_without_false_synthetic_claim(client):
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE sources SET title = ?, href = ? WHERE id = 'source-02'",
                     ('授权测试来源', 'https://example.test/paper#section-1'))
        conn.commit()
    item = client.get('/api/v1/sources/source-02').json()
    assert item['problemUid'] == 'Q-B'
    assert item['href'] == 'https://example.test/paper#section-1'
    assert item['safeHref'] == item['href']
    assert '合成' not in item['note']
    page = client.get('/sources/source-02').text
    assert 'href="https://example.test/paper#section-1"' in page
    assert 'Q-B' in page

    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE sources SET href = ? WHERE id = 'source-02'", ('javascript:alert(1)',))
        conn.commit()
    item = client.get('/api/v1/sources/source-02').json()
    assert item['href'] == 'javascript:alert(1)'
    assert item['safeHref'] is None
    page = client.get('/sources/source-02').text
    assert 'javascript:alert(1)' in page
    assert 'href="javascript:alert(1)"' not in page


def test_w12_news_paths_and_withdrawn(client):
    page = client.get("/news/news-demo-01")
    assert page.status_code == 200
    assert 'href="/discussions/102#post-3"' in page.text
    assert 'href="/problems/Q-A"' in page.text
    plain = client.get("/news/news-plain")
    assert plain.status_code == 200
    assert "<img" not in plain.text
    hidden = client.get("/news/news-withdrawn")
    assert hidden.status_code == 404
    assert "WITHDRAWN-SECRET-TITLE" not in hidden.text
    draft = client.get("/api/v1/news/news-draft")
    assert draft.status_code == 404


def test_w10_empty_community_and_sort(client):
    empty = client.get("/communities/empty-seminar")
    assert "还没有公开主题" in empty.text
    assert 'href="/communities"' in empty.text
    assert client.get("/api/v1/communities/staff-room").status_code == 404
    newest = [item["id"] for item in client.get("/api/v1/discussions", params={"sort": "new", "limit": 20}).json()["items"]]
    active = [item["id"] for item in client.get("/api/v1/discussions", params={"sort": "activity", "limit": 20}).json()["items"]]
    assert newest[0] == 102
    assert active[0] == 101
    assert newest != active


def test_w14_search_and_cursor(client):
    short = client.get("/api/v1/search", params={"q": "数论"}).json()
    assert short["items"]
    homology = client.get("/api/v1/search", params={"q": "同调群"}).json()
    assert any("同调群" in item["title"] for item in homology["items"])
    wide = client.get("/api/v1/search", params={"q": "Ｎｕｍｂｅｒ"}).json()
    assert any(item["title"] == "Number Theory Bulletin" for item in wide["items"])
    exact = client.get("/api/v1/search", params={"q": "Q-A"}).json()
    assert exact["items"][0]["kind"] == "problem"
    assert exact["items"][0]["id"] == "Q-A"
    blank = client.get("/api/v1/search", params={"q": " "})
    assert blank.status_code == 422
    page = client.get("/search", params={"q": ""})
    assert "请输入关键词" in page.text
    first = client.get("/api/v1/discussions", params={"sort": "new", "limit": 5}).json()
    second = client.get("/api/v1/discussions", params={"sort": "new", "limit": 5, "cursor": first["nextCursor"]}).json()
    assert {item["id"] for item in first["items"]}.isdisjoint({item["id"] for item in second["items"]})
    stale = client.get("/api/v1/discussions", params={"sort": "activity", "limit": 5, "cursor": first["nextCursor"]})
    assert stale.status_code == 409


def test_search_cursor_skips_news_withdrawn_after_snapshot(client):
    first = client.get('/api/v1/search', params={'q': '数论', 'limit': 1}).json()
    assert first['items'][0]['kind'] == 'problem'
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE news SET state = 'withdrawn' WHERE id = 'news-demo-01'")
        conn.commit()
    second = client.get('/api/v1/search', params={'q': '数论', 'limit': 1, 'cursor': first['nextCursor']}).json()
    assert second['items'] == []
    assert second['nextCursor']
    third = client.get('/api/v1/search', params={'q': '数论', 'limit': 1, 'cursor': second['nextCursor']}).json()
    assert third['items'][0]['kind'] == 'discussion'


@pytest.mark.parametrize('missing', ['', None])
def test_news_with_missing_source_disappears_from_all_public_views_and_can_return(client, missing):
    login = client.post('/api/v1/auth/login', json={'email': 'e@campus.example', 'password': 'fixture-password'}).json()
    headers = {'Authorization': 'Bearer ' + login['token']}
    first = client.get('/api/v1/search', params={'q': '数论', 'limit': 1}).json()
    assert first['items'][0]['kind'] == 'problem' and first['nextCursor']
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        version = conn.execute("SELECT version FROM news WHERE id = 'news-demo-01'").fetchone()[0]
    payload = {'expectedVersion': version, 'title': '来源缺失专用标题', 'summary': '私有化测试摘要',
               'body': '隔离测试正文', 'sourceName': missing, 'sourceUrl': '/sources/source-01'}
    saved = client.post('/api/v1/staff/news/news-demo-01', headers=headers, json=payload)
    assert saved.status_code == 200
    assert client.get('/api/v1/news/news-demo-01').status_code == 404
    assert 'news-demo-01' not in [item['id'] for item in client.get('/api/v1/home').json()['news']]
    assert '来源缺失专用标题' not in client.get('/').text
    assert 'news-demo-01' not in [item['id'] for item in client.get('/api/v1/news').json()['items']]
    stale = client.get('/api/v1/search', params={'q': '数论', 'limit': 1, 'cursor': first['nextCursor']}).json()
    assert stale['items'] == [] and stale['nextCursor']
    assert not any(item['id'] == 'news-demo-01' for item in client.get('/api/v1/search', params={'q': '来源缺失专用标题'}).json()['items'])
    restored = client.post('/api/v1/staff/news/news-demo-01', headers=headers, json={
        **payload, 'expectedVersion': saved.json()['version'], 'title': '恢复来源专用标题', 'sourceName': '合成来源'})
    assert restored.status_code == 200
    assert client.get('/api/v1/news/news-demo-01').status_code == 200
    assert any(item['id'] == 'news-demo-01' for item in client.get('/api/v1/search', params={'q': '恢复来源专用标题'}).json()['items'])


def test_news_search_rechecks_sources_when_index_is_stale(client):
    first = client.get('/api/v1/search', params={'q': '数论', 'limit': 1}).json()
    with sqlite3.connect(client.app.state.settings.db_path) as conn:
        conn.execute("UPDATE news SET source_url = '' WHERE id = 'news-demo-01'")
    second = client.get('/api/v1/search', params={'q': '数论', 'limit': 1, 'cursor': first['nextCursor']}).json()
    assert second['items'] == [] and second['nextCursor']


def test_w03_seed_is_stable(tmp_path, monkeypatch):
    payloads = []
    for name in ("one", "two"):
        monkeypatch.setenv("SITE_ENV", "test")
        monkeypatch.setenv("DEMO_FIXTURES", "1")
        monkeypatch.setenv("SESSION_SECRET", "test-secret")
        monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
        monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / f"{name}.sqlite"))
        with TestClient(create_app()) as local:
            payloads.append(local.get("/api/v1/home").json())
    assert payloads[0] == payloads[1]


def test_w02_production_refuses_demo(monkeypatch, tmp_path):
    monkeypatch.setenv("SITE_ENV", "production")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "prod.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "p" * 32)
    with pytest.raises(ConfigError):
        Settings.from_env().check()
    monkeypatch.setenv("DEMO_FIXTURES", "0")
    monkeypatch.setenv("SESSION_SECRET", "short")
    with pytest.raises(ConfigError):
        Settings.from_env().check()


def test_read_pages_share_navigation_and_keep_evidence_links(client):
    for url in (
        "/discussions?view=card", "/communities", "/communities/number-theory",
        "/problems", "/problems/Q-A", "/search?q=Q-A", "/news", "/news/news-demo-01",
        "/sources/source-01?fromProblem=Q-A",
    ):
        page = client.get(url)
        assert page.status_code == 200, url
        assert 'class="hx-shell read-page ' in page.text, url
        assert 'redesign.css?v=read-r1' in page.text, url
        assert '<h1' in page.text and '<main id="content"' in page.text, url
    assert 'href="/problems/Q-A"' in page.text
    assert 'href="/communities/number-theory/compose"' in client.get("/communities/number-theory").text


def test_w07_public_export_has_no_canonical_ids():
    path = Path(__file__).resolve().parents[1] / "fixtures" / "sample_public_export_v0.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 20
    assert all("canonical_uid" not in row for row in rows)
    required = {
        "card_uid",
        "statement",
        "journal",
        "pub_year",
        "arxiv_id",
        "source_url",
        "msc_primary",
        "msc_secondary_json",
        "paper_time_status",
        "status_display",
        "label",
    }
    assert all(required <= set(row) for row in rows)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "site.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as test_client:
        yield test_client
