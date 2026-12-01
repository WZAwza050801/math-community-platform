"""把一份公开档案写成候选批次，校验通过后整批切换；失败不改当前批次。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from site_app.db import connect, init_db, reindex
from site_app.errors import ApiError
from site_app.read_api import derived_overall
from site_app.writes import _notify_archive_change

PRIVATE_KEYS = {"privateNote", "private_note", "hiddenTitle", "email", "password", "token"}
EVENT_TYPES = {"author_claim", "formal_verification", "independent_review", "paper_acceptance", "overall_verification", "retraction"}
PRECISIONS = {"year", "month", "day"}


class ImportError(ApiError):
    """这份批次不能成为当前公开档案。"""

    def __init__(self, message: str, field_errors: dict | None = None):
        super().__init__(422, "invalid_batch", message, field_errors)


def dry_run(document: dict) -> dict:
    public, withdrawn, counts = _validate(document)
    return {"ok": True, "batchId": document.get("batchId"), "counts": counts, "problems": len(public), "withdrawn": len(withdrawn)}


def apply_document(conn: sqlite3.Connection, document: dict, *, fail_after_rows: int | None = None) -> dict:
    digest = _digest(document)
    existing = conn.execute(
        """
        SELECT batch_id, counts_json FROM archive_batch
        WHERE manifest_hash = ? AND state IN ('active', 'retired')
        """,
        (digest,),
    ).fetchone()
    if existing is not None:
        return {
            "batchId": existing["batch_id"],
            "replayed": True,
            "counts": json.loads(existing["counts_json"]),
            "active": _active_id(conn) == existing["batch_id"],
        }
    public, withdrawn, counts = _validate(document)
    batch_id = str(document["batchId"])
    taken = conn.execute("SELECT state FROM archive_batch WHERE batch_id = ?", (batch_id,)).fetchone()
    if taken is not None:
        raise ImportError("这个批次号已经用过，而且内容不同。", {"batchId": "请使用新的批次号。"})
    rows = _snapshot_rows(batch_id, public, withdrawn, document.get("cards") or [])
    conn.execute("BEGIN IMMEDIATE")
    try:
        previously_verified = _verified_problems(conn)
        for index, row in enumerate(rows, start=1):
            conn.execute(
                """
                INSERT INTO archive_snapshot (batch_id, kind, item_key, body_json, withdrawn)
                VALUES (?, ?, ?, ?, ?)
                """,
                row,
            )
            if fail_after_rows is not None and index >= fail_after_rows:
                raise ImportError("候选写入中断，当前公开批次保持不变。")
        conn.execute("INSERT OR IGNORE INTO archive_withdrawn (problem_uid) SELECT item_key FROM archive_snapshot WHERE batch_id = ? AND kind = 'withdrawn' AND withdrawn = 1", (batch_id,))
        _project(conn, batch_id)
        _notify_changed_problems(conn, previously_verified)
        previous = _active_id(conn)
        if previous and previous != batch_id:
            conn.execute("UPDATE archive_batch SET state = 'retired' WHERE batch_id = ?", (previous,))
        conn.execute(
            """
            INSERT INTO archive_batch (batch_id, manifest_hash, state, counts_json, created_at)
            VALUES (?, ?, 'active', ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            """,
            (batch_id, digest, json.dumps(counts, ensure_ascii=False)),
        )
        conn.execute("INSERT INTO archive_active (id, batch_id) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET batch_id = excluded.batch_id", (batch_id,))
        reindex(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"batchId": batch_id, "replayed": False, "counts": counts, "active": True}


def rollback(conn: sqlite3.Connection, batch_id: str) -> dict:
    row = conn.execute(
        "SELECT batch_id, state, counts_json FROM archive_batch WHERE batch_id = ?",
        (batch_id,),
    ).fetchone()
    if row is None or row["state"] not in {"active", "retired"}:
        raise ImportError("只能回退到已经公开过的批次。", {"batchId": "没有这个批次。"})
    conn.execute("BEGIN IMMEDIATE")
    try:
        previously_verified = _verified_problems(conn)
        previous = _active_id(conn)
        _project(conn, batch_id)
        _notify_changed_problems(conn, previously_verified)
        if previous and previous != batch_id:
            conn.execute("UPDATE archive_batch SET state = 'retired' WHERE batch_id = ?", (previous,))
        conn.execute("UPDATE archive_batch SET state = 'active' WHERE batch_id = ?", (batch_id,))
        conn.execute(
            "INSERT INTO archive_active (id, batch_id) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET batch_id = excluded.batch_id",
            (batch_id,),
        )
        reindex(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"batchId": batch_id, "active": True, "counts": json.loads(row["counts_json"])}


def _verified_problems(conn: sqlite3.Connection) -> set[str]:
    candidates = conn.execute("""SELECT DISTINCT e.problem_uid FROM events e JOIN problems p ON p.problem_uid = e.problem_uid
        WHERE e.is_public = 1 AND e.event_type = 'overall_verification' AND e.verification_status = 'accepted'""").fetchall()
    return {row["problem_uid"] for row in candidates if derived_overall(conn, row["problem_uid"]) == "verified"}


def _notify_changed_problems(conn: sqlite3.Connection, previously_verified: set[str]) -> None:
    for uid in previously_verified:
        exists = conn.execute("SELECT 1 FROM problems WHERE problem_uid = ?", (uid,)).fetchone()
        if not exists or derived_overall(conn, uid) != "verified":
            _notify_archive_change(conn, uid)


def _validate(document: dict) -> tuple[list[dict], list[dict], dict]:
    if not isinstance(document, dict):
        raise ImportError("批次必须是一个对象。")
    batch_id = str(document.get("batchId", "")).strip()
    if not batch_id or any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for char in batch_id):
        raise ImportError("批次号只能包含字母、数字、下划线和连字符。", {"batchId": "批次号无效。"})
    _reject_private(document)
    problems = document.get("problems")
    withdrawn = document.get("withdrawn") or []
    cards = document.get("cards") or []
    if not isinstance(problems, list) or not isinstance(withdrawn, list) or not isinstance(cards, list):
        raise ImportError("问题、撤下清单和题卡都必须是列表。")
    public: list[dict] = []
    seen: set[str] = set()
    aliases: set[str] = set()
    event_index: dict[str, tuple[str, dict]] = {}
    for item in problems:
        _reject_private(item)
        uid = str(item.get("problemUid", "")).strip()
        if not uid or uid in seen:
            raise ImportError("公开问题编号缺失或重复。", {"problemUid": uid or "缺失"})
        if item.get("withdrawn") is True:
            raise ImportError("撤下的问题要放进撤下清单，不能和公开问题混在一起。", {"problemUid": uid})
        if not str(item.get("title", "")).strip() or not str(item.get("statement", "")).strip():
            raise ImportError("公开问题需要标题和陈述。", {"problemUid": uid})
        sources = item.get("sources") or []
        if not sources:
            raise ImportError("公开问题至少要有一条来源。", {"problemUid": uid})
        for source in sources:
            _reject_private(source)
            if not all(str(source.get(key, "")).strip() for key in ("id", "title", "locator", "href")):
                raise ImportError("来源需要编号、标题、位置和链接。", {"problemUid": uid})
        for alias in item.get("aliases") or []:
            alias = str(alias).strip()
            if not alias or alias in aliases or alias in seen or alias == uid:
                raise ImportError("别名重复，或和永久编号撞车。", {"alias": alias})
            aliases.add(alias)
        for event in item.get("events") or []:
            _reject_private(event)
            event_id = event.get("id")
            if not isinstance(event_id, str) or not event_id.strip() or event_id != event_id.strip() or event_id in event_index:
                raise ImportError("事件编号缺失或重复。", {"problemUid": uid})
            event_index[event_id] = (uid, event)
            if event.get("eventType") not in EVENT_TYPES or event.get("datePrecision") not in PRECISIONS:
                raise ImportError("事件类型或日期精度无效。", {"problemUid": uid})
            if not str(event.get("occurredOn", "")).strip() or not str(event.get("sourceTitle", "")).strip():
                raise ImportError("事件需要发生时间和来源标题。", {"problemUid": uid})
        seen.add(uid)
        public.append(item)
    for event_id, (uid, event) in event_index.items():
        bases = event.get("basisEventIds") or []
        if (not isinstance(bases, list) or len(bases) > 32 or not all(isinstance(item, str) and item for item in bases)
                or len(set(bases)) != len(bases) or (bases and event["eventType"] != "overall_verification")):
            raise ImportError("总体依据事件编号无效。", {"eventId": event_id})
        for basis_id in bases:
            if basis_id not in event_index or event_index[basis_id][0] != uid:
                raise ImportError("总体依据必须引用同题事件。", {"eventId": event_id})
        target = event.get("supersedesId")
        if event["eventType"] == "retraction" and not target:
            raise ImportError("撤回事件必须指向原事件。", {"eventId": event_id})
        visited = {event_id}
        while target:
            if not isinstance(target, str) or target not in event_index or event_index[target][0] != uid:
                raise ImportError("更正或撤回必须指向同题事件。", {"eventId": event_id})
            if target in visited:
                raise ImportError("事件更正不能形成循环。", {"eventId": event_id})
            visited.add(target)
            target = event_index[target][1].get("supersedesId")
    public_ids = {item["problemUid"] for item in public}
    for item in public:
        parent = item.get("parentUid")
        if parent and parent not in public_ids:
            raise ImportError("父题必须是本批次里的公开问题。", {"parentUid": parent})
    withdrawn_ids: set[str] = set()
    hidden: list[dict] = []
    for item in withdrawn:
        _reject_private(item)
        if item.get("withdrawn") is not True:
            raise ImportError("撤下清单里的每一条都要显式标记 withdrawn。", {"problemUid": item.get("problemUid", "")})
        uid = str(item.get("problemUid", "")).strip()
        if not uid or uid in public_ids or uid in withdrawn_ids or not str(item.get("title", "")).strip():
            raise ImportError("撤下条目需要独立编号和标题。", {"problemUid": uid or "缺失"})
        withdrawn_ids.add(uid)
        hidden.append(item)
    for card in cards:
        _reject_private(card)
        card_uid = str(card.get("cardUid", "")).strip()
        problem_uid = card.get("problemUid")
        reason = str(card.get("isolationReason") or "").strip()
        if not card_uid:
            raise ImportError("题卡需要编号。")
        if problem_uid:
            if problem_uid not in public_ids:
                raise ImportError("题卡不能指向撤下的问题，也不能猜测一个不存在的编号。", {"cardUid": card_uid})
        elif not reason:
            raise ImportError("没有永久编号的题卡必须写下隔离原因，不能补一个推测编号。", {"cardUid": card_uid})
    counts = {
        "problems": len(public),
        "withdrawn": len(hidden),
        "aliases": sum(len(item.get("aliases") or []) for item in public),
        "sources": sum(len(item.get("sources") or []) for item in public),
        "events": sum(len(item.get("events") or []) for item in public),
        "cards": len(cards),
    }
    return public, hidden, counts


def _snapshot_rows(batch_id: str, public: list[dict], withdrawn: list[dict], cards: list[dict]) -> list[tuple]:
    rows = []
    for item in public:
        rows.append((batch_id, "problem", item["problemUid"], json.dumps(item, ensure_ascii=False), 0))
    for item in withdrawn:
        rows.append((batch_id, "withdrawn", item["problemUid"], json.dumps(item, ensure_ascii=False), 1))
    for card in cards:
        rows.append((batch_id, "card", card["cardUid"], json.dumps(card, ensure_ascii=False), 0))
    return rows


_EVENT_VALUE_FIELDS = ("event_type", "occurred_on", "date_precision", "scope", "statement_ref", "source_title",
                       "source_href", "verification_status", "supersedes_id", "contributor_handle", "affects_overall", "basis_event_ids")


def _event_values(row) -> tuple:
    return tuple(row[field] for field in _EVENT_VALUE_FIELDS)


def _snapshot_event_values(item: dict, event: dict) -> tuple:
    return (event["eventType"], event["occurredOn"], event["datePrecision"],
            event.get("scope") or item.get("scopeKind") or "overall", event.get("statementRef") or item["problemUid"],
            event["sourceTitle"], event.get("sourceHref"), event.get("verificationStatus") or "submitted",
            event.get("supersedesId"), event.get("contributorHandle"), 1 if event.get("affectsOverall") else 0,
            json.dumps(event.get("basisEventIds") or [], ensure_ascii=False))


def _project(conn: sqlite3.Connection, batch_id: str) -> None:
    conn.execute("INSERT OR IGNORE INTO archive_source_identity (id, problem_uid, href) SELECT id, problem_uid, href FROM sources WHERE problem_uid IS NOT NULL")
    retained = [row["id"] for row in conn.execute("""SELECT e.id FROM events e
        WHERE e.event_type = 'retraction' AND NOT EXISTS (SELECT 1 FROM archive_editor_events a WHERE a.id = e.id)""")]
    for event_id in retained:
        conn.execute("INSERT INTO archive_editor_events SELECT * FROM events WHERE id = ?", (event_id,))
        conn.execute("INSERT INTO archive_imported_retractions (event_id) VALUES (?)", (event_id,))
    conn.execute("UPDATE archive_editor_events SET is_public = 0 WHERE id IN (SELECT id FROM events WHERE is_public = 0)")
    conn.execute("INSERT OR IGNORE INTO archive_hidden_events (event_id) SELECT id FROM events WHERE is_public = 0")
    problems = [json.loads(row["body_json"]) for row in conn.execute(
        "SELECT body_json FROM archive_snapshot WHERE batch_id = ? AND kind = 'problem' AND withdrawn = 0 ORDER BY item_key",
        (batch_id,),
    )]
    hidden = {row["problem_uid"] for row in conn.execute("SELECT problem_uid FROM archive_withdrawn")}
    while True:
        descendants = {item["problemUid"] for item in problems if item.get("parentUid") in hidden}
        if descendants <= hidden:
            break
        hidden.update(descendants)
    problems = [item for item in problems if item["problemUid"] not in hidden]
    visible_ids = {item["problemUid"] for item in problems}
    hidden_events = {row["event_id"] for row in conn.execute("SELECT event_id FROM archive_hidden_events")}
    while True:
        dependent = {event["id"] for item in problems for event in item.get("events") or []
                     if event.get("supersedesId") in hidden_events}
        if dependent <= hidden_events:
            break
        hidden_events.update(dependent)
    editor_events = list(conn.execute("SELECT id, problem_uid, supersedes_id, basis_event_ids, source_href, is_public FROM archive_editor_events"))
    editor_ids = {row["id"] for row in editor_events}
    imported_retractions = {row["event_id"] for row in conn.execute("SELECT event_id FROM archive_imported_retractions")}
    event_problems = {row["id"]: row["problem_uid"] for row in editor_events if row["is_public"]}
    imported_events: dict[str, tuple[dict, dict]] = {}
    source_ids = {source["id"] for item in problems for source in item.get("sources") or []}
    for item in problems:
        for source in item.get("sources") or []:
            existing = conn.execute("SELECT problem_uid, href FROM archive_source_identity WHERE id = ?", (source["id"],)).fetchone()
            if existing is not None and (existing["problem_uid"] != item["problemUid"] or existing["href"] != source["href"]):
                raise ImportError("来源编号与既有问题或地址冲突，不能改指向。", {"sourceId": source["id"]})
            conn.execute("INSERT OR IGNORE INTO archive_source_identity (id, problem_uid, href) VALUES (?, ?, ?)",
                         (source["id"], item["problemUid"], source["href"]))
        for event in item.get("events") or []:
            if event.get("id") in editor_ids and event["id"] not in imported_retractions:
                raise ImportError("批次事件编号与站内编辑事件冲突，不能覆盖。", {"eventId": event["id"]})
            if event["id"] in hidden_events:
                continue
            if event["id"] in imported_retractions:
                saved = conn.execute("SELECT * FROM archive_editor_events WHERE id = ?", (event["id"],)).fetchone()
                if (event["eventType"] != "retraction" or saved["problem_uid"] != item["problemUid"]
                        or _event_values(saved) != _snapshot_event_values(item, event)):
                    raise ImportError("已经记录的撤回事件不能改写。", {"eventId": event["id"]})
            elif event.get("id") in event_problems:
                raise ImportError("批次事件编号重复。", {"eventId": event.get("id")})
            event_problems[event.get("id")] = item["problemUid"]
            imported_events[event["id"]] = (item, event)
    for event in editor_events:
        if event["is_public"] and event["problem_uid"] in visible_ids:
            try:
                bases = json.loads(event["basis_event_ids"])
                if not isinstance(bases, list) or not all(isinstance(item, str) and item for item in bases):
                    raise ValueError
            except (TypeError, ValueError):
                raise ImportError("站内总体依据记录无效，不能切换。", {"eventId": event["id"]})
            refs = ([event["supersedes_id"]] if event["supersedes_id"] else []) + bases
            for ref in refs:
                if ref in hidden_events:
                    continue
                if event_problems.get(ref) != event["problem_uid"]:
                    if event["id"] in imported_retractions:
                        continue
                    raise ImportError("站内编辑引用的事件在候选批次缺失，不能切换。", {"eventId": ref})
                if ref not in imported_events:
                    continue
                item, candidate = imported_events[ref]
                previous = conn.execute("SELECT * FROM events WHERE id = ?", (ref,)).fetchone()
                if previous is None or previous["problem_uid"] != event["problem_uid"] or _event_values(previous) != _snapshot_event_values(item, candidate):
                    raise ImportError("站内编辑引用的事件内容发生变化，不能直接改写。", {"eventId": ref})
        if event["is_public"] and event["problem_uid"] in visible_ids and event["source_href"]:
            try:
                href = urlsplit(event["source_href"])
            except ValueError:
                continue
            if not href.scheme and not href.netloc and href.path.startswith("/sources/"):
                source_id = unquote(href.path[len("/sources/"):])
                if source_id and "/" not in source_id and source_id not in source_ids:
                    raise ImportError("站内编辑引用的来源在候选批次缺失，不能切换。", {"sourceId": source_id})
    conn.execute("DELETE FROM problem_aliases")
    conn.execute("DELETE FROM sources WHERE problem_uid IS NOT NULL")
    conn.execute("DELETE FROM events")
    conn.execute("DELETE FROM cards")
    conn.execute("DELETE FROM problems")
    for item in problems:
        conn.execute(
            """
            INSERT INTO problems (
              problem_uid, title, statement, assumptions, overall_status, scope_kind, parent_uid, classifications
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item["problemUid"],
                item["title"],
                item["statement"],
                item.get("assumptions"),
                item.get("overallStatus") or "pending_verification",
                item.get("scopeKind") or "overall",
                item.get("parentUid"),
                json.dumps(item.get("classifications") or [], ensure_ascii=False),
            ),
        )
        for alias in item.get("aliases") or []:
            conn.execute(
                "INSERT INTO problem_aliases (alias, problem_uid) VALUES (?, ?)",
                (alias, item["problemUid"]),
            )
        for source in item.get("sources") or []:
            conn.execute(
                "INSERT INTO sources (id, problem_uid, title, locator, href) VALUES (?, ?, ?, ?, ?)",
                (source["id"], item["problemUid"], source["title"], source["locator"], source["href"]),
            )
        for event in item.get("events") or []:
            if event["id"] in hidden_events:
                continue
            conn.execute(
                """
                INSERT INTO events (
                  id, problem_uid, event_type, occurred_on, date_precision, scope, statement_ref,
                  source_title, source_href, verification_status, supersedes_id, contributor_handle,
                  affects_overall, is_public, basis_event_ids
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    event["id"],
                    item["problemUid"],
                    event["eventType"],
                    event["occurredOn"],
                    event["datePrecision"],
                    event.get("scope") or item.get("scopeKind") or "overall",
                    event.get("statementRef") or item["problemUid"],
                    event["sourceTitle"],
                    event.get("sourceHref"),
                    event.get("verificationStatus") or "submitted",
                    event.get("supersedesId"),
                    event.get("contributorHandle"),
                    1 if event.get("affectsOverall") else 0,
                    json.dumps(event.get("basisEventIds") or [], ensure_ascii=False),
                ),
            )
    conn.execute("""INSERT INTO events SELECT e.* FROM archive_editor_events e
                    JOIN problems p ON p.problem_uid = e.problem_uid
                    WHERE NOT EXISTS (SELECT 1 FROM archive_imported_retractions r WHERE r.event_id = e.id)""")
    while True:
        changed = conn.execute("""INSERT INTO events SELECT e.* FROM archive_editor_events e
             JOIN archive_imported_retractions r ON r.event_id = e.id JOIN problems p ON p.problem_uid = e.problem_uid
             WHERE e.is_public = 1 AND NOT EXISTS (SELECT 1 FROM events current WHERE current.id = e.id)
             AND EXISTS (SELECT 1 FROM events target WHERE target.id = e.supersedes_id
                         AND target.problem_uid = e.problem_uid AND target.is_public = 1)""").rowcount
        if not changed:
            break
    for item in problems:
        for event in item.get("events") or []:
            if event["eventType"] == "retraction" and event["id"] not in hidden_events and event["id"] not in imported_retractions:
                conn.execute("INSERT INTO archive_editor_events SELECT * FROM events WHERE id = ?", (event["id"],))
                conn.execute("INSERT INTO archive_imported_retractions (event_id) VALUES (?)", (event["id"],))
    cards = conn.execute(
        "SELECT body_json FROM archive_snapshot WHERE batch_id = ? AND kind = 'card' ORDER BY item_key",
        (batch_id,),
    ).fetchall()
    for stored in cards:
        card = json.loads(stored["body_json"])
        if card.get("problemUid") and card["problemUid"] not in visible_ids:
            continue
        conn.execute(
            "INSERT INTO cards (card_uid, problem_uid, isolation_reason) VALUES (?, ?, ?)",
            (card["cardUid"], card.get("problemUid"), card.get("isolationReason")),
        )


def _reject_private(value) -> None:
    if isinstance(value, dict):
        found = PRIVATE_KEYS.intersection(value)
        if found:
            raise ImportError("批次只接受公开字段。", {"private": sorted(found)[0]})
        for item in value.values():
            _reject_private(item)
    elif isinstance(value, list):
        for item in value:
            _reject_private(item)


def _digest(document: dict) -> str:
    raw = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _active_id(conn: sqlite3.Connection) -> str | None:
    row = conn.execute("SELECT batch_id FROM archive_active WHERE id = 1").fetchone()
    return None if row is None else row["batch_id"]


def main(argv: list[str] | None = None) -> int:
    from site_app.config import Settings

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2 or args[0] not in {"dry-run", "apply", "rollback"}:
        print("用法: python -m site_app.archive.importer dry-run|apply|rollback <文件或批次号>", file=sys.stderr)
        return 2
    settings = Settings.from_env()
    settings.check()
    init_db(settings.db_path)
    command, target = args[0], args[1]
    with connect(settings.db_path) as conn:
        if command == "dry-run":
            result = dry_run(json.loads(Path(target).read_text(encoding="utf-8")))
        elif command == "apply":
            result = apply_document(conn, json.loads(Path(target).read_text(encoding="utf-8")))
        else:
            result = rollback(conn, target)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ImportError as exc:
        print(json.dumps(exc.body(), ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1) from exc
