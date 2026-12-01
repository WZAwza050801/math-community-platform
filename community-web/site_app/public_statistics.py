"""Small public projections using the same visibility rules as reading pages."""
from site_app.floor_links import floor_path


def hot_replies(conn, topic_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT p.post_number,COUNT(l.user_id) AS likes FROM posts p "
        "JOIN users u ON u.forum_user_id=p.author_id "
        "JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
        "JOIN likes l ON l.topic_id=p.topic_id AND l.post_number=p.post_number "
        "WHERE p.topic_id=? AND p.post_number>1 AND p.state='published' "
        "AND t.state='published' AND t.visibility='public' AND c.visibility='public' "
        "GROUP BY p.id,p.post_number ORDER BY likes DESC,p.post_number ASC LIMIT 5", (topic_id,))
    return [{'postNumber': row['post_number'], 'likes': row['likes'],
             'href': floor_path(topic_id, row['post_number'])} for row in rows]


def public_statistics(conn, forum_ok: bool, *, include_research: bool = True) -> dict:
    communities = conn.execute("SELECT COUNT(*) FROM communities WHERE visibility='public'").fetchone()[0] if forum_ok else None
    problems = conn.execute('SELECT COUNT(*) FROM problems').fetchone()[0] if include_research else None
    return {'communities': communities, 'problems': problems}
