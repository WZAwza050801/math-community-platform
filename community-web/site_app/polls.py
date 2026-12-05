"""主题投票（W8-01）：一次投票、改票、截止与结果公开范围。

投票只用于阅读取向反馈：不进入证明核验、不写风评账本、不参与热榜排序，
也不公开投票人名单。结果公开范围固定为「本人投票后或截止后可见分项计数」，
总投票人数始终公开。
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from site_app.errors import ApiError

SCHEMA = """
CREATE TABLE IF NOT EXISTS topic_polls (
  id INTEGER PRIMARY KEY,
  topic_id INTEGER NOT NULL UNIQUE,
  author_id TEXT NOT NULL,
  question TEXT NOT NULL,
  options_json TEXT NOT NULL,
  closes_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS poll_votes (
  poll_id INTEGER NOT NULL,
  voter_id TEXT NOT NULL,
  option_index INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY (poll_id, voter_id)
);

CREATE INDEX IF NOT EXISTS poll_votes_option ON poll_votes (poll_id, option_index);
"""

STATEMENTS = tuple(statement.strip() for statement in SCHEMA.split(";") if statement.strip())

MIN_OPTIONS = 2
MAX_OPTIONS = 6
MAX_QUESTION = 120
MAX_OPTION = 80
MAX_DAYS = 30
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def ensure_schema(conn: sqlite3.Connection) -> None:
    # 逐条 execute，避免 executescript 提前提交外层 BEGIN IMMEDIATE 事务。
    for statement in STATEMENTS:
        conn.execute(statement)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _clean_text(value, limit: int, label: str) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        raise ApiError(422, "invalid_field", f"{label}不能为空。")
    if len(text) > limit:
        raise ApiError(422, "invalid_field", f"{label}不能超过 {limit} 个字符。")
    if CONTROL.search(text):
        raise ApiError(422, "invalid_field", f"{label}包含不可用字符。")
    return text


def normalize_question(value) -> str:
    return _clean_text(value, MAX_QUESTION, "投票问题")


def normalize_options(values) -> list[str]:
    options = []
    for raw in values:
        if raw is None or not str(raw).strip():
            continue
        options.append(_clean_text(raw, MAX_OPTION, "选项"))
    if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
        raise ApiError(422, "invalid_field", f"投票需要 {MIN_OPTIONS}–{MAX_OPTIONS} 个非空选项。")
    if len({option.casefold() for option in options}) != len(options):
        raise ApiError(422, "invalid_field", "投票选项不能重复。")
    return options


def normalize_days(value):
    """None/空串表示不设截止；否则 1–30 天。"""
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,2}", text):
        raise ApiError(422, "invalid_field", "截止天数必须是 1–30 的整数。")
    days = int(text)
    if not 1 <= days <= MAX_DAYS:
        raise ApiError(422, "invalid_field", "截止天数必须是 1–30 的整数。")
    return days


def _poll_row(conn: sqlite3.Connection, topic_id: int):
    try:
        return conn.execute("SELECT * FROM topic_polls WHERE topic_id = ?", (topic_id,)).fetchone()
    except sqlite3.OperationalError:
        return None


def create_poll(conn: sqlite3.Connection, user, topic_id: int, *, question, options, days) -> dict:
    """作者为自己的已公开主题创建唯一投票。"""
    ensure_schema(conn)
    topic = conn.execute("SELECT id, author_id, state FROM topics WHERE id = ?", (topic_id,)).fetchone()
    if topic is None or topic["state"] != "published" or topic["author_id"] != user["forum_user_id"]:
        raise ApiError(404, "not_found", "没有可以创建投票的主题。")
    if _poll_row(conn, topic_id) is not None:
        raise ApiError(409, "poll_exists", "这个主题已经有投票。")
    clean_question = normalize_question(question)
    clean_options = normalize_options(options)
    days = normalize_days(days)
    now = datetime.now(timezone.utc)
    created_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    closes_at = (now + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ") if days else None
    poll_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM topic_polls").fetchone()[0]
    conn.execute(
        "INSERT INTO topic_polls (id, topic_id, author_id, question, options_json, closes_at, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (poll_id, topic_id, user["forum_user_id"], clean_question,
         json.dumps(clean_options, ensure_ascii=False), closes_at, created_at),
    )
    return {"pollId": poll_id, "topicId": topic_id, "closesAt": closes_at}


def _counts(conn: sqlite3.Connection, poll_id: int) -> dict[int, int]:
    return {
        row["option_index"]: row["total"]
        for row in conn.execute(
            "SELECT option_index, COUNT(*) AS total FROM poll_votes WHERE poll_id = ? GROUP BY option_index",
            (poll_id,),
        )
    }


def poll_state(conn: sqlite3.Connection, topic_id: int, viewer_id: str | None) -> dict | None:
    poll = _poll_row(conn, topic_id)
    if poll is None:
        return None
    options = json.loads(poll["options_json"])
    counts = _counts(conn, poll["id"])
    total = sum(counts.values())
    mine = None
    if viewer_id:
        row = conn.execute(
            "SELECT option_index FROM poll_votes WHERE poll_id = ? AND voter_id = ?",
            (poll["id"], viewer_id),
        ).fetchone()
        mine = row["option_index"] if row else None
    closed = bool(poll["closes_at"] and poll["closes_at"] <= _now())
    visible = closed or mine is not None
    items = []
    for index, label in enumerate(options):
        item = {"index": index, "label": label, "selected": index == mine}
        if visible:
            item["count"] = counts.get(index, 0)
            item["percent"] = round(100 * counts.get(index, 0) / total) if total else 0
        items.append(item)
    return {
        "id": poll["id"],
        "question": poll["question"],
        "options": items,
        "totalVotes": total,
        "closesAt": poll["closes_at"],
        "closed": closed,
        "voted": mine is not None,
        "myLabel": options[mine] if mine is not None else None,
        "resultsVisible": visible,
    }


def vote(conn: sqlite3.Connection, user, topic_id: int, option) -> dict:
    """一次一票；同一账号再投即改票，不产生重复票。"""
    ensure_schema(conn)
    poll = _poll_row(conn, topic_id)
    if poll is None:
        raise ApiError(404, "not_found", "这个主题没有投票。")
    if poll["closes_at"] and poll["closes_at"] <= _now():
        raise ApiError(409, "poll_closed", "投票已截止。")
    text = str(option if option is not None else "").strip()
    if not re.fullmatch(r"[0-9]{1,2}", text):
        raise ApiError(422, "invalid_field", "请选择一项。")
    index = int(text)
    options = json.loads(poll["options_json"])
    if not 0 <= index < len(options):
        raise ApiError(422, "invalid_field", "请选择有效的选项。")
    conn.execute(
        "INSERT INTO poll_votes (poll_id, voter_id, option_index, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(poll_id, voter_id) DO UPDATE SET option_index = excluded.option_index, "
        "updated_at = excluded.updated_at",
        (poll["id"], user["forum_user_id"], index, _now()),
    )
    return {"pollId": poll["id"], "optionIndex": index, "myLabel": options[index]}


def poll_exists(conn: sqlite3.Connection, topic_id: int) -> bool:
    return _poll_row(conn, topic_id) is not None
