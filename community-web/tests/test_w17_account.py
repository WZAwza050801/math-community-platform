import re

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app

PASSWORD = "fixture-password"


def login(client, email):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_w17_profile_notifications_and_public_view(client):
    author = login(client, "lin.an@campus.example")
    outsider = login(client, "qiao.bei@outside.example")
    updated = client.put(
        "/api/v1/me",
        headers=author,
        json={
            "nickname": "林安公开名",
            "bio": "数论方向的公开简介。",
            "researchAreas": ["数论", "算术几何"],
            "campusBadgeVisible": True,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["campusBadge"] is True
    public = client.get("/api/v1/users/lin-an")
    assert public.status_code == 200
    body = public.json()
    assert body["nickname"] == "林安公开名"
    assert body["bio"] == "数论方向的公开简介。"
    assert body["researchAreas"] == ["数论", "算术几何"]
    assert body["campusBadge"] is True
    assert "netPoints" not in body
    assert "PRIVATE-FIXTURE-ONLY" not in public.text

    quoted = client.post(
        "/api/v1/discussions/102/replies",
        headers=outsider,
        json={
            "sourceMarkdown": "公开质疑：这一步是否还需要紧性假设？",
            "quoteRef": {"topicId": 102, "postNumber": 3, "excerpt": "仍需紧性假设"},
            "intentId": "notify-quote-01",
        },
    )
    assert quoted.status_code == 200, quoted.text
    inbox = client.get("/api/v1/me/notifications", headers=author)
    assert inbox.status_code == 200
    assert inbox.headers["cache-control"] == "private, no-store"
    items = inbox.json()["items"]
    assert items
    notice = next(item for item in items if "引用" in item["body"])
    assert notice["read"] is False
    assert notice["topicId"] == 102
    assert notice["postNumber"] == quoted.json()["postNumber"]
    outsider_inbox = client.get("/api/v1/me/notifications", headers=outsider).json()["items"]
    assert all(item["id"] != notice["id"] for item in outsider_inbox)

    marked = client.post(f"/api/v1/me/notifications/{notice['id']}/read", headers=author)
    assert marked.json() == {"id": notice["id"], "read": True}
    again = client.get("/api/v1/me/notifications", headers=author).json()["items"]
    assert next(item for item in again if item["id"] == notice["id"])["read"] is True

    pending = client.post(
        "/api/v1/discussions",
        headers=author,
        json={
            "communityId": "number-theory",
            "title": "不应出现在公开资料的待审证明",
            "sourceMarkdown": "待审正文。",
            "intentId": "private-pending-01",
        },
    )
    assert pending.status_code == 200
    public_again = client.get("/api/v1/users/lin-an").json()
    assert all(item["title"] != "不应出现在公开资料的待审证明" for item in public_again["contributions"])

    client.post(
        "/login",
        data={"email": "lin.an@campus.example", "password": PASSWORD},
        follow_redirects=False,
    )
    page = client.get("/account/notifications")
    assert page.status_code == 200
    assert "有人引用了你的楼层并提出质疑。" in page.text
    assert "已读" in page.text
    profile_page = client.get("/account/profile")
    assert "资料设置" in profile_page.text
    saved = client.post(
        "/account/profile",
        data={
            "profileCsrf": re.search(r'name="profileCsrf" value="([^"]+)"', profile_page.text).group(1),
            "nickname": "林安页面名",
            "bio": "页面上改过的简介。",
            "researchAreas": "数论",
            "campusBadgeVisible": "on",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert saved.headers["location"] == "/users/lin-an"
    public_html = client.get("/users/lin-an")
    assert "林安页面名" in public_html.text
    assert "页面上改过的简介。" in public_html.text
    assert "校内成员" in public_html.text
    assert "不应出现在公开资料的待审证明" not in public_html.text


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "site.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as test_client:
        yield test_client
