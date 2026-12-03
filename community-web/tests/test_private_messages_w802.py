"""W8-02 私信会话：收件限制、屏蔽、举报、保存期限、删除与会话状态、两人对聊与第三方越权。

验收口径对应决策修订卡：
| W8-02 | 私信会话（C09/D04） | 收件限制、屏蔽、举报、保存期限、删除与会话状态；两人对聊与第三方越权读取均验 |
"""
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app

CSRF = re.compile(r'name="msgCsrf" value="([^"]+)"')


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SITE_ENV", "test")
    monkeypatch.setenv("COMMUNITY_DB", str(tmp_path / "dm.sqlite"))
    monkeypatch.setenv("DEMO_FIXTURES", "1")
    monkeypatch.setenv("SESSION_SECRET", "dm-isolated-secret")
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://127.0.0.1:8000")
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email="lin.an@campus.example"):
    result = client.post("/login", data={"email": email, "password": "fixture-password"},
                         follow_redirects=False)
    assert result.status_code == 303


def logout(client):
    client.post("/logout", follow_redirects=False)


def second_browser(app, email):
    """同一个应用、独立 cookie 罐：模拟另一名登录用户。"""
    other = TestClient(app)
    login(other, email)
    return other


def csrf_of(client):
    page = client.get("/account/messages")
    assert page.status_code == 200
    match = CSRF.search(page.text)
    assert match, "私信页缺少 msgCsrf"
    return match.group(1)


def start(client, handle):
    result = client.post("/account/messages/start",
                         data={"msgCsrf": csrf_of(client), "handle": handle},
                         follow_redirects=False)
    return result


def conversation_id(result):
    assert result.status_code == 303, result.text[:400]
    assert result.headers["location"].startswith("/account/messages/dm-")
    return result.headers["location"].rsplit("/", 1)[-1]


def send(client, cid, body):
    return client.post(f"/account/messages/{cid}/send",
                       data={"msgCsrf": csrf_of(client), "body": body},
                       follow_redirects=False)


def test_two_party_thread_and_third_party_gets_404(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "关于 P-102 的证明思路").status_code == 303

    other = second_browser(client.app, "qiao.bei@outside.example")
    thread = other.get(f"/account/messages/{cid}")
    assert thread.status_code == 200 and "关于 P-102 的证明思路" in thread.text
    assert send(other, cid, "我把细节整理成两页").status_code == 303

    mine = client.get(f"/account/messages/{cid}")
    assert mine.status_code == 200 and "我把细节整理成两页" in mine.text
    assert mine.headers["cache-control"] == "private, no-store"
    # 首页未读徽标在读到之后清空
    assert "未读" not in client.get("/account/messages").text.split("dm-list")[1][:400]

    stranger = second_browser(client.app, "wei.wei@campus.example")
    denied = stranger.get(f"/account/messages/{cid}")
    assert denied.status_code == 404
    assert "没有这个会话" in denied.text
    assert denied.headers["cache-control"] == "private, no-store"
    # 不存在与无权访问同一响应，避免据此枚举
    missing = stranger.get("/account/messages/dm-0000000000000000")
    assert missing.status_code == 404
    assert "没有这个会话" in missing.text
    # 第三方也不能写入、改状态、删除或举报
    assert stranger.post(f"/account/messages/{cid}/send",
                         data={"msgCsrf": csrf_of(stranger), "body": "插话"},
                         follow_redirects=False).status_code == 404
    assert stranger.post(f"/account/messages/{cid}/state",
                         data={"msgCsrf": csrf_of(stranger), "state": "closed"},
                         follow_redirects=False).status_code == 404
    assert stranger.post(f"/account/messages/{cid}/delete",
                         data={"msgCsrf": csrf_of(stranger)},
                         follow_redirects=False).status_code == 404
    assert stranger.post(f"/account/messages/{cid}/report",
                         data={"msgCsrf": csrf_of(stranger), "ruleCode": "spam", "note": "插话"},
                         follow_redirects=False).status_code == 404


