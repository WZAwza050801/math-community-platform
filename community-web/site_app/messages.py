"""私信会话（W8-02）：两人对聊、收件限制、屏蔽、举报、保存期限与会话状态。

私信只允许两名参与者读写，正文不进入公开搜索、首页推荐或通知正文。
保存期限自最后一条消息起算，到期后自动清空正文并把会话标记为「已过期」；
举报只保留被举报内容的快照供站务处理，不进入风评扣分，也不公开发布人名单。
"""

from __future__ import annotations

import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from site_app.errors import ApiError
from site_app.writes import (_body, _check_staff_csrf, _db, _html, _now, _private_error,
                             _require_role, _require_user, _run, _user_by_handle)

SCHEMA = """
CREATE TABLE IF NOT EXISTS dm_preferences (
  user_id TEXT PRIMARY KEY,
  receive_policy TEXT NOT NULL DEFAULT 'verified',
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dm_conversations (
  id TEXT PRIMARY KEY,
  pair_key TEXT NOT NULL,
  state TEXT NOT NULL,
  retention_days INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS dm_conversations_live_pair
ON dm_conversations (pair_key) WHERE state <> 'expired';

CREATE TABLE IF NOT EXISTS dm_participants (
  conversation_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  state TEXT NOT NULL,
  last_read_message_id INTEGER NOT NULL DEFAULT 0,
  joined_at TEXT NOT NULL,
  PRIMARY KEY (conversation_id, user_id)
);

CREATE INDEX IF NOT EXISTS dm_participants_user ON dm_participants (user_id, state);

CREATE TABLE IF NOT EXISTS dm_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id TEXT NOT NULL,
  sender_id TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS dm_messages_conversation ON dm_messages (conversation_id, id);

CREATE TABLE IF NOT EXISTS dm_reports (
  id TEXT PRIMARY KEY,
  reporter_id TEXT NOT NULL,
  conversation_id TEXT NOT NULL,
  message_id INTEGER,
  message_snapshot TEXT NOT NULL,
  rule_code TEXT NOT NULL,
  note TEXT NOT NULL,
  state TEXT NOT NULL,
  version INTEGER NOT NULL,
  intent_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  handled_by TEXT,
  handled_at TEXT,
  handle_note TEXT
);

CREATE INDEX IF NOT EXISTS dm_reports_state ON dm_reports (state, created_at, id);
"""

STATEMENTS = tuple(statement.strip() for statement in SCHEMA.split(";") if statement.strip())

RETENTION_DAYS = 180
MAX_BODY = 2000
PREVIEW_CHARS = 48
CONVERSATION_ID = re.compile(r"dm-[0-9a-f]{16}")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
POLICIES = {
    "all": "所有登录用户",
    "verified": "仅邮箱已验证用户",
    "friends": "仅好友",
    "none": "不接收新的私信",
}
RULE_CODES = {
    "abuse": "辱骂或人身攻击",
    "spam": "广告或骚扰",
}
STATE_LABELS = {"open": "进行中", "closed": "已关闭", "expired": "已过期"}


def ensure_schema(conn: sqlite3.Connection) -> None:
    # 逐条 execute，避免 executescript 提前提交外层 BEGIN IMMEDIATE 事务。
    for statement in STATEMENTS:
        conn.execute(statement)


def _clean_body(value) -> str:
    text = str(value or "").replace("\r\n", "\n").strip()
    if not text:
        raise ApiError(422, "invalid_field", "私信内容不能为空。")
    if len(text) > MAX_BODY:
        raise ApiError(422, "invalid_field", f"私信内容不能超过 {MAX_BODY} 个字符。")
    if CONTROL.search(text):
        raise ApiError(422, "invalid_field", "私信内容包含不可用字符。")
    return text


def _stamp(value: str) -> str:
    """把 UTC ISO 时间显示为「YYYY-MM-DD HH:MM」，解析失败时原样返回。"""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return str(value or "")


def _preview(body: str) -> str:
    text = " ".join(str(body or "").split())
    return text if len(text) <= PREVIEW_CHARS else text[:PREVIEW_CHARS] + "…"


