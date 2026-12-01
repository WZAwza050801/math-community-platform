"""Create, but never replace, the disposable cross-client compatibility fixture."""
import os
import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
temp = Path(os.environ['TEMP']).resolve()
parser = argparse.ArgumentParser()
parser.add_argument('destination', nargs='?', type=Path, default=temp / 'community-l184-mobile-compat-v1.sqlite')
db = parser.parse_args().destination.resolve()
if not db.is_relative_to(temp):
    parser.error('fixture destination must be inside the temporary directory')
subprocess.run([sys.executable, str(root / 'docs/worklog/l184/make-long-thread.py'), str(db), '--floors', '100'], check=True)
source = ('中文 **粗体** [color=red]颜色[/color] 行内 \\(x+1\\) 和金额 $100。 '
          ':emoji[compass-cat-wave]: [GitHub](https://github.com/example/repo) '
          '![示意图](https://example.test/graph.png) [bili]BV1GJ411x7h7?p=2[/bili]\n\n'
          '$$\\frac{1}{2}$$\n\n`$10`\n\n[replyview]秘密内容 MOBILE-SECRET[/replyview]')
with sqlite3.connect(db) as conn:
    conn.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='user-u'")
    conn.execute("UPDATE posts SET author_id='user-a',source_markdown=? WHERE topic_id=102 AND post_number=50", (source,))
    conn.execute("INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version) "
                 "VALUES (102,102,'user-u','仅待审的测试回复','pending','2026-11-29T00:00:00Z',1)")