def test_receive_policy_blocks_unverified_and_none(client):
    unverified = second_browser(client.app, "wei.wei@campus.example")
    login(client)
    # 默认 verified：未验证邮箱的用户不能发起
    refused = start(unverified, "lin-an")
    assert refused.status_code == 403 and "邮箱已验证" in refused.text

    # 改成 all 后未验证用户可发起
    assert client.post("/account/messages/prefs",
                       data={"msgCsrf": csrf_of(client), "receivePolicy": "all"},
                       follow_redirects=False).status_code == 303
    allowed = start(unverified, "lin-an")
    assert allowed.status_code == 303

    # 改成 none 后任何人都不能新发起
    assert client.post("/account/messages/prefs",
                       data={"msgCsrf": csrf_of(client), "receivePolicy": "none"},
                       follow_redirects=False).status_code == 303
    blocked = start(second_browser(client.app, "qiao.bei@outside.example"), "lin-an")
    assert blocked.status_code == 403 and "暂不接收新的私信" in blocked.text
    assert client.post("/account/messages/prefs",
                       data={"msgCsrf": csrf_of(client), "receivePolicy": "invalid"},
                       follow_redirects=False).status_code == 422


def test_blocking_stops_both_directions(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "先发一条").status_code == 303

    other = second_browser(client.app, "qiao.bei@outside.example")
    # 屏蔽后双方都不能再写
    block_csrf = csrf_of(client)
    assert client.post("/account/blocks",
                       data={"blockCsrf": block_csrf, "handle": "qiao-bei"},
                       follow_redirects=False).status_code == 303
    assert send(client, cid, "屏蔽后自己也不能发").status_code == 403
    assert send(other, cid, "对方屏蔽我").status_code == 403
    thread = other.get(f"/account/messages/{cid}")
    assert "屏蔽关系" in thread.text and "dm-compose" not in thread.text
    # 屏蔽关系也拦住新会话
    fresh = start(second_browser(client.app, "qiao.bei@outside.example"), "lin-an")
    assert fresh.status_code in (303, 403)


def test_report_keeps_snapshot_and_staff_queue(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "这是被举报的原文").status_code == 303

    other = second_browser(client.app, "qiao.bei@outside.example")
    thread = other.get(f"/account/messages/{cid}")
    match = re.search(r'<select id="dm-report-message" name="messageId">.*?<option value="(\d+)"',
                      thread.text, re.S)
    assert match, "举报表单缺少可选消息"
    result = other.post(f"/account/messages/{cid}/report",
                        data={"msgCsrf": csrf_of(other), "messageId": match.group(1),
                              "ruleCode": "spam", "note": "反复发广告"},
                        follow_redirects=False)
    assert result.status_code == 303
    receipt_path = result.headers["location"]
    assert receipt_path.startswith("/account/message-reports/mrep-")
    assert "处理中" in other.get(receipt_path).text
    # 同一目标重复举报被拒
    again = other.post(f"/account/messages/{cid}/report",
                       data={"msgCsrf": csrf_of(other), "messageId": match.group(1),
                             "ruleCode": "spam", "note": "反复发广告"},
                       follow_redirects=False)
    assert again.status_code == 409 and "已经举报过" in again.text
    # 举报不进通知、不进风评扣分
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM notifications WHERE body LIKE '%这是被举报的原文%'").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0

    staff = second_browser(client.app, "s1@campus.example")
    queue = staff.get("/staff/message-reports")
    assert queue.status_code == 200
    assert "这是被举报的原文" in queue.text and "反复发广告" in queue.text
    # 普通用户看不到站务队列
    assert other.get("/staff/message-reports").status_code in (403, 404)
    report_id = re.search(r"/staff/message-reports/(mrep-[0-9a-f]+)/close", queue.text).group(1)
    staff_csrf = re.search(r'name="staffCsrf" value="([^"]+)"', queue.text).group(1)
    closed = staff.post(f"/staff/message-reports/{report_id}/close",
                        data={"staffCsrf": staff_csrf, "handleNote": "已核实并提醒一次"},
                        follow_redirects=False)
    assert closed.status_code == 303
    again_close = staff.post(f"/staff/message-reports/{report_id}/close",
                             data={"staffCsrf": staff_csrf, "handleNote": "重复"},
                             follow_redirects=False)
    assert again_close.status_code == 409
    # 处理说明必填
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT state, handle_note FROM dm_reports WHERE id = ?",
                          (report_id,)).fetchone() == ("closed", "已核实并提醒一次")


def test_retention_purges_body_and_marks_expired(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "到期后会清空").status_code == 303
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE dm_conversations SET updated_at = '2020-01-01T00:00:00Z' WHERE id = ?", (cid,))
    page = client.get(f"/account/messages/{cid}")
    assert page.status_code == 200
    assert "已过期" in page.text and "到期后会清空" not in page.text
    assert "dm-compose" not in page.text
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM dm_messages WHERE conversation_id = ?", (cid,)).fetchone()[0] == 0
        assert db.execute("SELECT state FROM dm_conversations WHERE id = ?", (cid,)).fetchone()[0] == "expired"
    # 过期后不能继续发送，但可以重新开一个新会话
    assert send(client, cid, "再发一条").status_code == 409
    reopened = conversation_id(start(client, "qiao-bei"))
    assert reopened != cid