def receive_policy(conn: sqlite3.Connection, user_id: str) -> str:
    row = conn.execute("SELECT receive_policy FROM dm_preferences WHERE user_id = ?", (user_id,)).fetchone()
    if row is None or row["receive_policy"] not in POLICIES:
        return "verified"
    return row["receive_policy"]


def set_receive_policy(conn: sqlite3.Connection, user, policy: str) -> str:
    if policy not in POLICIES:
        raise ApiError(422, "invalid_field", "请选择有效的收件范围。")
    conn.execute(
        "INSERT INTO dm_preferences (user_id, receive_policy, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET receive_policy = excluded.receive_policy, "
        "updated_at = excluded.updated_at",
        (user["forum_user_id"], policy, _now()),
    )
    return policy


def _blocked(conn: sqlite3.Connection, first: str, second: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM blocks WHERE (blocker_id = ? AND blocked_id = ?) OR (blocker_id = ? AND blocked_id = ?)",
        (first, second, second, first),
    ).fetchone() is not None


def purge_expired(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """按各会话的保存期限清空到期正文；返回本次过期的会话数。"""
    moment = now or datetime.now(timezone.utc)
    rows = conn.execute(
        "SELECT id, retention_days, updated_at FROM dm_conversations WHERE state <> 'expired'"
    ).fetchall()
    expired = 0
    for row in rows:
        try:
            days = max(1, int(row["retention_days"]))
        except (TypeError, ValueError):
            days = RETENTION_DAYS
        cutoff = (moment - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if str(row["updated_at"]) >= cutoff:
            continue
        conn.execute("DELETE FROM dm_messages WHERE conversation_id = ?", (row["id"],))
        conn.execute("UPDATE dm_participants SET last_read_message_id = 0 WHERE conversation_id = ?", (row["id"],))
        conn.execute("UPDATE dm_conversations SET state = 'expired' WHERE id = ?", (row["id"],))
        expired += 1
    return expired


def _membership(conn: sqlite3.Connection, user, conversation_id: str):
    if not CONVERSATION_ID.fullmatch(str(conversation_id or "")):
        raise ApiError(404, "not_found", "没有这个会话。")
    row = conn.execute(
        "SELECT p.state AS participant_state, p.last_read_message_id, p.joined_at, "
        "c.id, c.state AS conversation_state, c.retention_days, c.created_at, c.updated_at "
        "FROM dm_participants p JOIN dm_conversations c ON c.id = p.conversation_id "
        "WHERE p.conversation_id = ? AND p.user_id = ?",
        (conversation_id, user["forum_user_id"]),
    ).fetchone()
    if row is None:
        # 非参与者与不存在的会话返回同样的 404，避免泄露会话是否存在。
        raise ApiError(404, "not_found", "没有这个会话。")
    return row


def _other_participant(conn: sqlite3.Connection, conversation_id: str, viewer_id: str):
    row = conn.execute(
        "SELECT u.*, p.state AS participant_state, p.last_read_message_id FROM users u "
        "JOIN dm_participants p ON p.user_id = u.forum_user_id "
        "WHERE p.conversation_id = ? AND p.user_id <> ?",
        (conversation_id, viewer_id),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "没有这个会话。")
    return row


def _display_name(row) -> str:
    return "已注销用户" if row["closed"] else row["nickname"]


def friends_only(conn, user_id, peer_id):
    from site_app.campus_friends import friends
    return receive_policy(conn, peer_id) == 'friends' and not friends(conn, user_id, peer_id)


def start_conversation(conn: sqlite3.Connection, user, handle: str) -> str:
    target = _user_by_handle(conn, handle)
    if target["closed"]:
        raise ApiError(404, "not_found", "没有这个用户。")
    if target["forum_user_id"] == user["forum_user_id"]:
        raise ApiError(422, "invalid_field", "不能给自己发私信。")
    if _blocked(conn, user["forum_user_id"], target["forum_user_id"]):
        raise ApiError(403, "forbidden", "你们之间存在屏蔽关系，暂时无法发起私信。")
    policy = receive_policy(conn, target["forum_user_id"])
    if friends_only(conn, user["forum_user_id"], target["forum_user_id"]):
        raise ApiError(403, "dm_refused", "对方仅接收好友私信。")
    if policy == "none":
        raise ApiError(403, "dm_refused", "对方暂不接收新的私信。")
    if policy == "verified" and not user["email_verified"]:
        raise ApiError(403, "email_unverified", "对方只接收邮箱已验证用户发起的私信。")
    pair_key = "|".join(sorted((user["forum_user_id"], target["forum_user_id"])))
    existing = conn.execute(
        "SELECT * FROM dm_conversations WHERE pair_key = ? AND state <> 'expired'", (pair_key,)
    ).fetchone()
    stamp = _now()
    if existing is None:
        conversation_id = "dm-" + secrets.token_hex(8)
        conn.execute(
            "INSERT INTO dm_conversations (id, pair_key, state, retention_days, created_at, updated_at) "
            "VALUES (?, ?, 'open', ?, ?, ?)",
            (conversation_id, pair_key, RETENTION_DAYS, stamp, stamp),
        )
        for participant in (user["forum_user_id"], target["forum_user_id"]):
            conn.execute(
                "INSERT INTO dm_participants (conversation_id, user_id, state, last_read_message_id, joined_at) "
                "VALUES (?, ?, 'active', 0, ?)",
                (conversation_id, participant, stamp),
            )
        return conversation_id
    conversation_id = existing["id"]
    if existing["state"] == "closed":
        conn.execute("UPDATE dm_conversations SET state = 'open' WHERE id = ?", (conversation_id,))
    conn.execute(
        "UPDATE dm_participants SET state = 'active' WHERE conversation_id = ? AND user_id IN (?, ?)",
        (conversation_id, user["forum_user_id"], target["forum_user_id"]),
    )
    return conversation_id


def send_message(conn: sqlite3.Connection, user, conversation_id: str, body) -> int:
    membership = _membership(conn, user, conversation_id)
    if membership["conversation_state"] == "expired":
        raise ApiError(409, "dm_expired", "这个会话已过期，正文已按保存期限清空。")
    if membership["conversation_state"] == "closed":
        raise ApiError(409, "dm_closed", "会话已关闭，请先重新开启再发送。")
    other = _other_participant(conn, conversation_id, user["forum_user_id"])
    if _blocked(conn, user["forum_user_id"], other["forum_user_id"]):
        raise ApiError(403, "forbidden", "你们之间存在屏蔽关系，暂时无法发送私信。")
    if other["closed"] or friends_only(conn, user["forum_user_id"], other["forum_user_id"]):
        raise ApiError(403, "dm_refused", "对方暂不接收你的私信。")
    text = _clean_body(body)
    stamp = _now()
    cursor = conn.execute(
        "INSERT INTO dm_messages (conversation_id, sender_id, body, created_at) VALUES (?, ?, ?, ?)",
        (conversation_id, user["forum_user_id"], text, stamp),
    )
    message_id = int(cursor.lastrowid)
    conn.execute("UPDATE dm_conversations SET updated_at = ? WHERE id = ?", (stamp, conversation_id))
    conn.execute(
        "UPDATE dm_participants SET last_read_message_id = ?, state = 'active' "
        "WHERE conversation_id = ? AND user_id = ?",
        (message_id, conversation_id, user["forum_user_id"]),
    )
    # 对方删除过会话时，新消息让会话重新出现在对方列表里。
    conn.execute(
        "UPDATE dm_participants SET state = 'active' WHERE conversation_id = ? AND user_id = ?",
        (conversation_id, other["forum_user_id"]),
    )
    return message_id


def set_state(conn: sqlite3.Connection, user, conversation_id: str, state: str) -> None:
    membership = _membership(conn, user, conversation_id)
    if membership["conversation_state"] == "expired":
        raise ApiError(409, "dm_expired", "这个会话已过期，正文已按保存期限清空。")
    if state not in {"open", "closed"}:
        raise ApiError(422, "invalid_field", "会话状态无效。")
    conn.execute("UPDATE dm_conversations SET state = ? WHERE id = ?", (state, conversation_id))


def delete_conversation(conn: sqlite3.Connection, user, conversation_id: str) -> None:
    _membership(conn, user, conversation_id)
    # 只从自己的列表移除；对方再发消息时会重新出现。
    conn.execute(
        "UPDATE dm_participants SET state = 'hidden' WHERE conversation_id = ? AND user_id = ?",
        (conversation_id, user["forum_user_id"]),
    )


def mark_read(conn: sqlite3.Connection, user, conversation_id: str, message_id: int) -> None:
    conn.execute(
        "UPDATE dm_participants SET last_read_message_id = MAX(last_read_message_id, ?) "
        "WHERE conversation_id = ? AND user_id = ?",
        (int(message_id), conversation_id, user["forum_user_id"]),
    )


def report_message(conn: sqlite3.Connection, user, conversation_id: str, payload: dict) -> str:
    _membership(conn, user, conversation_id)
    raw_message = str(payload.get("messageId", "") or "").strip()
    snapshot = ""
    message_id = None
    if raw_message:
        if not re.fullmatch(r"[0-9]{1,18}", raw_message):
            raise ApiError(422, "invalid_field", "请选择要举报的消息。")
        message_id = int(raw_message)
        row = conn.execute(
            "SELECT body FROM dm_messages WHERE id = ? AND conversation_id = ?",
            (message_id, conversation_id),
        ).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "没有这条消息。")
        snapshot = row["body"]
    else:
        row = conn.execute(
            "SELECT body FROM dm_messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 1",
            (conversation_id,),
        ).fetchone()
        snapshot = row["body"] if row else ""
    rule = str(payload.get("ruleCode", "")).strip()
    note = str(payload.get("note", "")).strip()
    if rule not in RULE_CODES:
        raise ApiError(422, "invalid_field", "请选择举报理由。")
    if not note:
        raise ApiError(422, "invalid_field", "请说明举报情况。")
    if len(note) > 500:
        raise ApiError(422, "invalid_field", "举报说明不能超过 500 个字符。")
    duplicate = conn.execute(
        "SELECT 1 FROM dm_reports WHERE reporter_id = ? AND conversation_id = ? "
        "AND COALESCE(message_id, 0) = COALESCE(?, 0) AND state = 'open'",
        (user["forum_user_id"], conversation_id, message_id),
    ).fetchone()
    if duplicate is not None:
        raise ApiError(409, "report_exists", "你已经举报过这条内容，站务会按顺序处理。")
    report_id = "mrep-" + secrets.token_hex(4)
    conn.execute(
        "INSERT INTO dm_reports (id, reporter_id, conversation_id, message_id, message_snapshot, "
        "rule_code, note, state, version, intent_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', 1, ?, ?)",
        (report_id, user["forum_user_id"], conversation_id, message_id, snapshot, rule, note,
         str(payload.get("intentId") or ("form-" + secrets.token_hex(8))), _now()),
    )
    return report_id


def unread_count(conn: sqlite3.Connection, user_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM dm_messages m JOIN dm_participants p "
        "ON p.conversation_id = m.conversation_id "
        "WHERE p.user_id = ? AND p.state = 'active' AND m.sender_id <> ? AND m.id > p.last_read_message_id",
        (user_id, user_id),
    ).fetchone()[0]


def conversation_list(conn: sqlite3.Connection, user):
    rows = conn.execute(
        "SELECT c.*, p.last_read_message_id FROM dm_conversations c "
        "JOIN dm_participants p ON p.conversation_id = c.id AND p.user_id = ? "
        "WHERE p.state = 'active' ORDER BY c.updated_at DESC, c.id DESC",
        (user["forum_user_id"],),
    ).fetchall()
    items = []
    for row in rows:
        other = _other_participant(conn, row["id"], user["forum_user_id"])
        last = conn.execute(
            "SELECT id, sender_id, body, created_at FROM dm_messages WHERE conversation_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (row["id"],),
        ).fetchone()
        unread = conn.execute(
            "SELECT COUNT(*) FROM dm_messages WHERE conversation_id = ? AND sender_id <> ? AND id > ?",
            (row["id"], user["forum_user_id"], row["last_read_message_id"]),
        ).fetchone()[0]
        items.append({
            "id": row["id"],
            "name": _display_name(other),
            "handle": other["handle"],
            "closedAccount": bool(other["closed"]),
            "state": row["state"],
            "stateLabel": STATE_LABELS.get(row["state"], row["state"]),
            "updatedAt": _stamp(row["updated_at"]),
            "unread": unread,
            "blocked": _blocked(conn, user["forum_user_id"], other["forum_user_id"]),
            "mine": bool(last and last["sender_id"] == user["forum_user_id"]),
            "preview": _preview(last["body"]) if last else "",
        })
    return items


def _expiry_date(updated_at: str, days: int) -> str:
    try:
        moment = datetime.strptime(updated_at, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return ""
    return (moment + timedelta(days=max(1, int(days)))).strftime("%Y-%m-%d")


def conversation_view(conn: sqlite3.Connection, user, conversation_id: str, mark_seen: bool = True):
    membership = _membership(conn, user, conversation_id)
    other = _other_participant(conn, conversation_id, user["forum_user_id"])
    rows = conn.execute(
        "SELECT id, sender_id, body, created_at FROM dm_messages WHERE conversation_id = ? ORDER BY id",
        (conversation_id,),
    ).fetchall()
    highest = rows[-1]["id"] if rows else 0
    if mark_seen and highest:
        mark_read(conn, user, conversation_id, highest)
    messages = [{
        "id": row["id"],
        "mine": row["sender_id"] == user["forum_user_id"],
        "body": row["body"],
        "time": _stamp(row["created_at"]),
        "read": row["sender_id"] == user["forum_user_id"] and row["id"] <= int(other["last_read_message_id"]),
    } for row in rows]
    blocked = _blocked(conn, user["forum_user_id"], other["forum_user_id"])
    state = membership["conversation_state"]
    restricted = friends_only(conn, user["forum_user_id"], other["forum_user_id"])
    if state == "expired":
        messages = []
    return {
        "id": conversation_id,
        "name": _display_name(other),
        "handle": other["handle"],
        "closedAccount": bool(other["closed"]),
        "state": state,
        "stateLabel": STATE_LABELS.get(state, state),
        "blocked": blocked,
        "messages": messages,
        "friendsOnly": restricted,
        "canSend": state == "open" and not blocked and not other["closed"] and not restricted,
        "retentionDays": int(membership["retention_days"]),
        "expires": _expiry_date(membership["updated_at"], membership["retention_days"]),
        "updatedAt": _stamp(membership["updated_at"]),
    }


def my_reports(conn: sqlite3.Connection, user) -> list[dict]:
    rows = conn.execute(
        "SELECT r.id, r.conversation_id, r.message_id, r.rule_code, r.note, r.state, r.created_at, "
        "u.handle AS other_handle FROM dm_reports r "
        "LEFT JOIN dm_participants p ON p.conversation_id = r.conversation_id AND p.user_id <> r.reporter_id "
        "LEFT JOIN users u ON u.forum_user_id = p.user_id "
        "WHERE r.reporter_id = ? ORDER BY r.created_at DESC, r.id DESC",
        (user["forum_user_id"],),
    ).fetchall()
    return [{
        "id": row["id"],
        "conversationId": row["conversation_id"],
        "messageId": row["message_id"],
        "rule": RULE_CODES.get(row["rule_code"], row["rule_code"]),
        "note": row["note"],
        "state": row["state"],
        "stateLabel": "处理中" if row["state"] == "open" else "已处理",
        "createdAt": _stamp(row["created_at"]),
        "other": row["other_handle"],
    } for row in rows]


def _conversation_context(conn, user, conversation_id: str, message: str = "") -> dict:
    """在事务内生成渲染上下文；调用方负责先提交已读标记再渲染。"""
    view = conversation_view(conn, user, conversation_id)
    context = {
        "conversation": view,
        "message": message,
        "msgCsrf": user["csrf"],
        "ruleCodes": RULE_CODES,
        "retentionDays": RETENTION_DAYS,
        "reportForm": {},
    }
    conn.commit()  # 先落下已读标记与过期清理，渲染会另开连接。
    return context


def _conversation_response(request: Request, context: dict, status: int = 200):
    response = _html(request, "message_conversation.html", context, status=status)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def install(app: FastAPI) -> None:
    @app.get("/account/messages")
    def messages_page(request: Request, message: str = ""):
        with _db(request) as conn:
            user = _require_user(conn, request)
            purge_expired(conn)
            items = conversation_list(conn, user)
            policy = receive_policy(conn, user["forum_user_id"])
        response = _html(request, "messages.html", {
            "items": items,
            "message": message,
            "msgCsrf": user["csrf"],
            "policy": policy,
            "policies": {k: v for k, v in POLICIES.items()
                         if k != "friends" or getattr(request.app.state, "trial_release_selection", None)},
            "retentionDays": RETENTION_DAYS,
        })
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/account/messages/prefs")
    async def messages_prefs_form(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                policy = str(payload.get("receivePolicy", ""))
                if policy == "friends" and not getattr(request.app.state, "trial_release_selection", None):
                    raise ApiError(422, "invalid_field", "当前站点未开放好友功能。")
                _run(conn, lambda: set_receive_policy(conn, user, policy))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse("/account/messages", status_code=303, headers={"Cache-Control": "private, no-store"})

    @app.post("/account/messages/start")
    async def messages_start_form(request: Request):
        payload = await _body(request)
        handle = str(payload.get("handle", "")).strip()
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                conversation_id = _run(conn, lambda: start_conversation(conn, user, handle))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f"/account/messages/{conversation_id}", status_code=303,
                                headers={"Cache-Control": "private, no-store"})

    @app.get("/account/messages/{conversation_id}")
    def message_conversation_page(conversation_id: str, request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                purge_expired(conn)
                _membership(conn, user, conversation_id)
                context = _conversation_context(conn, user, conversation_id)
        except ApiError as exc:
            return _private_error(request, exc)
        return _conversation_response(request, context)

    @app.post("/account/messages/{conversation_id}/send")
    async def message_send_form(conversation_id: str, request: Request):
        payload = await _body(request)
        body = str(payload.get("body", ""))
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                image = None
                if payload.get("image") and getattr(request.app.state, "trial_release_selection", None):
                    from site_app.campus_live import read_image
                    _membership(conn, user, conversation_id)
                    image = await read_image(payload["image"])

                def save():
                    mid = send_message(conn, user, conversation_id, body or ("[图片]" if image else ""))
                    if image:
                        conn.execute("INSERT INTO dm_images VALUES(?,?)", (mid, image))
                _run(conn, save)
        except ApiError as exc:
            # 发送失败时把原因显示在会话页上，并提示刚才的内容没有发出。
            try:
                with _db(request) as conn:
                    user = _require_user(conn, request)
                    purge_expired(conn)
                    context = _conversation_context(
                        conn, user, conversation_id,
                        message=exc.message + "（刚才的内容未发送。）")
            except ApiError as nested:
                return _private_error(request, nested)
            return _conversation_response(request, context, status=exc.status)
        return RedirectResponse(f"/account/messages/{conversation_id}#dm-compose", status_code=303,
                                headers={"Cache-Control": "private, no-store"})

    @app.post("/account/messages/{conversation_id}/state")
    async def message_state_form(conversation_id: str, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                _run(conn, lambda: set_state(conn, user, conversation_id, str(payload.get("state", ""))))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f"/account/messages/{conversation_id}", status_code=303,
                                headers={"Cache-Control": "private, no-store"})

    @app.post("/account/messages/{conversation_id}/delete")
    async def message_delete_form(conversation_id: str, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                _run(conn, lambda: delete_conversation(conn, user, conversation_id))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse("/account/messages", status_code=303,
                                headers={"Cache-Control": "private, no-store"})

    @app.post("/account/messages/{conversation_id}/report")
    async def message_report_form(conversation_id: str, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("msgCsrf")}, "会话已变更，请核对当前账号后再次操作。")
                report_id = _run(conn, lambda: report_message(conn, user, conversation_id, payload))
        except ApiError as exc:
            try:
                with _db(request) as conn:
                    user = _require_user(conn, request)
                    purge_expired(conn)
                    context = _conversation_context(conn, user, conversation_id, message=exc.message)
            except ApiError as nested:
                return _private_error(request, nested)
            return _conversation_response(request, context, status=exc.status)
        return RedirectResponse(f"/account/message-reports/{report_id}", status_code=303,
                                headers={"Cache-Control": "private, no-store"})

    @app.get("/account/message-reports")
    def message_reports_page(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            items = my_reports(conn, user)
        response = _html(request, "message_reports.html", {"items": items})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/account/message-reports/{report_id}")
    def message_report_receipt(report_id: str, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            row = conn.execute(
                "SELECT * FROM dm_reports WHERE id = ? AND reporter_id = ?",
                (report_id, user["forum_user_id"]),
            ).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "没有这张举报回执。")
        response = _html(request, "message_report_receipt.html", {
            "receipt": {
                "id": row["id"],
                "conversationId": row["conversation_id"],
                "messageId": row["message_id"],
                "rule": RULE_CODES.get(row["rule_code"], row["rule_code"]),
                "note": row["note"],
                "state": "处理中" if row["state"] == "open" else "已处理",
                "createdAt": _stamp(row["created_at"]),
            },
        })
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/staff/message-reports")
    def staff_message_reports_page(request: Request, message: str = ""):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            purge_expired(conn)
            rows = conn.execute(
                "SELECT r.*, reporter.handle AS reporter, COALESCE(sender.handle, subject.handle) AS subject "
                "FROM dm_reports r "
                "LEFT JOIN users reporter ON reporter.forum_user_id = r.reporter_id "
                "LEFT JOIN dm_messages m ON m.id = r.message_id "
                "LEFT JOIN users sender ON sender.forum_user_id = m.sender_id "
                "LEFT JOIN users subject ON subject.forum_user_id = ("
                "  SELECT p.user_id FROM dm_participants p WHERE p.conversation_id = r.conversation_id "
                "  AND p.user_id <> r.reporter_id LIMIT 1) "
                "WHERE r.state = 'open' ORDER BY r.created_at, r.id",
            ).fetchall()
            items = [{
                "id": row["id"],
                "conversationId": row["conversation_id"],
                "messageId": row["message_id"],
                "snapshot": row["message_snapshot"],
                "rule": RULE_CODES.get(row["rule_code"], row["rule_code"]),
                "note": row["note"],
                "reporter": row["reporter"] or "已注销用户",
                "subject": row["subject"] or "已注销用户",
                "createdAt": _stamp(row["created_at"]),
            } for row in rows]
        response = _html(request, "message_reports_staff.html", {
            "items": items, "message": message, "staffCsrf": user["csrf"],
        })
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/staff/message-reports/{report_id}/close")
    async def staff_message_reports_close(request: Request, report_id: str):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, "staff")
                _check_staff_csrf(user, {"csrf": payload.get("staffCsrf")}, "页面已失效，请重新打开后再试。")
                note = str(payload.get("handleNote", "")).strip()
                if not note or len(note) > 500:
                    raise ApiError(422, "invalid_field", "请填写处理说明（不超过 500 字）。")

                def close_report():
                    changed = conn.execute(
                        "UPDATE dm_reports SET state = 'closed', version = version + 1, handled_by = ?, "
                        "handled_at = ?, handle_note = ? WHERE id = ? AND state = 'open'",
                        (user["forum_user_id"], _now(), note, report_id),
                    ).rowcount
                    if changed != 1:
                        raise ApiError(409, "version_conflict", "这份举报已经处理过。")
                    return {"id": report_id, "state": "closed"}

                _run(conn, close_report)
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse("/staff/message-reports", status_code=303,
                                headers={"Cache-Control": "private, no-store"})
