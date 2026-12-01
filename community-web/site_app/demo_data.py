"""F1–F7 合成夹具。永久编号只赋给这里写明的对照，不猜测公开试样的编号。"""

from __future__ import annotations

AS_OF = "2026-11-24T08:00:00Z"
COMMON = "2026-11-24T07:00:00Z"
BOUNDARY = "2026-11-17T08:00:00Z"
OUTSIDE = "2026-11-17T07:59:59Z"
FIXTURE_PASSWORD = "fixture-password"
SENTINEL = "PRIVATE-FIXTURE-ONLY"
HIDDEN_TITLE = "HIDDEN-TITLE-113"
WITHDRAWN_TITLE = "WITHDRAWN-SECRET-TITLE"
FLOOR_SECRET = "FLOOR11-SECRET"

DEMO_ATTACHMENTS = [
    ("demo-image-1", "合成图示.png", "image/png", "synthetic-plot.png"),
    ("demo-pdf-1", "合成讲义.pdf", "application/pdf", "synthetic-note.pdf"),
]

PROOF = """这一楼公开讲解一个尚未核验的想法。

行内式子 \\( \\sum_{i=1}^{n} a_i \\) 仍需紧性假设。

$$
\\begin{pmatrix} a_{11} & a_{12} & a_{13} & a_{14} & a_{15} & a_{16} & a_{17} & a_{18} & a_{19} & a_{20} \\\\ b_{11} & b_{12} & b_{13} & b_{14} & b_{15} & b_{16} & b_{17} & b_{18} & b_{19} & b_{20} \\end{pmatrix}
$$

无法渲染的式子：

$$
\\badcommand{x}
$$

报名费是 $100，这里应保持金额原文。

代码 `card_uid` 不是公式。

```
status = "pending"
```

相关问题见 [Q-A](/problems/Q-A)，来源见 [合成讲义](/sources/source-01)。
"""


