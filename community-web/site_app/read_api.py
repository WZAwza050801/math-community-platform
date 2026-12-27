"""公开读模型。私有字段不进入这些函数的返回值。"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from site_app.errors import ApiError
from site_app.ranking import ranked_topics, top_ten
from site_app.reply_visibility import (has_restricted, restriction_spans as _restriction_spans, reveals_all,
                                      visible_post_source, visible_quote_segments, visibility_policy)
from site_app.textutil import format_occurred, normalize_query, parse_blocks

KIND_ORDER = {"problem": 0, "news": 1, "discussion": 2}
NEWS_PERIODS = {"all": "全部", "day": "今天", "week": "本周", "month": "本月"}
NEWS_KINDS = {"all": "全部内容", "editor": "编辑选编", "papers": "自动收录预印本"}
NEWS_TIMEZONE = timezone(timedelta(hours=8))
OVERALL_LABELS = {
    "pending_verification": "当前状态待核验",
    "verified": "已有总体核验",
    "disputed": "存在争议",
}


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def home_payload(conn: sqlite3.Connection, origin: str, *, forum_ok: bool) -> dict:
    as_of = _stats_as_of(conn)
    payload = {
        "news": [_news_item(row, origin) for row in _published_news(conn)[:20]],
        "topTopics": [],
        "statsAsOf": as_of,
        "topicsState": "ok" if forum_ok else "unavailable",
        "rankingNote": "最近 7 天有公开活动，按累计互动排序",
    }
    if not forum_ok:
        return payload
    ranked = top_ten(_rank_topics(conn), parse_time(as_of))
    for topic_id in ranked:
        row = _public_topic(conn, topic_id)
        if row is not None and not row['exclude_from_hot']:
            payload["topTopics"].append(_topic_summary(row, origin, rank=len(payload['topTopics']) + 1))
    return payload


def hot_period(conn: sqlite3.Connection, origin: str, *, period: str, forum_ok: bool) -> dict:
    if period not in {'week', 'month', 'history'}:
        raise ApiError(422, 'invalid_field', '请选择七日、三十日或历史上的今天。')
    as_of = _stats_as_of(conn)
    stamp = parse_time(as_of)
    notes = {'week': '最近 7 天有公开活动，按累计互动排序。',
             'month': '最近 30 天有公开活动，按累计互动排序。',
             'history': '按北京时间查看往年今天发表的讨论，按发表时间排列。'}
    result = {'period': period, 'items': [], 'asOf': as_of, 'note': notes[period],
              'topicsState': 'ok' if forum_ok else 'unavailable'}
    if not forum_ok:
        return result
    if period == 'history':
        today = stamp.astimezone(NEWS_TIMEZONE).date()
        candidates = []
        for row in _public_topics(conn):
            if row['exclude_from_hot'] or not row['published_at']:
                continue
            try:
                published = parse_time(row['published_at'])
            except (ValueError, TypeError):
                continue
            if published.tzinfo is None:
                continue
            local = published.astimezone(NEWS_TIMEZONE).date()
            if local.year < today.year and (local.month, local.day) == (today.month, today.day):
                candidates.append((published.timestamp(), row['id']))
        ids = [topic_id for _, topic_id in sorted(candidates, key=lambda x: (-x[0], x[1]))[:20]]
    else:
        ids = ranked_topics(_rank_topics(conn), stamp, days=7 if period == 'week' else 30)
    for topic_id in ids:
        row = _public_topic(conn, topic_id)
        if row is not None and not row['exclude_from_hot']:
            item = _topic_summary(row, origin, rank=len(result['items']) + 1)
            try:
                published = parse_time(row['published_at']) if row['published_at'] else None
                item['publishedBeijing'] = (published.astimezone(NEWS_TIMEZONE).strftime('%Y-%m-%d %H:%M')
                                            if published is not None and published.tzinfo is not None else None)
            except (ValueError, TypeError):
                item['publishedBeijing'] = None
            result['items'].append(item)
    return result


def public_notices(conn: sqlite3.Connection, as_of: str) -> list[dict]:
    rows = conn.execute("SELECT id,title,body FROM site_notices WHERE state='published' "
                        'AND (starts_at IS NULL OR starts_at<=?) AND (ends_at IS NULL OR ends_at>?) '
                        'ORDER BY published_at DESC,id DESC', (as_of, as_of))
    return [dict(row) for row in rows]


def news_list(conn: sqlite3.Connection, origin: str, *, cursor: str | None, limit: int,
              period: str = "all", selected_date: str | None = None, kind: str = "all",
              latest: bool = False, field: str = "", include_problems: bool = False) -> dict:
    if period not in NEWS_PERIODS:
        raise ApiError(422, "invalid_field", "请选择全部、今天、本周或本月。")
    if kind not in NEWS_KINDS:
        raise ApiError(422, "invalid_field", "请选择有效的新闻类型。")
    today = datetime.now(NEWS_TIMEZONE).date()
    signature = "news"
    start = end = None
    if selected_date:
        try:
            picked = date.fromisoformat(selected_date)
            if picked.isoformat() != selected_date or picked > today:
                raise ValueError
        except ValueError:
            raise ApiError(422, "invalid_field", "请选择有效的归档日期。") from None
        start = end = picked.isoformat()
        signature = f"news:date:{start}"
    elif period != "all":
        first = today
        if period == "week":
            first -= timedelta(days=first.weekday())
        elif period == "month":
            first = first.replace(day=1)
        start, end = first.isoformat(), today.isoformat()
        signature = f"news:{period}:{start}"
    rows = _published_news(conn, start=start, end=end, kind=kind)
    if latest:
        rows.sort(key=lambda row: row['published_at'] or '', reverse=True)
        signature += ':latest'
    if field:
        from site_app.campus_news import select_field
        rows = select_field(conn, rows, field, include_problems)
        signature += ':field:' + field
    if kind != "all":
        signature = f"{signature}:{kind}"
    keys = [f"news:{row['id']}" for row in rows]
    chosen, next_cursor = _page(conn, signature, keys, cursor, limit)
    by_key = dict(zip(keys, rows, strict=True))
    items = []
    for key in chosen:
        row = by_key.get(key)
        if row is None or not _news_public(conn, row['id']):
            continue
        item = _news_item(row, origin)
        if include_problems:
            item['problemUids'] = _news_problems(conn, row)
        items.append(item)
    return {"items": items, "nextCursor": next_cursor, "total": len(rows)}


def _news_problems(conn, row):
    from site_app.trial_editions import current, installed

    uids = json.loads(row['problem_uids'])
    if installed(conn):
        return [uid for uid in uids if current(conn, uid)]
    return [uid for uid in uids if conn.execute(
        "SELECT 1 FROM problems WHERE problem_uid = ?", (uid,)).fetchone()]


def news_detail(conn: sqlite3.Connection, origin: str, slug: str, *, include_research: bool = True) -> dict:
    row = conn.execute("SELECT * FROM news WHERE slug = ?", (slug,)).fetchone()
    if row is None or row["state"] != "published" or not row["source_name"] or not news_source_href(row["source_url"]):
        raise ApiError(404, "not_found", "这篇内容已经撤下或不存在。")
    item = _news_item(row, origin)
    item.update(
        {
            "body": row["body"],
            "byline": row["byline"],
            "sourceUrl": row["source_url"],
            "sourcePublishedOn": row["source_published_on"],
            "updatedAt": row["updated_at"],
            "updatedDate": (
                _news_date(row["updated_at"])
                if row["updated_at"] and row["published_at"] and row["updated_at"] > row["published_at"]
                else None
            ),
            "problemUids": _news_problems(conn, row) if include_research else [],
            "discussion": None,
        }
    )
    if row["topic_id"] and _public_floor(conn, row["topic_id"], row["post_number"]):
        item["discussion"] = {
            "topicId": row["topic_id"],
            "postNumber": row["post_number"],
            "publicUrl": _floor_url(origin, row["topic_id"], row["post_number"]),
        }
    return item


def community_index(conn: sqlite3.Connection) -> dict:
    rows = conn.execute(
        """
        SELECT * FROM communities WHERE visibility = 'public'
        ORDER BY group_name, name
        """
    ).fetchall()
    groups: dict[str, list] = {}
    for row in rows:
        groups.setdefault(row["group_name"], []).append(_community(conn, row))
    return {"groups": [{"name": name, "communities": items} for name, items in groups.items()]}


def community_detail(
    conn: sqlite3.Connection,
    origin: str,
    slug: str,
    *,
    sort: str,
    cursor: str | None,
    limit: int,
    forum_ok: bool,
    kind: str | None = None,
    research_contribution_kind: str | None = None,
) -> dict:
    from site_app.research_contributions import RESEARCH_CONTRIBUTIONS

    kind = None if kind == 'all' else kind
    research_contribution_kind = None if research_contribution_kind == 'all' else research_contribution_kind
    if kind not in {None, 'discussion', 'proof_attempt', 'new_question', 'unlabeled'}:
        raise ApiError(422, 'invalid_field', '主题类型筛选无效。')
    if research_contribution_kind is not None and research_contribution_kind not in RESEARCH_CONTRIBUTIONS:
        raise ApiError(422, 'invalid_field', '研究贡献筛选无效。')
    row = conn.execute("SELECT * FROM communities WHERE slug = ?", (slug,)).fetchone()
    if row is None or row["visibility"] != "public":
        raise ApiError(404, "not_found", "这个专题不存在或尚未公开。")
    payload = _community(conn, row)
    payload["topicsState"] = "ok" if forum_ok else "unavailable"
    payload["pinned"] = []
    payload["items"] = []
    payload["nextCursor"] = None
    payload["sort"] = sort
    payload["matchedTopicCount"] = None
    if not forum_ok:
        return payload
    # Apply both filters once, before splitting pins from the paginated list.
    matched = {
        topic['id']: topic for topic in _public_topics(conn)
        if topic['community_id'] == row['id']
        and (kind is None or (topic['topic_kind'] is None if kind == 'unlabeled' else topic['topic_kind'] == kind))
        and (research_contribution_kind is None or topic['research_contribution_kind'] == research_contribution_kind)
    }
    payload['matchedTopicCount'] = len(matched)
    seen_pins = set()
    for topic_id in json.loads(row["pinned_topic_ids"]):
        if topic_id in seen_pins:
            continue
        seen_pins.add(topic_id)
        if topic_id in matched:
            payload["pinned"].append(_topic_summary(matched[topic_id], origin))
    topics = _sort_topics([topic for topic_id, topic in matched.items() if topic_id not in seen_pins], sort)
    keys = [f"discussion:{topic['id']}" for topic in topics]
    signature = f"community:{slug}:{sort}" + (f':kind:{kind}' if kind else '')
    if research_contribution_kind:
        signature += f':researchContributionKind:{research_contribution_kind}'
    chosen, next_cursor = _page(conn, signature, keys, cursor, limit)
    by_id = {topic["id"]: topic for topic in topics}
    payload["items"] = [
        _topic_summary(by_id[int(key.split(":", 1)[1])], origin)
        for key in chosen
        if int(key.split(":", 1)[1]) in by_id
    ]
    payload["nextCursor"] = next_cursor
    payload["empty"] = not payload["pinned"] and not payload["items"]
    return payload


def discussion_list(
    conn: sqlite3.Connection,
    origin: str,
    *,
    sort: str,
    community: str | None,
    cursor: str | None,
    limit: int,
    forum_ok: bool,
    media_only: bool = False,
    include_thumbnails: bool = False,
    page_links: dict | None = None,
    channel: str = 'all',
) -> dict:
    if not forum_ok:
        return {"items": [], "nextCursor": None, "topicsState": "unavailable", "sort": sort}
    topics = _public_topics(conn)
    if community:
        community_row = conn.execute(
            "SELECT id FROM communities WHERE slug = ? AND visibility = 'public'",
            (community,),
        ).fetchone()
        if community_row is None:
            raise ApiError(404, "not_found", "这个专题不存在或尚未公开。")
        topics = [topic for topic in topics if topic["community_id"] == community_row["id"]]
    if channel == 'unanswered':
        answered = {r[0] for r in conn.execute("""SELECT DISTINCT p.topic_id FROM posts p
                        JOIN users u ON u.forum_user_id=p.author_id
                        WHERE p.state='published' AND p.post_number>1""")}
        topics = [t for t in topics if t['id'] not in answered and not t['reply_locked_at']]
    elif channel in ('proof_attempt','new_question','discussion'):
        topics = [t for t in topics if t['topic_kind']==channel]
    elif channel != 'all':
        raise ApiError(422, 'invalid_field', '请选择有效的讨论分组。')
    images = _public_discussion_images(conn) if media_only else None
    if media_only:
        topics = [topic for topic in topics if topic['id'] in images]
    topics = _sort_topics(topics, sort)
    keys = [f"discussion:{topic['id']}" for topic in topics]
    signature = f"discussions:{community or ''}:{sort}" + (':media:1' if media_only else '')
    if channel!='all':
        signature += ':channel:'+channel
    chosen, next_cursor = _page(conn, signature, keys, cursor, limit, page_links=page_links)
    by_id = {topic["id"]: topic for topic in topics}
    chosen_ids = [int(key.split(':', 1)[1]) for key in chosen]
    current = {}
    if chosen_ids:
        placeholders = ','.join('?' for _ in chosen_ids)
        current = {row['id']: row for row in conn.execute(
            "SELECT t.*, c.slug AS community_slug, c.name AS community_name, c.visibility AS community_visibility, rc.kind AS research_contribution_kind "
            "FROM topics t JOIN communities c ON c.id=t.community_id "
            "LEFT JOIN topic_research_contributions rc ON rc.topic_id=t.id "
            "WHERE t.state='published' AND t.visibility='public' AND c.visibility='public' AND t.id IN (" + placeholders + ')',
            chosen_ids)}
    items = []
    for topic_id in chosen_ids:
        topic = current.get(topic_id)
        if topic and topic_id in by_id:
            items.append(_topic_summary(topic, origin))
    if include_thumbnails and items:
        thumbnails = images if images is not None else _public_discussion_images(conn, [item['id'] for item in items])
        for item in items:
            if item['id'] in thumbnails:
                item['thumbnail'] = thumbnails[item['id']]
    return {"items": items, "nextCursor": next_cursor, "topicsState": "ok", "sort": sort}


def _public_discussion_images(conn: sqlite3.Connection, topic_ids: list[int] | None = None) -> dict[int, dict]:
    """Only images visible without replying are eligible for public listing previews."""
    if topic_ids is not None and not topic_ids:
        return {}
    clause = '' if topic_ids is None else ' AND a.topic_id IN (' + ','.join('?' for _ in topic_ids) + ')'
    result = {}
    rows = conn.execute("""SELECT a.id,a.topic_id,a.name,p.source_markdown FROM attachments a
      JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number
      JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id
      WHERE a.state='published' AND p.state='published' AND t.state='published'
        AND t.visibility='public' AND c.visibility='public'
        AND a.media_type IN ('image/png','image/jpeg','image/webp','image/gif')
        AND length(a.content) BETWEEN 1 AND 20971520""" + clause + ' ORDER BY a.topic_id,a.post_number,a.id', topic_ids or [])
    for row in rows:
        if row['topic_id'] in result or has_restricted(row['source_markdown']) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', row['id']):
            continue
        result[row['topic_id']] = {'name': row['name'], 'thumbnailPath': f"/api/v1/attachments/{row['id']}/thumbnail"}
    return result


def discussion_detail(
    conn: sqlite3.Connection,
    origin: str,
    topic_id: int,
    *,
    post_number: int | None,
    forum_ok: bool,
    viewer=None,
    include_research: bool = True,
) -> dict:
    if not forum_ok:
        raise ApiError(503, "forum_unavailable", "讨论暂时不能核对，请稍后再试。")
    topic = _public_topic(conn, topic_id)
    if topic is None:
        raise ApiError(404, "not_found", "这个讨论已经撤下或不存在。")
    posts = conn.execute(
        """
        SELECT p.*, u.handle AS author_handle, u.nickname AS author_nickname,
               (SELECT COUNT(*) FROM likes l WHERE l.topic_id=p.topic_id
                                                        AND l.post_number=p.post_number) AS like_count,
               (SELECT COUNT(*) FROM post_corrections c WHERE c.post_id=p.id
                                                        AND c.state='published') AS correction_count
        FROM posts p JOIN users u ON u.forum_user_id=p.author_id
        WHERE p.topic_id=? AND p.state='published'
        ORDER BY p.post_number
        """,
        (topic_id,),
    ).fetchall()
    target_state = None
    if post_number is not None:
        target = conn.execute(
            "SELECT state FROM posts WHERE topic_id = ? AND post_number = ?",
            (topic_id, post_number),
        ).fetchone()
        if target is None:
            target_state = "missing"
        elif target["state"] != "published":
            target_state = "withdrawn"
        else:
            target_state = "visible"
    attachments = _topic_attachments(conn, topic_id)
    reply_cache = {}
    topic_payload = _topic_summary(topic, origin)
    # W8-12：标签是可选字段，旧客户端不认识就忽略；其余字段一个不动。
    from site_app.taxonomy import topic_tags
    tags = topic_tags(conn, topic_id)
    if tags is not None:
        topic_payload['tags'] = tags
    return {
        "topic": topic_payload,
        "posts": [_post_payload(conn, row, origin, attachments.get(row["post_number"], []), viewer, reply_cache=reply_cache) for row in posts],
        "targetPostNumber": post_number,
        "targetState": target_state,
        "problemUids": _topic_problems(conn, topic_id) if include_research else [],
    }


def problem_list(conn: sqlite3.Connection, origin: str, *, cursor: str | None, limit: int,
                 include_research: bool = True) -> dict:
    # The internal archive has no approved public-snapshot authority yet.
    rows = conn.execute("SELECT * FROM problems ORDER BY problem_uid").fetchall() if include_research else []
    keys = [f"problem:{row['problem_uid']}" for row in rows]
    chosen, next_cursor = _page(conn, "problems" if include_research else "problems:public", keys, cursor, limit)
    by_id = {row["problem_uid"]: row for row in rows}
    from site_app.trial_editions import current, installed
    versioned = installed(conn)
    items = []
    for key in chosen:
        uid = key.split(":", 1)[1]
        if uid not in by_id:
            continue
        edition = current(conn, uid) if versioned else None
        if versioned and edition is None:
            continue
        item = _problem_summary(conn, by_id[uid], origin)
        if edition:
            item.update(title=edition['title'], trialEdition={'version': edition['version'], 'review': edition['review']})
        items.append(item)
    return {"items": items, "nextCursor": next_cursor}


# Reuse the same publication rules for linked floors, counts and catalog filters.
PUBLIC_PROBLEM_LINKS = """
    SELECT tp.problem_uid, tp.topic_id, tp.post_number, t.title,
           date(t.last_public_activity_at,'+8 hours') AS activity_date
    FROM topic_problems tp
    JOIN topics t ON t.id=tp.topic_id AND t.state='published' AND t.visibility='public'
    JOIN communities c ON c.id=t.community_id AND c.visibility='public'
    LEFT JOIN archive_topic_link_state st ON st.problem_uid=tp.problem_uid AND st.topic_id=tp.topic_id
    WHERE COALESCE(st.state, 'visible')='visible'
      AND (tp.post_number IS NULL OR EXISTS (
          SELECT 1 FROM posts p WHERE p.topic_id=tp.topic_id AND p.post_number=tp.post_number
            AND p.state='published'))
