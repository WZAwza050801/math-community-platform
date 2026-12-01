"""手册 A1：十大热帖。调用方传入统计时点。"""

from __future__ import annotations

from datetime import datetime, timedelta
from math import log1p


def top_ten(topics, as_of: datetime) -> list[int]:
    return ranked_topics(topics, as_of, days=7)


def ranked_topics(topics, as_of: datetime, *, days: int) -> list[int]:
    earliest = as_of - timedelta(days=days)
    ranked = []
    for topic in topics:
        if not topic.public_and_approved:
            continue
        if topic.last_public_activity is None:
            continue
        if not earliest <= topic.last_public_activity <= as_of:
            continue
        counts = (topic.views, topic.replies, topic.likes)
        if any(type(value) is not int or value < 0 for value in counts):
            continue
        score = (
            0.20 * log1p(topic.views)
            + 0.50 * log1p(topic.replies)
            + 0.30 * log1p(topic.likes)
        )
        ranked.append((-score, -topic.last_public_activity.timestamp(), topic.id))
    return [topic_id for _, _, topic_id in sorted(ranked)[:10]]
