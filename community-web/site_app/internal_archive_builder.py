"""Build a local-only research index from a consistent research snapshot.

This projection deliberately does not use the public archive importer: it includes
unreviewed and non-open records and must only be served by internal_archive.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from site_app.db import connect, init_db, reindex

ARXIV = re.compile(r'(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?\Z', re.I)


def safe_url(value: str | None) -> str:
    # Some source indexes append a human-readable locator after the URL.
    value = (value or '').strip().split(maxsplit=1)[0] if (value or '').strip() else ''
    parsed = urlsplit(value)
    return value if parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password else ''


def arxiv_url(value: str | None) -> str:
    return 'https://arxiv.org/abs/' + value if value and ARXIV.fullmatch(value) else ''


def build(snapshot: Path, target: Path) -> dict:
    snapshot = snapshot.resolve(strict=True)
    target = target.resolve()
    if snapshot == target or target.exists():
        raise ValueError('Target must be a new database separate from the research snapshot')
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(snapshot.as_uri() + '?mode=ro', uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute('PRAGMA query_only=ON')
        init_db(target)
        with closing(connect(target)) as dest:
            dest.executescript('''
                CREATE TABLE research_meta (uid TEXT PRIMARY KEY, rep_card TEXT, review_state TEXT, source_status TEXT,
                    statement_state TEXT, statement_mode TEXT, variant TEXT, rep_label TEXT, rep_paper_status TEXT, rep_flagged INTEGER);
                CREATE TABLE research_cards (id TEXT PRIMARY KEY, canonical_uid TEXT, statement TEXT, label TEXT,
                    paper_status TEXT, flagged INTEGER, source_title TEXT, source_url TEXT, source_year TEXT,
                    source_dataset TEXT, source_license TEXT, source_id TEXT);
                CREATE INDEX research_card_canonical ON research_cards(canonical_uid);
                CREATE TABLE research_events (id INTEGER PRIMARY KEY, uid TEXT, kind TEXT, year TEXT, source_card TEXT,
                    source_arxiv TEXT, source_url TEXT);
                CREATE INDEX research_event_uid ON research_events(uid);
                CREATE TABLE research_suggestions (card_id TEXT, canonical_uid TEXT, other_card TEXT, verdict TEXT, source TEXT);
                CREATE INDEX research_suggestion_card ON research_suggestions(card_id);
                CREATE TABLE research_macro_candidates (uid TEXT, arxiv TEXT, macro TEXT, definition TEXT,
                    PRIMARY KEY(uid, macro));
            ''')
            cards = source.execute('''SELECT p.id, p.canonical_uid, p.self_contained, p.label, p.paper_time_status,
                p.flag_for_human, p.arxiv_id, p.pub_year, p.msc_primary, pp.title AS paper_title,
                e.source_dataset, e.source_url, e.license, e.source_id
                FROM problems p LEFT JOIN papers pp ON pp.arxiv_id=p.arxiv_id
                LEFT JOIN external_card_meta e ON e.card_id=p.id ORDER BY p.id''').fetchall()
            by_id = {r['id']: r for r in cards}
            canonical = source.execute('''SELECT cp.canonical_uid, cp.rep_card_id, cp.review_state, cp.status,
                cp.msc_primary, s.statement_en, s.review_state AS statement_state, s.build_mode
                FROM canonical_problem cp LEFT JOIN canonical_statement s ON s.canonical_uid=cp.canonical_uid
                ORDER BY cp.canonical_uid''').fetchall()
            valid_uids = {r['canonical_uid'] for r in canonical}
            with dest:
                for row in canonical:
                    uid = row['canonical_uid']; rep = by_id.get(row['rep_card_id'])
                    if not rep or rep['canonical_uid'] != uid:
                        raise ValueError('Representative card does not point to canonical UID: ' + str(uid))
                    paper_title = (rep['paper_title'] or '').strip()
                    title = ('论文相关问题 · ' + paper_title) if paper_title else ('研究记录 · ' + uid)
                    if row['review_state'] == 'blocked': title = '【待复核】' + title
                    dest.execute('INSERT INTO problems VALUES (?,?,?,?,?,?,?,?)',
                        (uid, title, rep['self_contained'] or '原始索引缺少陈述，请核对代表题卡。', '',
                         'pending_verification', 'overall', None, json.dumps([row['msc_primary']] if row['msc_primary'] else [])))
                    dest.execute('INSERT INTO research_meta VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (uid, row['rep_card_id'], row['review_state'], row['status'], row['statement_state'], row['build_mode'], row['statement_en'],
                         rep['label'], rep['paper_time_status'], int(bool(rep['flag_for_human']))))
                source_count = 0
                source_seen = set()
                for row in cards:
                    uid = row['canonical_uid'] if row['canonical_uid'] in valid_uids else None
                    url = arxiv_url(row['arxiv_id']) or safe_url(row['source_url'])
                    title = (row['paper_title'] or '').strip() or (row['source_dataset'] or '').strip() or '来源待核对'
                    dest.execute('INSERT INTO research_cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                        (row['id'], uid, row['self_contained'] or '', row['label'], row['paper_time_status'],
                         int(bool(row['flag_for_human'])), title, url, str(row['pub_year'] or ''),
                         row['source_dataset'], row['license'], row['source_id']))
                    dest.execute('INSERT INTO cards VALUES (?,?,?)', (row['id'], uid, None if uid else '原库未关联规范问题'))
                    if uid and url and (uid, url) not in source_seen:
                        source_seen.add((uid, url)); source_count += 1
                        sid = 'index-' + hashlib.sha256((uid + '\0' + url).encode()).hexdigest()[:24]
                        locator = (str(row['pub_year']) if row['pub_year'] else '年份未提供') + '；研究索引记录，当前状态待核对'
                        dest.execute('INSERT INTO sources VALUES (?,?,?,?,?)', (sid, uid, title, locator, url))
                for row in source.execute('SELECT id,canonical_uid,event_type,year,source_card_id,source_arxiv_id,source_url FROM status_event'):
                    dest.execute('INSERT INTO research_events VALUES (?,?,?,?,?,?,?)',
                        (row['id'], row['canonical_uid'], row['event_type'], str(row['year'] or ''),
                         row['source_card_id'], row['source_arxiv_id'], safe_url(row['source_url']) or arxiv_url(row['source_arxiv_id'])))
                for table in ('canon_verdicts', 'canon_verdicts_2nd'):
                    for row in source.execute('SELECT a_id,b_id,verdict FROM ' + table):
                        a, b = by_id.get(row['a_id']), by_id.get(row['b_id'])
                        if not a or not b: continue
                        for orphan, other in ((a, b), (b, a)):
                            if not orphan['canonical_uid'] and other['canonical_uid'] in valid_uids:
                                dest.execute('INSERT INTO research_suggestions VALUES (?,?,?,?,?)',
                                    (orphan['id'], other['canonical_uid'], other['id'], row['verdict'], table))
                reindex(dest)
            counts = {table: dest.execute('SELECT count(*) FROM ' + table).fetchone()[0]
                      for table in ('problems', 'cards', 'sources', 'research_cards', 'research_events', 'research_suggestions')}
            counts['unlinked'] = dest.execute('SELECT count(*) FROM research_cards WHERE canonical_uid IS NULL').fetchone()[0]
            return counts