"""


def problem_detail(conn: sqlite3.Connection, origin: str, uid: str, *, include_research: bool = True) -> dict:
    if not include_research:
        raise ApiError(404, "not_found", "没有这个公开问题。")
    alias = conn.execute(
        "SELECT problem_uid FROM problem_aliases WHERE alias = ?",
        (uid,),
    ).fetchone()
    canonical = alias["problem_uid"] if alias else uid
    row = conn.execute("SELECT * FROM problems WHERE problem_uid = ?", (canonical,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "没有这个公开问题。")
    from site_app.trial_editions import current, installed
    edition = current(conn, canonical)
    if edition is None and installed(conn):
        raise ApiError(404, "not_found", "没有这个公开问题。")
    aliases = [
        item["alias"]
        for item in conn.execute(
            "SELECT alias FROM problem_aliases WHERE problem_uid = ? ORDER BY alias",
            (canonical,),
        )
    ]
    sources = [
        {"id": item["id"], "title": item["title"], "locator": item["locator"], "href": item["href"], "safeHref": _safe_source_href(item["href"])}
        for item in conn.execute(
            "SELECT * FROM sources WHERE problem_uid = ? ORDER BY id",
            (canonical,),
        )
    ]
    child_ids = [
        item["problem_uid"]
        for item in conn.execute(
            "SELECT problem_uid FROM problems WHERE parent_uid = ? ORDER BY problem_uid",
            (canonical,),
        )
    ]
    event_ids = [canonical, *child_ids]
    marks = ",".join("?" for _ in event_ids)
    event_rows = list(conn.execute(f"SELECT * FROM events WHERE problem_uid IN ({marks}) AND is_public = 1", event_ids))
    rows_by_id = {item["id"]: item for item in event_rows}
    superseded_ids = {item["supersedes_id"] for item in event_rows if item["supersedes_id"]}
    events = []
    for record in event_rows:
        event = _event_payload(record)
        href = record["source_href"]
        safe_href = _safe_source_href(href)
        if safe_href and unquote(urlsplit(safe_href).path).startswith("/discussions/"):
            event["sourceVersionState"] = _floor_source_state(conn, record)
        if record["event_type"] == "overall_verification":
            basis = _basis_ids(record["basis_event_ids"])
            event["basisState"] = _basis_state(conn, record, rows_by_id, superseded_ids)
            event["basisEventIds"] = [item for item in basis if item in rows_by_id and rows_by_id[item]["problem_uid"] == record["problem_uid"]]
        events.append(event)
    events.sort(key=lambda item: (item["sortKey"], item["id"]))
    superseded_by: dict[str, list[str]] = {}
    for event in events:
        if event["supersedesId"]:
            superseded_by.setdefault(event["supersedesId"], []).append(event["id"])
    for event in events:
        event["supersededByIds"] = sorted(superseded_by.get(event["id"], []))
    links = [
        {"topicId": link["topic_id"], "postNumber": link["post_number"],
         "publicUrl": _floor_url(origin, link["topic_id"], link["post_number"])}
        for link in conn.execute(PUBLIC_PROBLEM_LINKS + " AND tp.problem_uid=? ORDER BY tp.topic_id", (canonical,))
    ]
    status = derived_overall(conn, canonical)
    return {
        "problemUid": canonical,
        "aliasUsed": uid if uid != canonical else None,
        "title": edition['title'] if edition else row["title"],
        "statement": edition['markdown'] if edition else row["statement"],
        **({'trialEdition': {'version': edition['version'], 'review': edition['review']}} if edition else {}),
        "assumptions": row["assumptions"],
        "overallStatus": status,
        "overallStatusLabel": OVERALL_LABELS[status],
        "scopeKind": row["scope_kind"],
        "parentUid": row["parent_uid"],
        "aliases": aliases,
        "classifications": json.loads(row["classifications"]),
        "sources": sources,
        "events": events,
        "specialCases": child_ids,
        "discussions": links,
        "publicUrl": f"{origin}/problems/{canonical}",
    }


def source_detail(conn: sqlite3.Connection, source_id: str, *, include_research: bool = True) -> dict:
    if not include_research:
        raise ApiError(404, "not_found", "没有这个公开来源。")
    row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "没有这个公开来源。")
    from site_app.trial_editions import current, installed
    if installed(conn) and current(conn, row['problem_uid']) is None:
        raise ApiError(404, "not_found", "没有这个公开来源。")
    return {
        "id": row["id"],
        "title": row["title"],
        "locator": row["locator"],
        "problemUid": row["problem_uid"],
        "href": row["href"],
        "safeHref": _safe_source_href(row["href"]),
        "note": "来源说明未提供。",
    }


def search(
    conn: sqlite3.Connection,
    origin: str,
    *,
    q: str,
    scope: str,
    cursor: str | None,
    limit: int,
    community: str | None = None,
    kind: str | None = None,
    include_research: bool = True,
    sort: str = 'relevance',
    period: str = 'all',
    page_links: dict | None = None,
    library=None,
    area: str = '',
) -> dict:
    if scope not in {"all", "problem", "news", "discussion", "community"}:
        raise ApiError(422, "invalid_field", "搜索范围无效。", {"scope": "选择问题、讨论、新闻或全部。"})
    community = community or None
    kind = None if kind in (None, '', 'all') else kind
    if kind not in {None, 'discussion', 'proof_attempt', 'new_question', 'unlabeled'}:
        raise ApiError(422, 'invalid_field', '主题类型筛选无效。')
    if (community or kind) and scope not in {'all', 'discussion'}:
        raise ApiError(422, 'invalid_field', '专题和主题类型筛选仅适用于讨论。')
    if community and conn.execute("SELECT 1 FROM communities WHERE slug=? AND visibility='public'", (community,)).fetchone() is None:
        raise ApiError(404, 'not_found', '这个专题不存在或尚未公开。')
    stripped = q.strip()
    if not stripped:
        raise ApiError(422, "invalid_field", "请输入关键词。", {"q": "关键词不能为空。"})
    normalized = normalize_query(stripped.strip('"'))
    if not normalized:
        raise ApiError(422, 'invalid_field', '请输入关键词。', {'q': '关键词不能为空。'})
    if scope == 'community':
        communities = conn.execute("SELECT * FROM communities WHERE visibility='public' ORDER BY name, slug").fetchall()
        matches = [row for row in communities if normalized in normalize_query(row['name'] + ' ' + row['slug'])]
        keys = [row['slug'] for row in matches]
        signature = f'search:community:{normalized}'
        if page_links is not None:
            signature = f'campus:{limit}:{signature}'
        chosen, next_cursor = _page(conn, signature, keys, cursor, limit, page_links=page_links)
        by_slug = {row['slug']: row for row in matches}
        items = [{'kind': 'community', 'id': slug, 'title': by_slug[slug]['name'],
                  'snippet': by_slug[slug]['description'], 'publicUrl': f'{origin}/communities/{slug}'}
                 for slug in chosen if slug in by_slug]
        return {'items': items, 'nextCursor': next_cursor, 'query': stripped, 'scope': scope}
    phrase = '"' + normalized.replace('"', '""') + '"'
    if include_research:
        rows = conn.execute("SELECT * FROM search_doc").fetchall()
    else:
        rows = conn.execute("SELECT * FROM search_doc WHERE kind<>'problem'").fetchall()
    if scope != "all":
        rows = [row for row in rows if row["kind"] == scope]
    if community or kind:
        conditions = ["t.state='published'", "t.visibility='public'", "c.visibility='public'"]
        values = []
        if community:
            conditions.append('c.slug=?')
            values.append(community)
        if kind == 'unlabeled':
            conditions.append('t.topic_kind IS NULL')
        elif kind:
            conditions.append('t.topic_kind=?')
            values.append(kind)
        eligible = {str(row['id']) for row in conn.execute(
            'SELECT t.id FROM topics t JOIN communities c ON c.id=t.community_id WHERE ' + ' AND '.join(conditions), values)}
        rows = [row for row in rows if row['kind'] == 'discussion' and row['entity_id'] in eligible]
    matched = []
    if len(normalized) < 3:
        for row in rows:
            haystack = f"{row['normalized_title']} {row['body']}"
            if normalized and normalized in haystack:
                matched.append(row)
    else:
        found = {
            item["doc_key"]
            for item in conn.execute(
                "SELECT doc_key FROM search_fts WHERE search_fts MATCH ?",
                (phrase,),
            )
        }
        matched = [row for row in rows if row["doc_key"] in found or _exact_id(conn, row, normalized)]
        for row in rows:
            if row not in matched and normalized == row["normalized_title"]:
                matched.append(row)
    if page_links is not None:
        # Trial identifiers are not included in the full-text index.
        found_keys = {row['doc_key'] for row in matched}
        matched.extend(row for row in rows if row['kind'] == 'problem' and row['doc_key'] not in found_keys
                       and (normalized in row['entity_id'].casefold() or _exact_id(conn, row, normalized)))
    openings = {}
    # Old indexes may contain text which has since become reply-restricted.
    # Recheck discussion matches against the current public projection.
    def current_public_match(row):
        if row['kind'] != 'discussion':
            return True
        current = conn.execute(
            "SELECT t.title,t.published_at,c.name AS community_name,p.source_markdown,p.anonymous,u.nickname "
            "FROM topics t JOIN communities c ON c.id=t.community_id LEFT JOIN posts p "
            "ON p.topic_id=t.id AND p.post_number=1 AND p.state='published' "
            "LEFT JOIN users u ON u.forum_user_id=p.author_id "
            "WHERE t.id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
            (row['entity_id'],),
        ).fetchone()
        if current is None:
            return False
        opening = visible_post_source(conn, current['source_markdown'] or '', False, int(row['entity_id']), 1)
        if page_links is not None:
            openings[row['doc_key']] = (current, opening)
        text = normalize_query(current['title'] + ' ' + opening)
        return bool(normalized and normalized in text)

    matched = [row for row in matched if current_public_match(row)]
    if page_links is not None:
        from site_app.campus_search import order_results
        members = library if include_research and scope in ('all','problem') and not (community or kind) else None
        matched, metadata = order_results(conn, matched, openings, normalized, sort, period, members)
        if area and members:
            eligible = members.area_uids(conn, area)
            matched = [row for row in matched if row['doc_key'].partition(':')[2] in eligible]
    else:
        matched.sort(key=lambda row: row["entity_id"])
        matched.sort(key=lambda row: row["published_at"], reverse=True)
        matched.sort(key=lambda row: _search_rank(conn, row, normalized))
        matched.sort(key=lambda row: KIND_ORDER[row["kind"]])
    keys = [row["doc_key"] for row in matched]
    signature = f"search:{scope}:{normalized}"
    if not include_research:
        signature += ':public'
    if community or kind:
        signature += f':community:{community or ""}:kind:{kind or ""}'
    if page_links is not None:
        signature = f'campus:{sort}:{period}:{limit}:{signature}'
        if area:
            signature += ':field:' + area
    chosen, next_cursor = _page(conn, signature, keys, cursor, limit, page_links=page_links)
    by_key = {row["doc_key"]: row for row in matched}
    items = []
    for key in chosen:
        row = by_key.get(key)
        if row is None:
            continue
        if page_links is not None and 'reading' in metadata[key]:
            draft = metadata[key]['reading']
            items.append(dict(kind='problem', id=draft['uid'], title=draft['title'],
                              publicUrl=origin+metadata[key]['route']+draft['uid'],
                              snippet=draft['markdown'], caption=metadata[key]['caption'],
                              date=draft['checked'], reading=True))
            continue
        item = _search_hit(conn, origin, row)
        if item is not None:
            if page_links is not None:
                item.update(metadata[key])
            items.append(item)
    return {"items": items, "nextCursor": next_cursor, "query": stripped, "scope": scope}


def derived_overall(conn: sqlite3.Connection, uid: str) -> str:
    rows = conn.execute(
        """
        SELECT id, problem_uid, supersedes_id, event_type, scope, verification_status, affects_overall, basis_event_ids, source_title, source_href
        FROM events
        WHERE problem_uid = ? AND is_public = 1
        """,
        (uid,),
    ).fetchall()
    superseded = {row["supersedes_id"] for row in rows if row["supersedes_id"]}
    by_id = {row["id"]: row for row in rows}
    active = [
        row
        for row in rows
        if row["affects_overall"]
        and row["id"] not in superseded
        and row["event_type"] == "overall_verification"
        and row["scope"] == "overall"
        and row["verification_status"] == "accepted"
        and _basis_state(conn, row, by_id, superseded) == "valid"
    ]
    if not active:
        return "pending_verification"
    return "verified"


def _basis_ids(value: str) -> list[str]:
    try:
        ids = json.loads(value)
    except (TypeError, ValueError):
        return []
    if not isinstance(ids, list) or not all(isinstance(item, str) and item for item in ids):
        return []
    return ids


def _basis_state(conn: sqlite3.Connection, decision, by_id: dict, superseded: set) -> str:
    try:
        ids = json.loads(decision["basis_event_ids"])
    except (TypeError, ValueError):
        return "unavailable"
    if not isinstance(ids, list) or not all(isinstance(item, str) and item for item in ids) or len(ids) != len(set(ids)):
        return "unavailable"
    if not ids:
        return "not_recorded"
    for item in ids:
        evidence = by_id.get(item)
        if (evidence is None or evidence["problem_uid"] != decision["problem_uid"] or item in superseded
                or evidence["scope"] != "overall" or evidence["verification_status"] != "accepted"
                or evidence["event_type"] not in {"formal_verification", "independent_review", "paper_acceptance"}
                or not _basis_source_available(conn, evidence)):
            return "unavailable"
    return "valid"


def _basis_source_available(conn: sqlite3.Connection, evidence) -> bool:
    if not str(evidence["source_title"] or "").strip():
        return False
    href = evidence["source_href"]
    if not href:
        return True
    safe = _safe_source_href(href)
    if not safe:
        return False
    parts = urlsplit(safe)
    # An absolute discussion-shaped URL might point back to this site. Require a
    # canonical relative floor link so it cannot bypass version tracking.
    if (parts.scheme or parts.netloc) and unquote(parts.path).startswith("/discussions/"):
        return False
    if parts.scheme or parts.netloc:
        return True  # 外部来源的实时可达性需要单独核验。
    if parts.path.startswith("/sources/"):
        source_id = unquote(parts.path[len("/sources/"):])
        return bool(source_id and "/" not in source_id and conn.execute(
            "SELECT 1 FROM sources s LEFT JOIN problems p ON p.problem_uid = s.problem_uid "
            "WHERE s.id = ? AND (s.problem_uid IS NULL OR p.problem_uid IS NOT NULL)", (source_id,)
        ).fetchone())
    if parts.path.startswith("/news/"):
        slug = unquote(parts.path[len("/news/"):])
        if not slug or "/" in slug:
            return False
        row = conn.execute("SELECT id FROM news WHERE slug=?", (slug,)).fetchone()
        return bool(row and _news_public(conn, row["id"]))
    if parts.path.startswith("/problems/"):
        uid = unquote(parts.path[len("/problems/"):])
        return bool(uid and "/" not in uid and conn.execute(
            "SELECT 1 FROM problems WHERE problem_uid = ? UNION ALL "
            "SELECT 1 FROM problem_aliases a JOIN problems p ON p.problem_uid = a.problem_uid WHERE a.alias = ?", (uid, uid)
        ).fetchone())
    if parts.path.startswith("/discussions/"):
        return _floor_source_state(conn, evidence) == "valid"
    return False


def _floor_source_state(conn: sqlite3.Connection, evidence) -> str:
    href = evidence["source_href"]
    floor = _discussion_source_floor(conn, href)
    if floor is None:
        return "unavailable"
    binding = conn.execute("SELECT source_href, topic_id, post_number, post_version FROM archive_event_floor_sources WHERE event_id = ?",
                           (evidence["id"],)).fetchone()
    if not binding or binding["source_href"] != href or binding["topic_id"] != floor[0] or binding["post_number"] != floor[1]:
        return "unverified"
    return "valid" if binding["post_version"] == floor[2] else "changed"


def _discussion_source_identity(href: str) -> tuple[int, int] | None:
    if _safe_source_href(href) != href:
        return None
    parts = urlsplit(href)
    if parts.scheme or parts.netloc:
        return None
    match = re.fullmatch(r"/discussions/(\d+)", parts.path)
    if not match or len(match.group(1)) > 15 or int(match.group(1)) < 1:
        return None
    fragment = re.fullmatch(r"post-(\d+)", parts.fragment) if parts.fragment else None
    query = parse_qs(parts.query).get("postNumber", [])
    if (parts.fragment and fragment is None) or (fragment and len(fragment.group(1)) > 15):
        return None
    if query and (len(query) != 1 or not query[0].isdigit() or len(query[0]) > 15):
        return None
    number = int(fragment.group(1)) if fragment else int(query[0]) if query else None
    if number is None or number < 1 or (fragment and query and number != int(query[0])):
        return None
    return int(match.group(1)), number


def _discussion_source_floor(conn: sqlite3.Connection, href: str) -> tuple[int, int, int] | None:
    identity = _discussion_source_identity(href)
    if identity is None:
        return None
    topic, number = identity
    if not _public_topic(conn, topic):
        return None
    post = conn.execute("SELECT version FROM posts WHERE topic_id = ? AND post_number = ? AND state = 'published'",
                        (topic, number)).fetchone()
    return (topic, number, post["version"]) if post else None


def _exact_id(conn: sqlite3.Connection, row: sqlite3.Row, normalized: str) -> bool:
    if row["kind"] == "problem":
        if row["entity_id"].casefold() == normalized:
            return True
        alias = conn.execute(
            "SELECT alias FROM problem_aliases WHERE problem_uid = ?",
            (row["entity_id"],),
        ).fetchall()
        return any(item["alias"].casefold() == normalized for item in alias)
    return False


def _search_rank(conn: sqlite3.Connection, row: sqlite3.Row, normalized: str) -> int:
    if _exact_id(conn, row, normalized):
        return 0
    if row["normalized_title"] == normalized:
        return 1
    return 2


def _search_hit(conn: sqlite3.Connection, origin: str, row: sqlite3.Row) -> dict | None:
    if row["kind"] == "problem":
        try:
            problem = problem_detail(conn, origin, row["entity_id"])
        except ApiError as exc:
            if exc.status == 404:
                return None
            raise
        return {
            "kind": "problem",
            "id": problem["problemUid"],
            "title": problem["title"],
            "snippet": problem["statement"][:80],
            **({'trialEdition': problem['trialEdition']} if 'trialEdition' in problem else {}),
            "publicUrl": problem["publicUrl"],
        }
    if row["kind"] == "news":
        news = conn.execute("SELECT slug, title, summary, state FROM news WHERE id = ?", (row["entity_id"],)).fetchone()
        if news is None or not _news_public(conn, row["entity_id"]):
            return None
        return {
            "kind": "news",
            "id": row["entity_id"],
            "slug": news["slug"],
            "title": news["title"],
            "snippet": news["summary"],
            "publicUrl": f"{origin}/news/{news['slug']}",
        }
    topic = _public_topic(conn, int(row["entity_id"]))
    if topic is None:
        return None
    return {
        "kind": "discussion",
        "id": str(topic["id"]),
        "title": topic["title"],
        "snippet": topic["title"],
        "publicUrl": f"{origin}/discussions/{topic['id']}",
    }


def page_indexes(current: int, last: int) -> list[int]:
    return sorted({0, last, *range(max(0, current - 2), min(last, current + 2) + 1)})


def _page(conn, signature: str, ordered_ids: list[str], cursor: str | None, limit: int,
          *, page_links: dict | None = None) -> tuple[list[str], str | None]:
    limit = _limit(limit)
    digest = hashlib.sha256((signature + json.dumps(ordered_ids, ensure_ascii=False)).encode()).hexdigest()[:24]
    if cursor:
        if len(cursor) > 4096:
            raise ApiError(409, 'snapshot_expired', '刷新列表')
        try:
            payload = json.loads(base64.urlsafe_b64decode(cursor.encode()).decode())
        except (ValueError, json.JSONDecodeError) as exc:
            raise ApiError(409, "snapshot_expired", "刷新列表") from exc
        if (not isinstance(payload, dict) or payload.get("signature") != signature
                or not isinstance(payload.get("snapshot"), str)
                or type(payload.get("offset")) is not int or payload["offset"] < 0):
            raise ApiError(409, "snapshot_expired", "刷新列表")
        row = conn.execute("SELECT ids_json, signature FROM list_snapshot WHERE id = ?", (payload.get("snapshot"),)).fetchone()
        if row is None or row['signature'] != signature:
            raise ApiError(409, "snapshot_expired", "刷新列表")
        ids = json.loads(row["ids_json"])
        offset = payload["offset"]
    else:
        if len(ordered_ids) > limit and not conn.execute(
            "SELECT 1 FROM list_snapshot WHERE id = ?", (digest,),
        ).fetchone():
            conn.execute(
                "INSERT OR IGNORE INTO list_snapshot (id, signature, ids_json, created_at) VALUES (?, ?, ?, ?)",
                (digest, signature, json.dumps(ordered_ids), _stats_as_of(conn)),
            )
        ids = ordered_ids
        offset = 0
    chosen = ids[offset:offset + limit]
    next_offset = offset + len(chosen)

    def cursor_at(start):
        raw = json.dumps({"snapshot": digest if not cursor else payload["snapshot"], "offset": start, "signature": signature})
        return base64.urlsafe_b64encode(raw.encode()).decode()

    if page_links is not None and len(ids) > limit:
        # Keep numbered links on this snapshot, even when returning to its first page.
        last = (len(ids) - 1) // limit
        current = min(offset // limit, last)
        indexes = page_indexes(current, last)
        page_links.update(current=current + 1, previous=cursor_at((current - 1) * limit) if current else None,
                          pages=[(i + 1, cursor_at(i * limit)) for i in indexes])
    return chosen, cursor_at(next_offset) if next_offset < len(ids) else None


def _limit(limit: int) -> int:
    if limit < 1 or limit > 50:
        raise ApiError(422, "invalid_field", "每页数量要在 1 到 50 之间。", {"limit": "超出范围。"})
    return limit


def _stats_as_of(conn: sqlite3.Connection) -> str:
    fixture = conn.execute("SELECT value FROM meta WHERE key = 'stats_as_of'").fetchone()
    if fixture is not None:
        return fixture["value"]
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _published_news(conn: sqlite3.Connection, *, start: str | None = None,
                    end: str | None = None, kind: str = "all") -> list[sqlite3.Row]:
    return [
        row for row in conn.execute(
            """
            SELECT *
            FROM (
                SELECT *, COALESCE(edition_on, source_published_on, date(published_at, '+8 hours')) AS archive_on
                FROM news
                WHERE state = 'published' AND COALESCE(source_name, '') != '' AND COALESCE(source_url, '') != ''
            )
            WHERE (? IS NULL OR archive_on BETWEEN ? AND ?)
              AND (? = 'all' OR (id LIKE 'arxiv-%') = (? = 'papers'))
            ORDER BY archive_on DESC, (id LIKE 'arxiv-%'), published_at DESC, id ASC
            """,
            (start, start, end, kind, kind),
        )
        if news_source_href(row["source_url"])
    ]


def _news_public(conn: sqlite3.Connection, news_id: str) -> bool:
    row = conn.execute("SELECT state, source_name, source_url FROM news WHERE id = ?", (news_id,)).fetchone()
    return bool(row and row["state"] == "published" and row["source_name"] and news_source_href(row["source_url"]))


def news_source_href(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    safe = _safe_source_href(value)
    if safe and (not safe.startswith("/") or re.fullmatch(r"/sources/[A-Za-z0-9_-]+", safe)):
        return safe
    return None


def _news_date(value: str | None) -> str | None:
    return parse_time(value).astimezone(NEWS_TIMEZONE).date().isoformat() if value else None


def _news_item(row: sqlite3.Row, origin: str) -> dict:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "summary": row["summary"],
        "sourceName": row["source_name"],
        "publishedAt": row["published_at"],
        "publishedDate": _news_date(row["published_at"]),
        "archiveDate": row["edition_on"] or row["source_published_on"] or _news_date(row["published_at"]),
        "automatic": row["id"].startswith("arxiv-"),
        "imageUrl": row["image_url"],
        "publicUrl": f"{origin}/news/{row['slug']}",
    }


def _public_topics(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """
            SELECT t.*, c.slug AS community_slug, c.name AS community_name, c.visibility AS community_visibility, rc.kind AS research_contribution_kind
            FROM topics t
            JOIN communities c ON c.id = t.community_id
            LEFT JOIN topic_research_contributions rc ON rc.topic_id = t.id
            WHERE t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
            """
        )
    )


def _public_topic(conn: sqlite3.Connection, topic_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT t.*, c.slug AS community_slug, c.name AS community_name, c.visibility AS community_visibility, rc.kind AS research_contribution_kind
        FROM topics t
        JOIN communities c ON c.id = t.community_id
        LEFT JOIN topic_research_contributions rc ON rc.topic_id = t.id
        WHERE t.id = ? AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
        """,
        (topic_id,),
    ).fetchone()