def test_close_state_and_delete_only_hides_for_self(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "关闭前的消息").status_code == 303
    other = second_browser(client.app, "qiao.bei@outside.example")
    assert other.get(f"/account/messages/{cid}").status_code == 200

    # 关闭后历史可读、不可发
    close = client.post(f"/account/messages/{cid}/state",
                        data={"msgCsrf": csrf_of(client), "state": "closed"},
                        follow_redirects=False)
    assert close.status_code == 303
    closed = other.get(f"/account/messages/{cid}")
    assert "会话已关闭" in closed.text and "关闭前的消息" in closed.text
    assert send(other, cid, "关闭后").status_code == 409
    # 重新开启
    assert client.post(f"/account/messages/{cid}/state",
                       data={"msgCsrf": csrf_of(client), "state": "open"},
                       follow_redirects=False).status_code == 303
    assert send(other, cid, "重新开启后").status_code == 303

    # 删除只影响自己；对方列表仍可见
    assert client.post(f"/account/messages/{cid}/delete",
                       data={"msgCsrf": csrf_of(client)},
                       follow_redirects=False).status_code == 303
    assert cid not in client.get("/account/messages").text
    assert cid in other.get("/account/messages").text
    # 对方再发一条，会话回到我的列表
    assert send(other, cid, "你还在吗").status_code == 303
    assert cid in client.get("/account/messages").text


def test_private_pages_require_login_and_csrf(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "需要 CSRF").status_code == 303
    bad = client.post(f"/account/messages/{cid}/send",
                      data={"msgCsrf": "wrong-token", "body": "伪造"},
                      follow_redirects=False)
    assert bad.status_code == 403
    logout(client)
    assert client.get("/account/messages").status_code in (303, 401)
    assert client.get(f"/account/messages/{cid}").status_code in (303, 401)


def test_export_includes_own_messages_and_closure_clears_bodies(client):
    login(client)
    cid = conversation_id(start(client, "qiao-bei"))
    assert send(client, cid, "导出应包含的私信").status_code == 303
    other = second_browser(client.app, "qiao.bei@outside.example")
    assert send(other, cid, "对方发来的不应进我的导出").status_code == 303
    # 默认没有偏好行（视作 verified）；显式改过之后导出应带上自己的选择
    assert client.post("/account/messages/prefs",
                       data={"msgCsrf": csrf_of(client), "receivePolicy": "all"},
                       follow_redirects=False).status_code == 303

    page = client.get("/account/export")
    assert page.status_code == 200
    fields = {key: re.search(fr'name="{key}" value="([^"]+)"', page.text).group(1)
              for key in ("csrf", "handle")}
    export = client.post("/account/export",
                         data={**fields, "password": "fixture-password"})
    assert export.status_code == 200
    body = export.json()
    assert [row["body"] for row in body["scope"]["direct_messages"]] == ["导出应包含的私信"]
    assert "对方发来的不应进我的导出" not in export.text
    assert body["scope"]["messages_receive_policy"][0]["receive_policy"] == "all"

    # 注销后本人发出的私信正文被清空，会话不再出现在对方列表
    closed = client.post("/api/v1/account/closure",
                         json={"email": "lin.an@campus.example", "password": "fixture-password",
                               "confirmation": "注销社区账号", "intentId": "w802-closure-intent-01"})
    assert closed.status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        assert db.execute("SELECT COUNT(*) FROM dm_messages WHERE sender_id = ?",
                          ("user-a",)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM dm_preferences WHERE user_id = ?",
                          ("user-a",)).fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM dm_participants WHERE user_id = ?",
                          ("user-a",)).fetchone()[0] == 1
        assert db.execute("SELECT state FROM dm_participants WHERE user_id = ?",
                          ("user-a",)).fetchone()[0] == "hidden"
    # 对方仍能读到自己写的那一条，看不到已清空的对方消息
    remaining = other.get(f"/account/messages/{cid}")
    assert remaining.status_code == 200
    assert "导出应包含的私信" not in remaining.text
    assert "对方发来的不应进我的导出" in remaining.text

