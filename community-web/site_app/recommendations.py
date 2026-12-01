"""Public featured discussions and repeatable related recommendations."""
import hashlib


def public_features(conn, as_of: str) -> list[dict]:
    rows = conn.execute(
        "SELECT t.id,t.title,c.slug AS community_slug,c.name AS community_name,"
        "f.reason,f.source,f.rank FROM topic_features f JOIN topics t ON t.id=f.topic_id "
        "JOIN communities c ON c.id=t.community_id WHERE f.state='published' "
        "AND (f.starts_at IS NULL OR f.starts_at<=?) AND (f.ends_at IS NULL OR f.ends_at>?) "
        "AND t.state='published' AND t.visibility='public' AND c.visibility='public' "
        "ORDER BY f.rank,t.id", (as_of, as_of))
    return [dict(row) for row in rows]


def related_discussions(conn, topic_id: int, community_id: str, as_of: str, seed: int) -> list[dict]:
    candidates = {item['id']: item for item in public_features(conn, as_of) if item['id'] != topic_id}
    rows = conn.execute(
        "SELECT t.id,t.title,c.slug AS community_slug,c.name AS community_name "
        "FROM topics t JOIN communities c ON c.id=t.community_id "
        "WHERE t.community_id=? AND t.id!=? AND t.state='published' "
        "AND t.visibility='public' AND c.visibility='public'", (community_id, topic_id))
    for row in rows:
        item = dict(row)
        candidates.setdefault(item['id'], {**item, 'reason': '', 'source': '同专题讨论'})
    ordered = sorted(candidates.values(), key=lambda item: hashlib.sha256(
        f"{topic_id}:{item['id']}".encode('ascii')).digest())
    if not ordered:
        return []
    offset = seed % len(ordered)
    return (ordered[offset:] + ordered[:offset])[:3]