def _public_floor(conn: sqlite3.Connection, topic_id: int, post_number: int | None) -> bool:
    if _public_topic(conn, topic_id) is None:
        return False
    if post_number is None:
        return True
    return conn.execute(
        "SELECT 1 FROM posts WHERE topic_id = ? AND post_number = ? AND state = 'published'",
        (topic_id, post_number),
    ).fetchone() is not None


def _rank_topics(conn: sqlite3.Connection):
    fixture = conn.execute("SELECT value FROM meta WHERE key = 'stats_as_of'").fetchone()
    frozen = parse_time(fixture["value"]) if fixture is not None else None
    now = datetime.now(UTC)
    rows = conn.execute(
        """
        SELECT t.id, t.state, t.visibility, t.last_public_activity_at, t.views, t.views_known,
               t.reply_count, t.like_count, c.visibility AS community_visibility
        FROM topics t
        JOIN communities c ON c.id = t.community_id
        WHERE t.exclude_from_hot = 0
        """
    )
    result = []
    for row in rows:
        activity = parse_time(row["last_public_activity_at"]) if row["last_public_activity_at"] else None
        # Keep the fixture ranking's historical convention without freezing stored timestamps.
        if frozen is not None and activity is not None and activity.tzinfo is not None and frozen < activity <= now:
            activity = frozen
        result.append(
            _RankView(
                id=row["id"],
                public_and_approved=row["state"] == "published"
                and row["visibility"] == "public"
                and row["community_visibility"] == "public",
                last_public_activity=activity,
                views=row["views"] if row["views_known"] else None,
                replies=row["reply_count"],
                likes=row["like_count"],
            )
        )
    return result


