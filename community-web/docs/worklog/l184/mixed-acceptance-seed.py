"""Create four synthetic topics and a real PDF in this card's isolated environment."""
import os
import sqlite3
from pathlib import Path

from PIL import Image, ImageDraw

folder = Path(os.environ['TEMP'])
database = folder / 'community-l184-mixed-acceptance-v1.sqlite'
pdf = folder / 'community-l184-mixed-acceptance-v1.pdf'
if not database.exists() or pdf.exists():
    raise SystemExit('Expected existing isolated database and a new PDF path')

image = Image.new('RGB', (600, 800), 'white')
ImageDraw.Draw(image).text((60, 80), 'Synthetic proof: x^2 + y^2 = z^2', fill='black')
with pdf.open('xb') as output:
    image.save(output, 'PDF', resolution=96.0)

with sqlite3.connect(database.as_uri() + '?mode=rw', uri=True) as db:
    assert db.execute('SELECT count(*) FROM topics WHERE id BETWEEN 5001 AND 5004').fetchone()[0] == 0
    assert db.execute("SELECT reply_premod FROM communities WHERE id='ht'").fetchone()[0] == 1
    db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")
    for topic_id in range(5001, 5005):
        db.execute("INSERT INTO topics (id,community_id,title,author_id,state,visibility,published_at,"
                   "last_public_activity_at,views,views_known,reply_count,like_count,version,topic_kind) "
                   "VALUES (?,'ht',?,'user-a','published','public','2026-11-29T00:00:00Z',"
                   "'2026-11-29T00:00:00Z',0,1,0,0,1,'discussion')",
                   (topic_id, f'合成混排验收 {topic_id}'))
        db.execute("INSERT INTO posts (id,topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                   "VALUES (?,?,1,'user-a','合成原帖，仅用于编辑器验收。','published','2026-11-29T00:00:00Z',1)",
                   (900000 + topic_id, topic_id))
print(f'Created four synthetic review topics and {pdf}')