def build_demo() -> dict:
    users = [
        _user("user-a", "lin-an", "lin.an@campus.example", "林安", True, True, ["member"]),
        _user("user-b", "qiao-bei", "qiao.bei@outside.example", "乔北", True, False, ["member"]),
        _user("user-u", "wei-wei", "wei.wei@campus.example", "魏未", False, True, ["member"]),
        _user("user-s1", "shen-yi", "s1@campus.example", "沈一事", True, True, ["member", "staff"]),
        _user("user-s2", "shen-er", "s2@campus.example", "沈二事", True, True, ["member", "staff"]),
        _user("user-e", "jiang-he", "e@campus.example", "江禾", True, True, ["member", "news_editor"]),
        _user(
            "user-r",
            "ruan-dang",
            "r@campus.example",
            "阮档",
            True,
            True,
            ["member", "archive_editor", "overall_verifier"],
        ),
    ]
    communities = [
        {
            "id": "nt",
            "slug": "number-theory",
            "group_name": "代数与数论",
            "name": "数论",
            "description": "讨论整数与数域上的公开问题。",
            "forum_category_id": 11,
            "visibility": "public",
            "topic_premod": 1,
            "reply_premod": 0,
            "pinned_topic_ids": [101],
        },
        {
            "id": "ht",
            "slug": "homotopy",
            "group_name": "几何与拓扑",
            "name": "同调与同伦",
            "description": "讨论同调群、同伦和它们的计算例子。",
            "forum_category_id": 12,
            "visibility": "public",
            "topic_premod": 1,
            "reply_premod": 1,
            "pinned_topic_ids": [],
        },
        {
            "id": "empty",
            "slug": "empty-seminar",
            "group_name": "研讨",
            "name": "空专题",
            "description": "这个专题还没有公开主题。",
            "forum_category_id": 13,
            "visibility": "public",
            "topic_premod": 1,
            "reply_premod": 0,
            "pinned_topic_ids": [],
        },
        {
            "id": "staff",
            "slug": "staff-room",
            "group_name": "站务",
            "name": "站务内部",
            "description": "仅站务可见。",
            "forum_category_id": 99,
            "visibility": "staff",
            "topic_premod": 1,
            "reply_premod": 1,
            "pinned_topic_ids": [],
        },
    ]
    topics = []
    for topic_id in range(101, 113):
        topics.append(
            _topic(
                topic_id,
                "ht" if topic_id == 105 else "nt",
                _title(topic_id),
                BOUNDARY if topic_id == 112 else COMMON,
            )
        )
    topics[0]["views"] = 99
    topics[0]["published_at"] = "2026-11-20T08:00:00Z"
    topics[1]["replies"] = 9
    topics[2]["likes"] = 9
    topics[3]["likes"] = 9
    topics.append(
        _topic(
            113,
            "nt",
            HIDDEN_TITLE,
            COMMON,
            state="published",
            visibility="hidden",
            views=10000,
            replies=10000,
            likes=10000,
            private_note=SENTINEL,
        )
    )
    topics.append(
        _topic(
            114,
            "nt",
            "七天窗口外一秒的高分帖",
            OUTSIDE,
            views=1000,
            replies=1000,
            likes=1000,
        )
    )
    topics.append(
        _topic(
            115,
            "nt",
            "未审主题不入榜",
            COMMON,
            state="pending",
            views=500,
            replies=500,
            likes=500,
            private_note=SENTINEL,
        )
    )
    topics.append(
        _topic(
            116,
            "nt",
            "计数缺失的主题",
            COMMON,
            views=None,
            views_known=0,
            replies=0,
            likes=0,
        )
    )
    posts = _posts()
    return {
        "as_of": AS_OF,
        "password": FIXTURE_PASSWORD,
        "users": users,
        "communities": communities,
        "topics": topics,
        "posts": posts,
        "problems": [
            {
                "problem_uid": "Q-A",
                "title": "紧性条件下的数论极值",
                "statement": "设 K 为数域。在紧性假设下，是否存在只依赖判别式的上界？此题为合成档案，永久编号是 Q-A。",
                "assumptions": "紧性假设",
                "overall_status": "pending_verification",
                "scope_kind": "overall",
                "parent_uid": None,
                "classifications": ["11N99"],
            },
            {
                "problem_uid": "Q-B",
                "title": "Q-A 的有限域特例",
                "statement": "只考虑有限域上的对应陈述。核验这个特例不会把原题标成已解决。",
                "assumptions": "有限域",
                "overall_status": "pending_verification",
                "scope_kind": "special_case",
                "parent_uid": "Q-A",
                "classifications": ["11T99"],
            },
        ],
        "aliases": [{"alias": "Q-OLD", "problem_uid": "Q-A"}],
        "sources": [
            {
                "id": "source-01",
                "problem_uid": "Q-A",
                "title": "合成讲义：紧性假设笔记",
                "locator": "第 2 节",
                "href": "/sources/source-01",
            },
            {
                "id": "source-02",
                "problem_uid": "Q-B",
                "title": "特例说明",
                "locator": "第 1 节",
                "href": "/sources/source-02",
            },
            {
                "id": "source-bulletin",
                "problem_uid": None,
                "title": "学院布告",
                "locator": "2026-11-18",
                "href": "/sources/source-bulletin",
            },
        ],
        "events": [
            {
                "id": "E1",
                "problem_uid": "Q-A",
                "event_type": "author_claim",
                "occurred_on": "2024",
                "date_precision": "year",
                "scope": "overall",
                "statement_ref": "Q-A 原题",
                "source_title": "作者在第 3 楼的公开讲解",
                "source_href": "/discussions/102#post-3",
                "verification_status": "submitted",
                "supersedes_id": None,
                "contributor_handle": "lin-an",
                "affects_overall": 0,
                "is_public": 1,
            },
            {
                "id": "E2",
                "problem_uid": "Q-B",
                "event_type": "formal_verification",
                "occurred_on": "2025-06",
                "date_precision": "month",
                "scope": "special_case",
                "statement_ref": "Q-B 特例",
                "source_title": "特例说明",
                "source_href": "/sources/source-02",
                "verification_status": "accepted",
                "supersedes_id": None,
                "contributor_handle": "ruan-dang",
                "affects_overall": 0,
                "is_public": 1,
            },
            {
                "id": "E3",
                "problem_uid": "Q-B",
                "event_type": "retraction",
                "occurred_on": "2025-06-18",
                "date_precision": "day",
                "scope": "special_case",
                "statement_ref": "Q-B 特例",
                "source_title": "撤回 E2 的依据",
                "source_href": "/sources/source-02",
                "verification_status": "accepted",
                "supersedes_id": "E2",
                "contributor_handle": "ruan-dang",
                "affects_overall": 0,
                "is_public": 1,
            },
        ],
        "news": [
            {
                "id": "news-demo-01",
                "slug": "news-demo-01",
                "title": "学院简讯：数论讨论进入第三楼",
                "summary": "一篇合成新闻，链到永久编号 Q-A 与讨论 102 的第 3 楼。",
                "body": "读者可以从这篇简讯走到原文、问题档案和讨论第 3 楼，再原路返回。",
                "source_name": "学院数学通讯（合成）",
                "source_url": "/sources/source-01",
                "byline": "江禾",
                "published_at": "2026-11-20T08:00:00Z",
                "state": "published",
                "image_url": "/static/lead.svg",
                "problem_uids": ["Q-A"],
                "topic_id": 102,
                "post_number": 3,
            },
            {
                "id": "news-plain",
                "slug": "news-plain",
                "title": "Number Theory Bulletin",
                "summary": "无图短讯，只报告研讨室临时调整。",
                "body": "这篇稿件没有图片，也没有关联问题。",
                "source_name": "学院布告",
                "source_url": "/sources/source-bulletin",
                "byline": "江禾",
                "published_at": "2026-11-18T08:00:00Z",
                "state": "published",
                "image_url": None,
                "problem_uids": [],
                "topic_id": None,
                "post_number": None,
            },
            {
                "id": "news-withdrawn",
                "slug": "news-withdrawn",
                "title": WITHDRAWN_TITLE,
                "summary": SENTINEL,
                "body": SENTINEL,
                "source_name": "不应公开",
                "source_url": "/sources/source-01",
                "byline": "江禾",
                "published_at": "2026-11-01T08:00:00Z",
                "state": "withdrawn",
                "image_url": None,
                "problem_uids": [],
                "topic_id": None,
                "post_number": None,
            },
            {
                "id": "news-draft",
                "slug": "news-draft",
                "title": "待编草稿不公开",
                "summary": SENTINEL,
                "body": "缺来源时不能发布。",
                "source_name": None,
                "source_url": None,
                "byline": "江禾",
                "published_at": None,
                "state": "draft",
                "image_url": None,
                "problem_uids": [],
                "topic_id": None,
                "post_number": None,
            },
        ],
        "cards": [
            {"card_uid": "CARD-QA-1", "problem_uid": "Q-A", "isolation_reason": None},
            {"card_uid": "CARD-QA-2", "problem_uid": "Q-A", "isolation_reason": None},
            {"card_uid": "CARD-ORPHAN", "problem_uid": None, "isolation_reason": "无核准的永久编号对照"},
        ],
        "links": [{"problem_uid": "Q-A", "topic_id": 102, "post_number": 3}],
    }