class _RankView:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def _sort_topics(topics: list[sqlite3.Row], sort: str) -> list[sqlite3.Row]:
    if sort not in {"new", "activity"}:
        raise ApiError(422, "invalid_field", "排序方式无效。", {"sort": "使用 new 或 activity。"})
    field = "published_at" if sort == "new" else "last_public_activity_at"
    ordered = sorted(topics, key=lambda row: row["id"])
    return sorted(ordered, key=lambda row: row[field] or "", reverse=True)


def _topic_summary(row: sqlite3.Row, origin: str, rank: int | None = None) -> dict:
    item = {
        "id": row["id"],
        "title": row["title"],
        "topicKind": row["topic_kind"],
        "communityId": row["community_id"],
        "communitySlug": row["community_slug"],
        "communityName": row["community_name"],
        "replyCount": row["reply_count"],
        "publishedAt": row["published_at"],
        "lastPublicActivityAt": row["last_public_activity_at"],
        "publicUrl": f"{origin}/discussions/{row['id']}",
        "problemUids": [],
    }
    if rank is not None:
        item["rank"] = rank
    if 'research_contribution_kind' in row.keys() and row['research_contribution_kind'] is not None:
        item['researchContributionKind'] = row['research_contribution_kind']
    # W8-13：高亮只输出受控色板内的值，历史或脏数据一律当作未高亮。
    if 'highlight' in row.keys() and row['highlight'] in {'amber', 'teal', 'indigo'}:
        item['highlight'] = row['highlight']
    return item


