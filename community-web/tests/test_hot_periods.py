import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'hot-periods.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'isolated-hot-periods-secret')
    with TestClient(create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for topic_id, title, published, activity in [
                (8001, '三十天样例', '2025-11-23T16:30:00Z', '2026-11-01T08:00:00Z'),
                (8002, '历史日期样例', '2024-11-24T15:59:00Z', '2020-01-01T00:00:00Z'),
                (8003, '今年不应进入历史', '2026-11-24T01:00:00Z', '2026-11-24T01:00:00Z'),
                (8004, '隐藏主题不应显示', '2023-11-24T01:00:00Z', '2026-11-01T01:00:00Z'),
                (8005, '禁入热门主题不应显示', '2022-11-24T01:00:00Z', '2026-11-01T01:00:00Z'),
            ]:
                db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,"
                           "last_public_activity_at,views,views_known,reply_count,like_count,version,exclude_from_hot) "
                           "VALUES (?,'nt',?,'user-a','published',?,?,?,1,1,1,1,1,?)",
                           (topic_id, title, 'private' if topic_id == 8004 else 'public', published, activity,
                            1 if topic_id == 8005 else 0))
            db.execute('UPDATE topics SET reply_count=NULL WHERE id=8002')
        yield instance


def test_hot_period_routes_history_timezone_and_visibility(client):
    week = client.get('/discussions/hot?period=week')
    month = client.get('/discussions/hot?period=month')
    history = client.get('/discussions/hot?period=history')
    assert week.status_code == month.status_code == history.status_code == 200
    assert '三十天样例' not in week.text
    assert '三十天样例' in month.text
    assert '三十天样例' in history.text and '历史日期样例' in history.text
    assert '2025-11-24 00:30（北京时间）' in history.text
    assert '回复数待核对' in history.text and 'None 条回复' not in history.text
    assert '今年不应进入历史' not in history.text
    assert '隐藏主题不应显示' not in month.text + history.text
    assert '禁入热门主题不应显示' not in month.text + history.text
    assert client.get('/discussions/hot?period=invalid').status_code == 422


def test_monthly_ranking_window_boundaries_and_ties():
    from site_app.ranking import ranked_topics
    now = datetime(2026, 11, 24, 8, tzinfo=timezone.utc)
    def item(topic_id, activity, views=0):
        return SimpleNamespace(id=topic_id, public_and_approved=True, last_public_activity=activity,
                               views=views, replies=0, likes=0)
    boundary = datetime(2026, 10, 25, 8, tzinfo=timezone.utc)
    outside = datetime(2026, 10, 25, 7, 59, 59, tzinfo=timezone.utc)
    assert ranked_topics([item(2, boundary), item(1, boundary), item(3, outside), item(4, now, None)], now, days=30) == [1, 2]


def test_history_uses_beijing_day_at_utc_boundary(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-11-23T16:00:00Z' WHERE key='stats_as_of'")
    page = client.get('/discussions/hot?period=history')
    assert page.status_code == 200
    assert '三十天样例' in page.text and '历史日期样例' in page.text


def test_hot_empty_outage_and_legacy_topic_route(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value='2026-07-01T08:00:00Z' WHERE key='stats_as_of'")
    page = client.get('/discussions/hot?period=history')
    assert page.status_code == 200 and '这个范围暂无公开讨论' in page.text
    down = client.get('/discussions/hot?period=week', headers={'X-Demo-Forum': 'down'})
    assert down.status_code == 200 and '热帖暂时不能核对' in down.text
    assert client.get('/discussions/102').status_code == 200
