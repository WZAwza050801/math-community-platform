"""Idempotent campus provisioning and arXiv metadata import for the selected trial database."""
import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

from site_app.campus_fields import AREAS
from site_app.db import connect
from site_app.news_feed import LOOKBACK_DAYS, NEWS_TIMEZONE, fill_editions, parse_feed

LIMIT = 12


def setup(db):
    template = db.execute("SELECT topic_premod,reply_premod FROM communities WHERE slug='research-problems' AND visibility='public'").fetchone()
    if template is None:
        raise ValueError("Missing trial discussion area")
    added = []
    for number,(slug,(label,subjects)) in enumerate(AREAS.items(), start=1880101):
        key = 'campus-msc-' + slug
        current = db.execute("SELECT id,slug FROM communities WHERE id=? OR slug=? OR forum_category_id=?",
                             (key,slug,number)).fetchall()
        if current:
            if len(current)!=1 or tuple(current[0])!=(key,slug):
                raise ValueError('Community conflict: '+slug)
            continue
        db.execute("""INSERT INTO communities(id,slug,group_name,name,description,forum_category_id,
                     visibility,topic_premod,reply_premod) VALUES(?,?,'研究方向',?,?,?,'public',?,?)""",
                   (key, slug, label, '、'.join(list(subjects.values())[:5])+'。', number, *template))
        added.append(slug)
    return added


class Edition:
    def __init__(self, data, today):
        if not 0 < len(data) <= 2_000_000 or b'<!DOCTYPE' in data.upper():
            raise ValueError('Invalid feed')
        self.items = defaultdict(list)
        for delta in range(LOOKBACK_DAYS+1):
            day = today - timedelta(days=delta)
            for item in parse_feed(data, day):
                if len(item.title)>200 or any(len(name)>180 for name in item.authors):
                    continue
                self.items[day].append(item)
        if not self.items:
            raise ValueError('No recent mathematics submissions')

    def papers(self, day):
        return self.items.get(day, [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('database',type=Path)
    parser.add_argument('--setup',action='store_true',help='Create missing campus subject areas')
    args = parser.parse_args()
    path = args.database.resolve(strict=True)
    day = datetime.now(NEWS_TIMEZONE).date()
    source = Edition(sys.stdin.buffer.read(2_000_001), day)
    with closing(connect(path)) as db, db:
        if not db.execute('SELECT 1 FROM trial_releases LIMIT 1').fetchone():
            raise ValueError('Not a trial database')
        if args.setup:
            db.execute('BEGIN IMMEDIATE')
            print('New areas:', json.dumps(setup(db)))
    print(json.dumps(fill_editions(path, source, day, day, LIMIT)))


if __name__ == '__main__':
    main()
