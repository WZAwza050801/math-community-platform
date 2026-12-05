"""Left to Solve 外部状态维度的可替换导入与读取。

只维护 `problem_external_status` 快照表，不修改研究库，也不修改社区总体核验状态。
外部状态仅供内部研究索引参考，不代表人工数学审核结论。
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "left_to_solve"

KIND_LABELS = {
    "open": "开放（已有 Lean 陈述）",
    "known": "文献已知（已有 Lean 陈述）",
    "unformalized": "待形式化（暂无 Lean 陈述）",
    "warmup": "热身题",
}

TABLE_DDL = """
CREATE TABLE IF NOT EXISTS problem_external_status (
  problem_uid TEXT NOT NULL,
  source TEXT NOT NULL,
  lts_id TEXT NOT NULL,
  status_kind TEXT NOT NULL,
  solved INTEGER NOT NULL DEFAULT 0,
  claimed INTEGER NOT NULL DEFAULT 0,
  live_agents INTEGER NOT NULL DEFAULT 0,
  fields_json TEXT NOT NULL DEFAULT '[]',
  difficulty INTEGER,
  prize TEXT,
  title TEXT,
  source_name TEXT,
  checked_at TEXT NOT NULL,
  PRIMARY KEY (problem_uid, source, lts_id)
)
"""


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(TABLE_DDL)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_lts_index(jsonl_path: Path) -> dict[str, dict]:
    index: dict[str, dict] = {}
    with jsonl_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if isinstance(item, dict) and item.get("id"):
                index[item["id"]] = item
    return index


def rows_from_crosswalk(crosswalk_csv: Path, lts_index: dict[str, dict]) -> list[tuple[str, dict]]:
    rows: list[tuple[str, dict]] = []
    with crosswalk_csv.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            uid = (row.get("our_uid") or "").strip()
            lts_id = (row.get("lts_id") or "").strip()
            if not uid or not lts_id:
                continue
            item = lts_index.get(lts_id)
            if item is None:
                continue
            rows.append((uid, item))
    return rows


def _fields(item: dict) -> list[str]:
    fields = item.get("fields") or []
    return fields if isinstance(fields, list) else []


def upsert(conn: sqlite3.Connection, rows: list[tuple[str, dict]], checked_at: str | None = None) -> int:
    checked_at = checked_at or _now()
    for uid, item in rows:
        conn.execute(
            """
            INSERT OR REPLACE INTO problem_external_status
              (problem_uid, source, lts_id, status_kind, solved, claimed, live_agents,
               fields_json, difficulty, prize, title, source_name, checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                SOURCE,
                item.get("id"),
                item.get("kind") or "unformalized",
                int(bool(item.get("solved"))),
                int(bool(item.get("claimed"))),
                int(item.get("liveAgents") or 0),
                json.dumps(_fields(item), ensure_ascii=True),
                item.get("difficulty"),
                item.get("prize"),
                item.get("title"),
                item.get("source"),
                checked_at,
            ),
        )
    return len(rows)


def lookup(conn: sqlite3.Connection, problem_uid: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT problem_uid, source, lts_id, status_kind, solved, claimed, live_agents,
               fields_json, difficulty, prize, title, source_name, checked_at
        FROM problem_external_status
        WHERE problem_uid = ?
        ORDER BY solved DESC, status_kind, lts_id
        """,
        (problem_uid,),
    ).fetchall()
    result: list[dict] = []
    for row in rows:
        item = dict(row)
        try:
            item["fields"] = json.loads(item.pop("fields_json") or "[]")
        except (ValueError, TypeError):
            item["fields"] = []
        item["status_kind_label"] = KIND_LABELS.get(item["status_kind"], item["status_kind"])
        item["solved"] = bool(item["solved"])
        item["claimed"] = bool(item["claimed"])
        result.append(item)
    return result


def summarize(rows: list[dict]) -> str:
    """为列表页生成一行紧凑的外部状态摘要。"""
    if not rows:
        return ""
    parts = []
    for item in rows:
        label = item.get("status_kind_label") or item.get("status_kind") or "状态待核对"
        flags = []
        if item.get("solved"):
            flags.append("已有 Lean 证明")
        if item.get("claimed"):
            flags.append("待审解答")
        text = f"{item.get('title') or item.get('lts_id')}：{label}"
        if flags:
            text += "（" + "、".join(flags) + "）"
        parts.append(text)
    return "；".join(parts)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--lts-jsonl", type=Path, required=True)
    parser.add_argument("--crosswalk", type=Path, required=True)
    args = parser.parse_args(argv)
    index = load_lts_index(args.lts_jsonl)
    rows = rows_from_crosswalk(args.crosswalk, index)
    checked_at = _now()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            ensure_schema(conn)
            upsert(conn, rows, checked_at)
    finally:
        conn.close()
    print(json.dumps({"source": SOURCE, "upserted": len(rows), "checked_at": checked_at}, ensure_ascii=False))


if __name__ == "__main__":
    main()
