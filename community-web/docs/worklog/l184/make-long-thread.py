"""Create a disposable long-thread database; never opens an existing path."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from site_app.db import connect, init_db, reindex, seed_demo


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path)
    parser.add_argument('--floors', type=int, default=1000)
    parser.add_argument('--topics', type=int, default=0)
    parser.add_argument('--long-name', action='store_true')
    parser.add_argument('--pin-extras', action='store_true')
    parser.add_argument('--media', action='store_true')
    args = parser.parse_args()
    if not 70 <= args.floors <= 10000:
        parser.error('--floors must be between 70 and 10000')
    if not 0 <= args.topics <= 100:
        parser.error('--topics must be between 0 and 100')
    if args.pin_extras and args.topics < 2:
        parser.error('--pin-extras requires at least two extra topics')
    if args.media and args.topics < 4:
        parser.error('--media requires at least four extra topics')
    path = args.destination.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    init_db(path)
    with connect(path) as db:
        seed_demo(db)
        if args.long_name:
            db.execute("UPDATE communities SET name=? WHERE id='empty'",
                       ('这是一个用于检验窄屏换行与键盘访问的特别长数学专题名称',))
        next_id = db.execute('SELECT COALESCE(MAX(id),0)+1 FROM posts').fetchone()[0]
        for number in range(12, args.floors + 1):
            state = 'withdrawn' if number == 57 else 'published'
            source = f'合成长帖第 {number} 楼。' if state == 'published' else '撤回的合成正文不可公开'
            if number == 50:
                source = '公开说明 [replyview]合成的受限正文[/replyview]'
            db.execute('INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) '
                       'VALUES (?,102,?,?,?,?,?,1)',
                       (next_id, number, 'user-a' if number % 2 else 'user-b', source, state, '2026-11-28T10:00:00Z'))
            next_id += 1
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                   "VALUES (?,102,?,'user-b','合成待审正文不可公开','pending','2026-11-28T10:00:00Z',1)",
                   (next_id, args.floors + 1))
        db.execute("UPDATE topics SET reply_count=(SELECT COUNT(*)-1 FROM posts WHERE topic_id=102 AND state='published') WHERE id=102")
        for index in range(args.topics):
            topic_id = 300 + index
            db.execute("""INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,
              last_public_activity_at,views,views_known,reply_count,like_count,version,intent_id,topic_kind)
              SELECT ?, 'nt', ?, author_id, 'published', 'public', '2026-11-28T00:00:00Z', ?,
              0, 1, 0, 0, 1, NULL, ? FROM topics WHERE id=102""",
              (topic_id, f'合成讨论 {topic_id}', f'2026-11-{1 + index % 28:02}T00:00:00Z',
               'proof_attempt' if index % 2 == 0 else 'discussion'))
            next_id += 1
            db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                       "VALUES (?, ?, 1, 'user-a', ?, 'published', '2026-11-28T00:00:00Z', 1)",
                       (next_id, topic_id, f'合成讨论 {topic_id} 的正文'))
        if args.pin_extras:
            db.execute("UPDATE communities SET pinned_topic_ids='[300,301]' WHERE id='nt'")
        if args.media:
            db.execute("UPDATE posts SET source_markdown='[replyview]合成受限图片[/replyview]' WHERE topic_id=301 AND post_number=1")
            db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=302 AND post_number=1")
            for index in range(args.topics):
                if index % 2 and index not in (1, 3):
                    continue
                topic_id = 300 + index
                db.execute("INSERT INTO attachments (id,topic_id,post_number,name,media_type,content,state) "
                           "SELECT ?,?,1,'合成图.png','image/png',content,? FROM attachments WHERE id='demo-image-1'",
                           (f'fixture-image-{topic_id}', topic_id, 'withdrawn' if index == 3 else 'published'))
        reindex(db)
    print(f'{path}: topic=102 floors={args.floors}, withdrawn=11,57, pending={args.floors + 1}, extra_topics={args.topics}')


if __name__ == '__main__':
    main()
