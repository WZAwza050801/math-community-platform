"""Campus news owns floor one. Editorial references in news.topic_id stay independent."""
from site_app.db import reindex_topic
from site_app.read_api import news_source_href


def initialize(conn):
    from site_app.news_mail import initialize as initialize_delivery
    initialize_delivery(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS news_threads(
        news_id TEXT PRIMARY KEY REFERENCES news(id),
        topic_id INTEGER UNIQUE NOT NULL REFERENCES topics(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS news_watches(
        news_id TEXT NOT NULL REFERENCES news(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
        PRIMARY KEY(news_id,user_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS news_subscriptions(
        user_id TEXT NOT NULL REFERENCES users(forum_user_id) ON DELETE CASCADE,
        field TEXT NOT NULL, PRIMARY KEY(user_id,field))""")
    conn.execute('CREATE INDEX IF NOT EXISTS news_subscriptions_field ON news_subscriptions(field,user_id)')
    sync(conn)


def sync(conn, news_id=None, *, notify_ids=()):
    # The feed CLI also runs against non-campus databases.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_threads'").fetchone():
        return
    rows = conn.execute("""SELECT n.*, m.topic_id AS thread FROM news n
        LEFT JOIN news_threads m ON m.news_id=n.id WHERE ? IS NULL OR n.id=? ORDER BY n.published_at,n.id""",
        (news_id, news_id)).fetchall()
    for row in rows:
        topic = row['thread']
        if not (row['state'] == 'published' and row['source_name'] and news_source_href(row['source_url'])):
            if topic:
                conn.execute("""UPDATE news_outbox SET status='cancelled',batch=NULL
                    WHERE news_id=? AND status IN ('pending','sending','failed')""", (row['id'],))
            if topic and conn.execute("""UPDATE topics SET visibility='news_withdrawn',version=version+1
                    WHERE id=? AND visibility='public'""", (topic,)).rowcount:
                reindex_topic(conn, topic)
            continue
        if topic is None:
            topic = _create(conn, row)
            if row['id'] in notify_ids:
                from site_app.news_subscriptions import notify
                notify(conn, row, topic)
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


def attach_activity(conn, items, user=None):
    """One query per archive page. Match the public floor count, excluding the opening."""
    from site_app.campus_inbox import local_time
    from site_app.floor_links import floor_path

    by_id = {item['id']: item for item in items}
    if not by_id:
        return
    ids = ','.join('?' for _ in by_id)
    actor = user['forum_user_id'] if user else None
    rows = conn.execute(f"""WITH activity AS (
        SELECT m.news_id,t.id AS topic,count(p.id) AS total,max(p.post_number) AS latest
        FROM news_threads m JOIN topics t ON t.id=m.topic_id
        JOIN communities c ON c.id=t.community_id
        JOIN posts first ON first.topic_id=t.id AND first.post_number=1 AND first.state='published'
        LEFT JOIN posts p ON p.topic_id=t.id AND p.post_number>1 AND p.state='published'
            AND EXISTS(SELECT 1 FROM users WHERE forum_user_id=p.author_id)
        WHERE m.news_id IN ({ids}) AND t.state='published' AND t.visibility='public' AND c.visibility='public'
        GROUP BY m.news_id,t.id)
        SELECT a.*,p.created_at,
            (SELECT count(*) FROM likes WHERE topic_id=a.topic AND post_number=1) AS likes,
            EXISTS(SELECT 1 FROM likes WHERE topic_id=a.topic AND post_number=1 AND user_id=?) AS liked,
            EXISTS(SELECT 1 FROM topic_bookmarks WHERE topic_id=a.topic AND user_id=?) AS saved,
            CASE WHEN p.anonymous THEN '匿名用户'
            WHEN u.closed THEN '已注销用户' ELSE u.nickname END AS sender
        FROM activity a LEFT JOIN posts p ON p.topic_id=a.topic AND p.post_number=a.latest
        LEFT JOIN users u ON u.forum_user_id=p.author_id""", (*by_id, actor, actor))
    for row in rows:
        item = by_id[row['news_id']]
        item['commentCount'] = row['total']
        item['actions'] = dict(topic=row['topic'], likes=row['likes'], liked=bool(row['liked']),
                               saved=bool(row['saved']), csrf=user['csrf'] if user else None)
        if row['latest']:
            item['lastReply'] = dict(href=floor_path(row['topic'], row['latest']), sender=row['sender'],
                                     when=local_time(row['created_at'], True), stamp=row['created_at'])


def watch(conn, news_id, actor, enabled):
    if enabled:
        conn.execute('INSERT INTO news_watches VALUES(?,?) ON CONFLICT DO NOTHING', (news_id, actor))
    else:
        conn.execute('DELETE FROM news_watches WHERE news_id=? AND user_id=?', (news_id, actor))
