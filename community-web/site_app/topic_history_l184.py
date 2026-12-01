"""Author-bound snapshots created by this version; legacy snapshots have no trusted owner."""
import re

from site_app.errors import ApiError

PAGE_SIZE = 50


def topic_history(conn, user, topic_id, before):
    if not 1 <= topic_id <= 2**63 - 1:
        raise ApiError(404, 'not_found', '没有可以查看的修订历史。')
    post = conn.execute("SELECT t.title,t.state AS topic_state,p.id,p.version,p.source_markdown "
                        "FROM topics t JOIN communities c ON c.id=t.community_id "
                        "JOIN posts p ON p.topic_id=t.id AND p.post_number=1 AND p.author_id=t.author_id "
                        "WHERE t.id=? AND t.author_id=? AND t.visibility='public' AND c.visibility='public' "
                        "AND ((t.state='published' AND p.state='published') "
                        "OR (t.state IN ('pending','needs_revision') AND p.state='pending'))",
                        (topic_id, user['forum_user_id'])).fetchone()
    if post is None:
        raise ApiError(404, 'not_found', '没有可以查看的修订历史。')
    if before is not None and (not re.fullmatch(r'[1-9][0-9]{0,18}', before) or int(before) > 2**63 - 1):
        raise ApiError(422, 'invalid_field', '历史分页参数无效。')
    query = ("SELECT id,version,source_markdown,created_at FROM topic_author_revisions "
             "WHERE topic_id=? AND post_id=? AND author_id=?")
    params = [topic_id, post['id'], user['forum_user_id']]
    if before is not None:
        query += ' AND id<?'
        params.append(int(before))
    rows = conn.execute(query + ' ORDER BY id DESC LIMIT ?', (*params, PAGE_SIZE + 1)).fetchall()
    selected = rows[:PAGE_SIZE]
    return {
        'topicId': topic_id,
        'title': post['title'],
        'state': post['topic_state'],
        'current': {'version': post['version'], 'sourceMarkdown': post['source_markdown']},
        'items': [{'snapshotId': row['id'], 'version': row['version'], 'sourceMarkdown': row['source_markdown'],
                   'savedAt': row['created_at']} for row in selected],
        'nextBefore': selected[-1]['id'] if len(rows) > PAGE_SIZE else None,
    }
