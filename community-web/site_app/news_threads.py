"""Campus news owns floor one. Editorial references in news.topic_id stay independent."""
from site_app.db import reindex_topic
from site_app.read_api import news_source_href


def initialize(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS news_threads(
        news_id TEXT PRIMARY KEY REFERENCES news(id),
        topic_id INTEGER UNIQUE NOT NULL REFERENCES topics(id))""")
    sync(conn)


def sync(conn, news_id=None):
    # The feed CLI also runs against non-campus databases.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_threads'").fetchone():
        return
    rows = conn.execute("""SELECT n.*, m.topic_id AS thread FROM news n
        LEFT JOIN news_threads m ON m.news_id=n.id WHERE ? IS NULL OR n.id=? ORDER BY n.published_at,n.id""",
        (news_id, news_id)).fetchall()
    for row in rows:
        topic = row['thread']
        if not (row['state'] == 'published' and row['source_name'] and news_source_href(row['source_url'])):
            if topic and conn.execute("""UPDATE topics SET visibility='news_withdrawn',version=version+1
                    WHERE id=? AND visibility='public'""", (topic,)).rowcount:
                reindex_topic(conn, topic)
            continue
        if topic is None:
            topic = _create(conn, row)
        else:
            # Never undo moderation, locking or an independent visibility change.
            changed = conn.execute("""UPDATE topics SET title=?,version=version+1,
                visibility=CASE WHEN visibility='news_withdrawn' THEN 'public' ELSE visibility END
                WHERE id=? AND (title<>? OR visibility='news_withdrawn')""",
                (row['title'], topic, row['title'])).rowcount
            edited = conn.execute("""UPDATE posts SET source_markdown=?,version=version+1
                WHERE topic_id=? AND post_number=1 AND source_markdown<>?""",
                (row['body'], topic, row['body'])).rowcount
            if not (changed or edited):
                continue
        reindex_topic(conn, topic)


def _create(conn, row):
    # Closed attribution only. No login, permissions or impersonation of an editor.
    conn.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,closed)
        VALUES('system:news','mathesis.news','news@system.invalid','!','数学新闻',1)
        ON CONFLICT(forum_user_id) DO NOTHING""")
    conn.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,
        visibility,topic_premod,reply_premod) VALUES('campus-news','campus-news','数学社区',
        '数学新闻','讨论数学新闻、论文与研究进展。',-1,'public',0,0) ON CONFLICT(id) DO NOTHING""")
    stamp = row['published_at']
    topic = conn.execute("""INSERT INTO topics(community_id,title,author_id,state,visibility,published_at,
        last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind)
        VALUES('campus-news',?,'system:news','published','public',?,?,0,1,0,0,1,'discussion')""",
        (row['title'], stamp, stamp)).lastrowid
    conn.execute("""INSERT INTO posts(topic_id,post_number,author_id,source_markdown,state,created_at,version)
        VALUES(?,1,'system:news',?,'published',?,1)""", (topic, row['body'], stamp))
    conn.execute('INSERT INTO news_threads(news_id,topic_id) VALUES(?,?)', (row['id'], topic))
    return topic