def _topic_problems(conn: sqlite3.Connection, topic_id: int) -> list[str]:
    from site_app.trial_editions import current, installed

    trial = installed(conn)
    return [
        row["problem_uid"]
        for row in conn.execute(
            "SELECT tp.problem_uid FROM topic_problems tp JOIN problems p ON p.problem_uid = tp.problem_uid "
            "LEFT JOIN archive_topic_link_state st ON st.problem_uid=tp.problem_uid AND st.topic_id=tp.topic_id "
            "WHERE tp.topic_id = ? AND COALESCE(st.state, 'visible') = 'visible' AND (tp.post_number IS NULL OR EXISTS ("
            "SELECT 1 FROM posts post WHERE post.topic_id=tp.topic_id "
            "AND post.post_number=tp.post_number AND post.state='published')) ORDER BY tp.problem_uid",
            (topic_id,),
        )
        if not trial or current(conn, row["problem_uid"]) is not None
    ]


def _topic_attachments(conn: sqlite3.Connection, topic_id: int) -> dict[int, list[dict]]:
    attachments: dict[int, list[dict]] = {}
    for item in conn.execute(
        "SELECT id, post_number, name, media_type, state, length(content) AS size FROM attachments "
        "WHERE topic_id=? ORDER BY id",
        (topic_id,),
    ):
        valid_id = bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", item["id"]))
        attachments.setdefault(item["post_number"], []).append({
            "id": item["id"], "name": item["name"], "mediaType": item["media_type"],
            "size": item["size"], "contentPath": f"/api/v1/attachments/{item['id']}/content",
            "_state": item["state"] if valid_id else 'invalid',
        })
    return attachments


