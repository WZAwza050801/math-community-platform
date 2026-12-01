"""Read source/version metadata for five unapproved candidates from the v53 backup."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from site_app.research_metadata_l188 import read_problem

root = Path(os.environ['LOCALAPPDATA']) / 'MathCommunityDemo/L184-tuesday-demo/verified-v53-source'
uids = ('op-2026-001622', 'op-2026-012700', 'op-2026-010430', 'op-2026-011346', 'op-2026-009931')
with sqlite3.connect((root / 'site.sqlite').resolve(strict=True).as_uri() + '?mode=ro', uri=True) as site, \
     sqlite3.connect((root / 'editorial.sqlite').resolve(strict=True).as_uri() + '?mode=ro', uri=True) as editorial, \
     sqlite3.connect((root / 'reviews.sqlite').resolve(strict=True).as_uri() + '?mode=ro', uri=True) as reviews:
    site.row_factory = editorial.row_factory = sqlite3.Row
    for uid in uids:
        row = site.execute('''SELECT p.statement,m.rep_card,m.source_status,c.source_url,c.source_license
                              FROM problems p JOIN research_meta m ON m.uid=p.problem_uid
                              JOIN research_cards c ON c.id=m.rep_card AND c.canonical_uid=m.uid
                              WHERE p.problem_uid=?''', (uid,)).fetchone()
        draft = editorial.execute('SELECT title,revision,status,source_hash,draft_source_hash FROM editorial WHERE uid=?', (uid,)).fetchone()
        if not row or not draft:
            raise ValueError(f'Missing candidate or draft: {uid}')
        metadata = read_problem(root / 'metadata.sqlite', uid, row['rep_card'], row['statement'])
        if not metadata:
            raise ValueError(f'Metadata source mismatch: {uid}')
        source_digest = hashlib.sha256(row['statement'].encode('utf-8')).hexdigest()
        if draft['source_hash'] != source_digest or draft['draft_source_hash'] != source_digest:
            raise ValueError(f'Draft source mismatch: {uid}')
        notes = reviews.execute('SELECT count(*) FROM research_reviews WHERE uid=?', (uid,)).fetchone()[0]
        print(json.dumps({'uid': uid, 'representative_card': row['rep_card'], 'title': draft['title'],
                          'source_status': row['source_status'], 'source_url': row['source_url'],
                          'source_license_field': row['source_license'], 'msc': metadata['card_msc'],
                          'draft_revision': draft['revision'], 'draft_status': draft['status'],
                          'source_sha256': source_digest, 'notes_in_backup': notes}, ensure_ascii=False))
