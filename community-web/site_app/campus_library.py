"""A member-only projection of the verified reading snapshot, separate from reviewed releases."""
from datetime import datetime
import json
from pathlib import Path
import re

from site_app.db import normalize_query
from site_app.campus_fields import FIELDS, keywords, related
from site_app.expert_store import admitted
from site_app.read_api import NEWS_TIMEZONE
from site_app.trial_editions import content_digest, roles_of

LABELS = {'': '全部题目', 'base': '原有题目', 'revision': '修订试读', 'added': '新增题目', 'candidate': '外部候选'}


class Library:
    def __init__(self, index):
        self.index = index
        self.text = {}
        self.revisions = {}
        self.sources = {}
        self.areas = {key:set() for key in FIELDS}
        pins = json.loads(Path(__file__).with_name('campus_revisions.json').read_bytes())
        for uid, row in index.items():
            ids = re.findall(r'https://arxiv\.org/abs/([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)(?![a-zA-Z0-9/])',
                             row['markdown'])
            self.sources[uid] = list(dict.fromkeys(ids))
            for area in related(row['msc']):
                self.areas[area].add(uid)
            self.text[uid] = normalize_query(' '.join([uid, row['key'], *row['msc'], keywords(row['msc']),
                                                        row['title'], row['markdown']]))
            if uid in pins and row['kind']=='existing':
                old, new, severity, count = pins[uid]
                if content_digest(row['title'], row['markdown']) == new:
                    self.revisions[uid] = dict(base=old, severity=severity, issues=count)

    def area_members(self, db, areas):
        from site_app.campus_fields import AREA_BY_CODE
        result = {area: self.areas[area].copy() for area in areas}
        for uid, code in db.execute('SELECT uid,code FROM trial_catalog_directions'):
            key = AREA_BY_CODE.get(code[:2])
            if key in result:
                result[key].add(uid)
        return result

    def area_uids(self, db, area):
        return self.area_members(db, [area])[area]

    def active(self, db):
        # A later correction or admission takes precedence, even if the ID did not change.
        return {uid for uid, checksum in db.execute(
            """SELECT r.uid,e.content_sha FROM trial_releases r JOIN trial_editions e USING(uid,version)
               WHERE r.review='pending'""")
                if uid in self.revisions and self.revisions[uid]['base']==checksum}

    def matching(self, db, query):
        term = normalize_query(query.strip('"'))
        msc = re.fullmatch(r'msc(?:2020)?[：: ]*([0-9]{2}(?:[a-z](?:[0-9]{2})?)?)', term)
        words = term.split()
        exact = 'op-2026-'+term if re.fullmatch('[0-9]{6}',term) else term
        by_id = exact in self.index or re.fullmatch(r'op-2026-\d{6}|candidate-[a-f0-9-]{36}',exact)
        released = {r[0] for r in db.execute('SELECT uid FROM trial_releases')}
        closed = admitted(db)
        for uid, row in self.index.items():
            if uid in closed or (uid in released) != (row['kind']=='existing'):
                continue
            if msc:
                if not any(c.casefold().startswith(msc[1]) for c in row['msc']):
                    continue
            elif (by_id and uid!=exact) or (not by_id and not all(w in self.text[uid] for w in words)):
                continue
            yield row

    def highlights(self, db):
        active = self.active(db)
        today = datetime.now(NEWS_TIMEZONE).date()
        options = [row for row in self.matching(db,'')
                   if row['kind']=='added' and row['grade']=='B']
        selected = options[today.toordinal() % len(options)] if options else None
        return dict(total=len(self.index), revised=len(active), pick=selected)


def station(db, library):
    roles = [('staff','站务'),('news_editor','新闻编辑'),('archive_editor','档案编辑'),
             ('archive_publisher','发布员')]
    users = [roles_of(r) for r in db.execute('SELECT roles FROM users WHERE closed=0 AND email_verified=1')]
    return dict(members=len(users), roles=[(label,sum(key in r for r in users)) for key,label in roles],
                total=len(library.index) if library else 0, revised=len(library.active(db)) if library else 0,
                admitted=len(admitted(db)) if library else 0)