def _negative_feedback_payload(conn: sqlite3.Connection, row: sqlite3.Row, viewer, cache: dict) -> dict:
    viewer_id = viewer['forum_user_id'] if viewer is not None and not viewer['closed'] else None
    key = ('negative-feedback', row['topic_id'], viewer_id)
    if key not in cache:
        records = conn.execute(
            "SELECT p.post_number,COUNT(f.user_id) AS count,COALESCE(MAX(f.user_id=?),0) AS mine "
            "FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
            "LEFT JOIN post_negative_feedback f ON f.topic_id=p.topic_id AND f.post_number=p.post_number "
            "WHERE p.topic_id=? AND p.state='published' AND t.state='published' "
            "AND t.visibility='public' AND c.visibility='public' GROUP BY p.post_number",
            (viewer_id, row['topic_id']),
        ).fetchall()
        cache[key] = {record['post_number']: record for record in records}
    record = cache[key].get(row['post_number'])
    if record is None:
        return {}
    result = {'negativeFeedbackCount': record['count']}
    if viewer_id is not None:
        result['negativeFeedbackByViewer'] = bool(record['mine'])
    return result


def _post_payload(conn: sqlite3.Connection, row: sqlite3.Row, origin: str, attachments: list[dict], viewer=None, *, reply_cache=None) -> dict:
    from site_app.inline_quotes import resolve_inline_quotes
    from site_app.anonymity import author_view, is_anonymous
    restricted = has_restricted(row['source_markdown'])
    reveal = visibility_policy(conn, viewer, row['topic_id'], row['author_id'], reply_cache=reply_cache)
    visible = not restricted or reveals_all(row['source_markdown'], reveal)
    source = row['source_markdown'] if visible else visible_post_source(
        conn, row['source_markdown'], reveal, row['topic_id'], row['post_number'], attachments)
    display = source
    anonymous = is_anonymous(row)
    return {
        "postId": row["id"],
        "topicId": row["topic_id"],
        "postNumber": row["post_number"],
        "version": row["version"],
        "correctionCount": row["correction_count"],
        "author": author_view(row["author_handle"], row["author_nickname"], anonymous),
        # W8-04：新增可选字段；旧客户端忽略它，默认语义（公开身份）不变。
        "anonymous": anonymous,
        "createdAt": row["created_at"],
        "sourceMarkdown": source,
        "blocks": resolve_inline_quotes(conn, parse_blocks(display), viewer, reply_cache=reply_cache),
        "attachments": [{key: value for key, value in item.items() if key != '_state'}
                        for item in attachments if item.get('_state', 'published') == 'published'] if visible else [],
        "likeCount": row["like_count"],
        **_negative_feedback_payload(conn, row, viewer, reply_cache if reply_cache is not None else {}),
        "quoteRef": _quote_ref(conn, row, origin, viewer, reply_cache=reply_cache),
        "publicUrl": _floor_url(origin, row["topic_id"], row["post_number"]),
    }


