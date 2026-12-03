"""Scheduled content uses current time even when demo ranking is frozen."""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import site_app.main as main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "content-clock.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "content-clock-test-secret")
    with TestClient(main.create_app()) as instance:
        with sqlite3.connect(instance.app.state.settings.db_path) as db:
            for topic_id in (8101, 8102):
                db.execute(
                    "INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,"
                    "last_public_activity_at,views,views_known,reply_count,like_count,version) "
                    "VALUES (?,'nt',?,'user-a','published','public','2026-11-20T00:00:00Z',"
                    "'2026-11-20T00:00:00Z',1,1,1,1,1)", (topic_id, f"clock-topic-{topic_id}"),
                )
        yield instance


def test_scheduled_content_uses_current_time_and_ranking_stays_fixed(client, monkeypatch):
    clock = {"now": "2026-11-24T23:59:59Z"}
    monkeypatch.setattr(main, "_content_now", lambda: clock["now"])
    login = client.post("/api/v1/auth/login", json={"email": "s1@campus.example", "password": "fixture-password"})
    assert login.status_code == 200
    staff = {"Authorization": "Bearer " + login.json()["token"]}
    window = {"startsAt": "2026-11-25T00:00:00Z", "endsAt": "2026-11-26T00:00:00Z"}
    draft = client.post("/api/v1/staff/notices", headers=staff, json={
        "title": "clock-notice", "body": "notice-body", "intentId": "clock-ho-notice-001", **window,
    })
    assert draft.status_code == 200, draft.text
    publish = client.post(f"/api/v1/staff/notices/{draft.json()['noticeId']}/actions", headers=staff, json={
        "action": "publish", "expectedVersion": draft.json()["version"], "intentId": "clock-ho-publish-001",
    })
    assert publish.status_code == 200, publish.text
    feature = client.post("/api/v1/staff/discussions/8101/actions", headers=staff, json={
        "action": "feature", "reason": "clock-feature-reason", "source": "clock-source", "rank": 1,
        "expectedVersion": 1, "expectedFeatureVersion": 0, "intentId": "clock-ho-feature-001", **window,
    })
    assert feature.status_code == 200, feature.text

    def recommendation_has_reason():
        return any("clock-feature-reason" in client.get(
            f"/discussions/8102?recommendSeed={seed}").text for seed in range(20))

    before = client.get("/").text
    assert "clock-notice" not in before and "clock-feature-reason" not in before
    assert not recommendation_has_reason()
    clock["now"] = window["startsAt"]
    active = client.get("/").text
    assert "clock-notice" in active and "clock-feature-reason" in active
    assert recommendation_has_reason()
    assert client.get("/api/v1/home").json()["statsAsOf"] == "2026-11-24T08:00:00Z"
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE meta SET value=? WHERE key='stats_as_of'", (window["startsAt"],))
    clock["now"] = window["endsAt"]
    expired = client.get("/").text
    assert "clock-notice" not in expired and "clock-feature-reason" not in expired
    assert not recommendation_has_reason()
    clock["now"] = window["startsAt"]
    withdrawn = client.post(f"/api/v1/staff/notices/{draft.json()['noticeId']}/actions", headers=staff, json={
        "action": "withdraw", "expectedVersion": publish.json()["version"], "intentId": "clock-ho-withdraw-001",
    })
    assert withdrawn.status_code == 200
    assert "clock-notice" not in client.get("/").text
    unfeature = client.post("/api/v1/staff/discussions/8101/actions", headers=staff, json={
        "action": "unfeature", "reason": "", "expectedVersion": feature.json()["version"],
        "expectedFeatureVersion": feature.json()["featureVersion"], "intentId": "clock-ho-unfeature-001",
    })
    assert unfeature.status_code == 200
    assert "clock-feature-reason" not in client.get("/").text
    assert not recommendation_has_reason()


def test_notice_uses_system_clock_with_fixed_stats(client):
    before = datetime.now(timezone.utc)
    stamp = main._content_now()
    after = datetime.now(timezone.utc)
    assert before.replace(microsecond=0) <= datetime.fromisoformat(stamp.replace("Z", "+00:00")) <= after
    login = client.post("/api/v1/auth/login", json={"email": "s1@campus.example", "password": "fixture-password"})
    assert login.status_code == 200
    staff = {"Authorization": "Bearer " + login.json()["token"]}
    utc = lambda value: value.strftime("%Y-%m-%dT%H:%M:%SZ")
    draft = client.post("/api/v1/staff/notices", headers=staff, json={
        "title": "clock-system-notice", "body": "system-clock",
        "startsAt": utc(before - timedelta(minutes=2)), "endsAt": utc(before + timedelta(minutes=2)),
        "intentId": "clock-ho-system-create-001",
    })
    assert draft.status_code == 200, draft.text
    published = client.post(f"/api/v1/staff/notices/{draft.json()['noticeId']}/actions", headers=staff, json={
        "action": "publish", "expectedVersion": draft.json()["version"], "intentId": "clock-ho-system-publish-001",
    })
    assert published.status_code == 200, published.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        published_at = db.execute("SELECT published_at FROM site_notices WHERE id=?",
                                  (draft.json()["noticeId"],)).fetchone()[0]
    assert before.replace(microsecond=0) <= datetime.fromisoformat(published_at.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    assert "clock-system-notice" in client.get("/").text
