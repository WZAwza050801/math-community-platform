"""Create one discussion area in an explicitly selected private research index."""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


COMMUNITY_ID = 'research-problems-l188'
COMMUNITY_SLUG = 'research-problems'
LOCAL_CATEGORY = 1880001


def bootstrap(path: Path) -> dict:
    with closing(sqlite3.connect(path.resolve(strict=True))) as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_meta'").fetchone():
            raise ValueError('Only an internal research index can be initialized')
        matches = db.execute('SELECT id,slug,forum_category_id FROM communities WHERE id=? OR slug=? OR forum_category_id=?',
                             (COMMUNITY_ID, COMMUNITY_SLUG, LOCAL_CATEGORY)).fetchall()
        if matches:
            if matches == [(COMMUNITY_ID, COMMUNITY_SLUG, LOCAL_CATEGORY)]:
                db.commit()
                return {'created': False, 'community': COMMUNITY_SLUG}
            raise ValueError('Research discussion area conflicts with an existing community')
        db.execute('''INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,
                     visibility,topic_premod,reply_premod,pinned_topic_ids)
                     VALUES(?,?,?,?,?,?,'public',0,0,'[]')''',
                   (COMMUNITY_ID, COMMUNITY_SLUG, '数学研究', '问题讨论', '围绕研究问题交流思路、审校来源与分享进展。', LOCAL_CATEGORY))
        db.commit()
        return {'created': True, 'community': COMMUNITY_SLUG}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='An explicitly selected private research website SQLite')
    args = parser.parse_args()
    print(bootstrap(args.path))


if __name__ == '__main__':
    main()