def public_attachment(conn: sqlite3.Connection, attachment_id: str, *, forum_ok: bool, viewer=None, include_content: bool = True) -> sqlite3.Row:
    if not forum_ok:
        raise ApiError(503, "forum_unavailable", "附件暂时不能核对，请稍后再试。")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", attachment_id):
        raise ApiError(404, "not_found", "附件已撤下或不存在。")
    content = 'a.content' if include_content else 'length(a.content) AS content_length'
    row = conn.execute(
        f"""SELECT a.name, a.media_type, {content}, p.source_markdown, p.author_id, p.topic_id FROM attachments a
           JOIN posts p ON p.topic_id = a.topic_id AND p.post_number = a.post_number
           JOIN topics t ON t.id = p.topic_id
           JOIN communities c ON c.id = t.community_id
           WHERE a.id = ? AND a.state = 'published' AND p.state = 'published'
             AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'""",
        (attachment_id,),
    ).fetchone()
    if row is not None and has_restricted(row['source_markdown']):
        policy = visibility_policy(conn, viewer, row['topic_id'], row['author_id'])
        for part in _restriction_spans(row['source_markdown']):
            if not policy.allows(part):
                raise ApiError(404, "not_found", "附件已撤下或不存在。")
    if row is None:
        raise ApiError(404, "not_found", "附件已撤下或不存在。")
    return row


