"""年度回顾（W8-11）：本人主动开启、可见范围、修正与关闭。

只用本人已公开发表的主题与楼层做汇总，不读取草稿、待审、已撤下、私信或通知，
也不进入公开资料、搜索、榜单与其他人的任何页面。默认关闭；关闭时删除已生成
的快照，重新开启或「重新生成」都按当时的公开数据重算，撤回或更正过的内容不会
留在旧快照里。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from site_app.errors import ApiError

SCHEMA = """
CREATE TABLE IF NOT EXISTS annual_review_settings (
  user_id TEXT PRIMARY KEY,
  year INTEGER NOT NULL,
  state TEXT NOT NULL,
  snapshot_json TEXT,
  generated_at TEXT,
  updated_at TEXT NOT NULL
);
"""

STATEMENTS = tuple(statement.strip() for statement in SCHEMA.split(";") if statement.strip())

STATE_ENABLED = "enabled"
STATE_DISABLED = "disabled"
SCOPE_NOTE = (
    "只统计你本人已公开发表的主题与楼层：不含草稿、待审、已撤下和仅站务可见的内容；"
    "不读取私信、通知、阅读记录，也不进入公开资料、搜索或榜单。"
)
CORRECTION_NOTE = (
    "如果这一段有内容被撤回或更正，点「重新生成」按当前公开数据重算；"
    "旧快照不会保留已撤下的内容。"
)


def ensure_schema(conn: sqlite3.Connection) -> None:
    # 逐条 execute：executescript 会提前提交外层 BEGIN IMMEDIATE。
    for statement in STATEMENTS:
        conn.execute(statement)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def current_year() -> int:
    return datetime.now(timezone.utc).year


def _row(conn: sqlite3.Connection, user_id: str):
    try:
        return conn.execute(
            "SELECT * FROM annual_review_settings WHERE user_id = ?", (user_id,)
        ).fetchone()
    except sqlite3.OperationalError:
        return None


def _window(year: int) -> tuple[str, str]:
    return f"{year:04d}-01-01T00:00:00Z", f"{year + 1:04d}-01-01T00:00:00Z"


def build_snapshot(conn: sqlite3.Connection, user_id: str, year: int) -> dict:
    """按当前公开数据重算；不做任何缓存或历史合并。"""
    start, end = _window(year)
    topic_filter = (
        "FROM topics t JOIN communities c ON c.id = t.community_id "
        "WHERE t.author_id = ? AND t.state = 'published' AND t.visibility = 'public' "
        "AND c.visibility = 'public' AND t.published_at >= ? AND t.published_at < ?"
    )
    topics = conn.execute("SELECT COUNT(*) " + topic_filter, (user_id, start, end)).fetchone()[0]
    replies = conn.execute(
        "SELECT COUNT(*) FROM posts p JOIN topics t ON t.id = p.topic_id "
        "JOIN communities c ON c.id = t.community_id "
        "WHERE p.author_id = ? AND p.state = 'published' AND p.post_number > 1 "
        "AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public' "
        "AND p.created_at >= ? AND p.created_at < ?",
        (user_id, start, end),
    ).fetchone()[0]
    first_floors = conn.execute(
        "SELECT COUNT(*) FROM posts p JOIN topics t ON t.id = p.topic_id "
        "JOIN communities c ON c.id = t.community_id "
        "WHERE p.author_id = ? AND p.state = 'published' AND p.post_number = 1 "
        "AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public' "
        "AND p.created_at >= ? AND p.created_at < ?",
        (user_id, start, end),
    ).fetchone()[0]
    likes_received = conn.execute(
        "SELECT COUNT(*) FROM likes l JOIN posts p ON p.topic_id = l.topic_id AND p.post_number = l.post_number "
        "JOIN topics t ON t.id = p.topic_id JOIN communities c ON c.id = t.community_id "
        "WHERE p.author_id = ? AND p.state = 'published' "
        "AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public' "
        "AND p.created_at >= ? AND p.created_at < ?",
        (user_id, start, end),
    ).fetchone()[0]
    replies_received = conn.execute(
        "SELECT COUNT(*) FROM posts p JOIN topics t ON t.id = p.topic_id "
        "JOIN communities c ON c.id = t.community_id "
        "WHERE t.author_id = ? AND p.author_id <> ? AND p.state = 'published' AND p.post_number > 1 "
        "AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public' "
        "AND p.created_at >= ? AND p.created_at < ?",
        (user_id, user_id, start, end),
    ).fetchone()[0]
    communities = [
        row[0] for row in conn.execute(
            "SELECT DISTINCT c.name "
            "FROM topics t JOIN communities c ON c.id = t.community_id "
            "WHERE t.author_id = ? AND t.state = 'published' AND t.visibility = 'public' "
            "AND c.visibility = 'public' AND t.published_at >= ? AND t.published_at < ? "
            "ORDER BY c.name",
            (user_id, start, end),
        )
    ]
    active_days = conn.execute(
        "SELECT COUNT(*) FROM ("
        "  SELECT substr(p.created_at, 1, 10) AS day FROM posts p "
        "  JOIN topics t ON t.id = p.topic_id JOIN communities c ON c.id = t.community_id "
        "  WHERE p.author_id = ? AND p.state = 'published' "
        "  AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public' "
        "  AND p.created_at >= ? AND p.created_at < ? "
        "  UNION "
        "  SELECT substr(t.published_at, 1, 10) FROM topics t "
        "  JOIN communities c ON c.id = t.community_id "
        "  WHERE t.author_id = ? AND t.state = 'published' AND t.visibility = 'public' "
        "  AND c.visibility = 'public' AND t.published_at >= ? AND t.published_at < ?"
        ")",
        (user_id, start, end, user_id, start, end),
    ).fetchone()[0]
    top_topics = [
        {"title": row[0], "likes": row[1], "replies": row[2], "topicId": row[3]}
        for row in conn.execute(
            "SELECT t.title, COALESCE(t.like_count, 0), COALESCE(t.reply_count, 0), t.id " + topic_filter +
            " ORDER BY COALESCE(t.like_count, 0) DESC, COALESCE(t.reply_count, 0) DESC, t.id LIMIT 3",
            (user_id, start, end),
        )
    ]
    return {
        "year": year,
        "topics": topics,
        "firstFloors": first_floors,
        "replies": replies,
        "likesReceived": likes_received,
        "repliesReceived": replies_received,
        "activeDays": active_days,
        "communities": communities,
        "topTopics": top_topics,
    }


def state(conn: sqlite3.Connection, user_id: str, year: int) -> dict:
    """返回页面所需状态；默认关闭且不生成任何快照。"""
    ensure_schema(conn)
    row = _row(conn, user_id)
    enabled = bool(row is not None and row["state"] == STATE_ENABLED and row["year"] == year)
    snapshot = None
    if enabled and row["snapshot_json"]:
        try:
            snapshot = json.loads(row["snapshot_json"])
        except (TypeError, ValueError):
            snapshot = None
    return {
        "year": year,
        "enabled": enabled,
        "snapshot": snapshot,
        "generatedAt": row["generated_at"] if enabled else None,
        "scopeNote": SCOPE_NOTE,
        "correctionNote": CORRECTION_NOTE,
    }


def enable(conn: sqlite3.Connection, user, year: int | None = None) -> dict:
    ensure_schema(conn)
    year = current_year() if year is None else year
    now = _now()
    snapshot = build_snapshot(conn, user["forum_user_id"], year)
    conn.execute(
        "INSERT INTO annual_review_settings (user_id, year, state, snapshot_json, generated_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET year = excluded.year, state = excluded.state, "
        "snapshot_json = excluded.snapshot_json, generated_at = excluded.generated_at, "
        "updated_at = excluded.updated_at",
        (user["forum_user_id"], year, STATE_ENABLED,
         json.dumps(snapshot, ensure_ascii=False, sort_keys=True), now, now),
    )
    return {"year": year, "enabled": True}


def regenerate(conn: sqlite3.Connection, user) -> dict:
    """修正机制：按当前公开数据重算，不保留旧快照。"""
    ensure_schema(conn)
    row = _row(conn, user["forum_user_id"])
    if row is None or row["state"] != STATE_ENABLED:
        raise ApiError(409, "annual_review_disabled", "年度回顾当前是关闭状态，请先开启。")
    return enable(conn, user, int(row["year"]))


def disable(conn: sqlite3.Connection, user) -> dict:
    """关闭即删除快照，页面上不再留任何统计。"""
    ensure_schema(conn)
    row = _row(conn, user["forum_user_id"])
    if row is None:
        raise ApiError(409, "annual_review_disabled", "年度回顾当前是关闭状态。")
    conn.execute(
        "UPDATE annual_review_settings SET state = ?, snapshot_json = NULL, "
        "generated_at = NULL, updated_at = ? WHERE user_id = ?",
        (STATE_DISABLED, _now(), user["forum_user_id"]),
    )
    return {"enabled": False}


def enabled_for(conn: sqlite3.Connection, user_id: str) -> bool:
    row = _row(conn, user_id)
    return bool(row is not None and row["state"] == STATE_ENABLED)