def _user(forum_user_id, handle, email, nickname, verified, campus, roles) -> dict:
    return {
        "forum_user_id": forum_user_id,
        "handle": handle,
        "email": email,
        "nickname": nickname,
        "bio": "合成账号，用于跨端验收。",
        "research_areas": ["数论"] if "a" in forum_user_id else [],
        "campus_eligible": 1 if campus else 0,
        "campus_badge_visible": 1 if campus and verified else 0,
        "email_verified": 1 if verified else 0,
        "roles": roles,
        "trust_base": 10,
        "private_note": SENTINEL,
    }


def _topic(topic_id, community_id, title, activity, **extra) -> dict:
    row = {
        "id": topic_id,
        "community_id": community_id,
        "title": title,
        "author_id": "user-a",
        "state": "published",
        "visibility": "public",
        "published_at": activity,
        "last_public_activity_at": activity,
        "views": 0,
        "views_known": 1,
        "replies": 0,
        "likes": 0,
        "version": 1,
        "intent_id": None,
        "private_note": None,
    }
    row.update(extra)
    return row


def _title(topic_id: int) -> str:
    names = {
        101: "数论讨论：计数与高度",
        102: "紧性假设是否还能省去",
        103: "公开笔记：零点分布",
        104: "另一则零点笔记",
        105: "同调群计算的公开笔记",
        112: "七天边界上的笔记",
    }
    return names.get(topic_id, f"公开讨论 {topic_id}")


def _posts() -> list[dict]:
    posts = []
    for topic_id in list(range(101, 113)) + [114, 116]:
        if topic_id == 102:
            continue
        posts.append(_post(topic_id, 1, "user-a", "这是公开的开篇。", COMMON))
    posts.append(_post(102, 1, "user-a", "开篇：我们把问题指到永久编号 Q-A。", COMMON))
    posts.append(_post(102, 2, "user-b", "第 2 楼先记下质疑的位置。", COMMON))
    posts.append(_post(102, 3, "user-a", PROOF, "2026-11-23T08:00:00Z"))
    for number in range(4, 11):
        posts.append(_post(102, number, "user-b", f"第 {number} 楼是公开短回复。", COMMON))
    posts.append(
        _post(
            102,
            11,
            "user-a",
            f"已撤下的楼层正文 {FLOOR_SECRET} {SENTINEL}",
            COMMON,
            state="withdrawn",
        )
    )
    posts.append(_post(113, 1, "user-a", SENTINEL, COMMON, state="withdrawn"))
    posts.append(_post(115, 1, "user-a", f"待审正文 {SENTINEL}", COMMON, state="pending"))
    return posts


def _post(topic_id, number, author, markdown, created, state="published") -> dict:
    return {
        "id": topic_id * 100 + number,
        "topic_id": topic_id,
        "post_number": number,
        "author_id": author,
        "source_markdown": markdown,
        "state": state,
        "created_at": created,
        "quote_topic_id": None,
        "quote_post_number": None,
        "quote_excerpt": None,
        "version": 1,
        "intent_id": None,
    }