def _quote_ref(conn: sqlite3.Connection, row: sqlite3.Row, origin: str, viewer=None, *, reply_cache=None) -> dict | None:
    if not row["quote_topic_id"] or not row["quote_post_number"]:
        return None
    target = conn.execute(
        """SELECT p.state, p.source_markdown, p.version, p.created_at, p.author_id, p.anonymous,
                  u.handle AS author_handle, u.nickname AS author_nickname
           FROM posts p JOIN users u ON u.forum_user_id = p.author_id
           WHERE p.topic_id = ? AND p.post_number = ?""",
        (row["quote_topic_id"], row["quote_post_number"]),
    ).fetchone()
    visible = bool(target and target["state"] == "published" and _public_topic(conn, row["quote_topic_id"]))
    excerpt = row["quote_excerpt"]
    source_version = row["quote_source_version"]
    source_changed = bool(visible and excerpt and (excerpt not in target["source_markdown"] or
                          (source_version is not None and source_version != target["version"])))
    source_unverified = bool(visible and excerpt and source_version is None and not source_changed)
    if not visible:
        reveal = False
    elif has_restricted(target['source_markdown']):
        reveal = visibility_policy(conn, viewer, row['quote_topic_id'], target['author_id'],
                                   reply_cache=reply_cache)
    else:
        reveal = True
    excerpt_allowed = bool(visible and excerpt and any(excerpt in part for part in visible_quote_segments(
        conn, target['source_markdown'], reveal, row['quote_topic_id'], row['quote_post_number'])))
    result = {
        "topicId": row["quote_topic_id"],
        "postNumber": row["quote_post_number"],
        "publicUrl": _floor_url(origin, row["quote_topic_id"], row["quote_post_number"]),
        "excerpt": excerpt if excerpt_allowed and not source_changed and not source_unverified else None,
        "state": "visible" if visible else "withdrawn",
    }
    if visible:
        from site_app.anonymity import author_view, is_anonymous
        result["author"] = author_view(target["author_handle"], target["author_nickname"], is_anonymous(target))
        result["createdAt"] = target["created_at"]
    if source_changed:
        result["sourceChanged"] = True
    elif source_unverified:
        result["sourceUnverified"] = True
    return result


def _problem_summary(conn: sqlite3.Connection, row: sqlite3.Row, origin: str) -> dict:
    status = derived_overall(conn, row["problem_uid"])
    return {
        "problemUid": row["problem_uid"],
        "title": row["title"],
        "overallStatus": status,
        "overallStatusLabel": OVERALL_LABELS[status],
        "publicUrl": f"{origin}/problems/{row['problem_uid']}",
    }


def _event_payload(row: sqlite3.Row) -> dict:
    event_types = {
        "author_claim": "作者主张", "formal_verification": "形式化核验",
        "overall_verification": "总体核验", "independent_review": "独立评审", "paper_acceptance": "论文接收", "retraction": "撤回",
    }
    scopes = {"overall": "原题总体", "special_case": "特例"}
    verification = {"submitted": "已提交，待核验", "accepted": "已接纳"}
    precisions = {"year": "年份", "month": "月份", "day": "日期"}
    return {
        "id": row["id"],
        "problemUid": row["problem_uid"],
        "type": row["event_type"],
        "occurredOn": format_occurred(row["occurred_on"], row["date_precision"]),
        "datePrecision": row["date_precision"],
        "scope": row["scope"],
        "statementRef": row["statement_ref"],
        "sourceTitle": row["source_title"],
        "sourceHref": row["source_href"],
        "verificationStatus": row["verification_status"],
        "supersedesId": row["supersedes_id"],
        "sortKey": _event_sort(row["occurred_on"], row["date_precision"]),
        "typeLabel": event_types.get(row["event_type"], f"其他事件（{row['event_type']}）"),
        "scopeLabel": scopes.get(row["scope"], f"其他范围（{row['scope']}）"),
        "verificationStatusLabel": verification.get(row["verification_status"], f"状态未识别（{row['verification_status']}）"),
        "datePrecisionLabel": precisions.get(row["date_precision"], "精度未注明"),
        "safeSourceHref": _safe_source_href(row["source_href"]),
    }


def _safe_source_href(value: str | None) -> str | None:
    if not value or value != value.strip() or "\\" in value or any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    if value.startswith("/"):
        return value if not value.startswith("//") else None
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() in {"http", "https"} and parsed.hostname and parsed.username is None and parsed.password is None:
            return value
    except ValueError:
        pass
    return None


def _event_sort(value: str, precision: str) -> str:
    if precision == "year":
        return f"{value[:4]}-00-00"
    if precision == "month":
        return f"{value[:7]}-00"
    return value[:10]


def _community(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    count = conn.execute(
        """
        SELECT COUNT(*) FROM topics
        WHERE community_id = ? AND state = 'published' AND visibility = 'public'
        """,
        (row["id"],),
    ).fetchone()[0]
    return {
        "id": row["id"],
        "slug": row["slug"],
        "group": row["group_name"],
        "name": row["name"],
        "description": row["description"],
        "forumCategoryId": row["forum_category_id"],
        "topicCount": count,
        "empty": count == 0,
    }


def _floor_url(origin: str, topic_id: int, post_number: int | None) -> str:
    if post_number is None:
        return f"{origin}/discussions/{topic_id}"
    return f"{origin}/discussions/{topic_id}#post-{post_number}"
