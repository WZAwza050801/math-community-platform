"""Validate a curated, isolated research dataset before enabling member access."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from site_app.research_aux_math_l188 import renderer_sha256


def _open(path):
    db = sqlite3.connect(Path(path).resolve(strict=True).as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    return db


def _digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def validate(index, editorial, audit, manifest, *, full_catalog=False):
    """Reject a full research index, mismatched draft, or stale candidate manifest."""
    try:
        paths = [Path(path).resolve(strict=True) for path in (index, editorial, audit)]
        if len(set(paths)) != 3 or Path(manifest).resolve(strict=True) in paths:
            raise ValueError('trial stores must be distinct')
        data = json.loads(Path(manifest).read_text(encoding='utf-8-sig'))
        items = data['items']
        expected_format = 'campus-trial-full-catalog-v1' if full_catalog else 'campus-trial-candidates-v1'
        if (data['format'] != expected_format or data['scope'] != 'internal_trial_candidate'
                or data['mathematics_reviewed'] is not False
                or data['screening_is_not_content_or_copyright_approval'] is not True
                or data['renderer_sha256'] != renderer_sha256()
                or not isinstance(items, list) or not 1 <= len(items) <= (30000 if full_catalog else 2000)
                or data['count'] != len(items)):
            raise ValueError('invalid manifest')
        by_uid = {item['uid']: item for item in items}
        if len(by_uid) != len(items) or not all(isinstance(uid, str) and uid for uid in by_uid):
            raise ValueError('invalid candidate IDs')
        selected = set(by_uid)
        with closing(_open(index)) as db, closing(_open(editorial)) as drafts, closing(_open(audit)) as checks:
            from site_app.expert_store import validated_extensions
            allowed = selected | (validated_extensions(db, selected, Path(index)) if full_catalog else set())
            if {r[0] for r in db.execute('SELECT problem_uid FROM problems')} != allowed:
                raise ValueError('problem set does not match manifest')
            if {r[0] for r in db.execute('SELECT uid FROM research_meta')} != allowed:
                raise ValueError('research index does not match manifest')
            if {r[0] for r in drafts.execute('SELECT uid FROM editorial')} != selected:
                raise ValueError('editorial set does not match manifest')
            if full_catalog:
                for table in ('trial_catalog_papers', 'trial_catalog_directions'):
                    if not {r[0] for r in db.execute(f'SELECT DISTINCT uid FROM {table}')} <= allowed:
                        raise ValueError('search metadata contains unselected records')
            for table, column in (('sources', 'problem_uid'), ('cards', 'problem_uid'),
                                  ('research_cards', 'canonical_uid'), ('research_events', 'uid'),
                                  ('research_macro_candidates', 'uid')):
                if any(uid not in selected for uid, in db.execute(f'SELECT DISTINCT {column} FROM {table}')):
                    raise ValueError('index contains unselected records')
            for table in ('editorial_history', 'editorial_machine_review', 'editorial_source_findings', 'editorial_source_macro'):
                if any(uid not in selected for uid, in drafts.execute(f'SELECT DISTINCT uid FROM {table}')):
                    raise ValueError('editorial contains unselected records')
            if {r[0] for r in checks.execute('SELECT uid FROM body_math_scan')} != selected:
                raise ValueError('audit set does not match manifest')
            hint_uids = {r[0] for r in checks.execute('SELECT uid FROM body_math_hints')}
            # Legacy non-full trial fixtures may omit the optional hint audit entirely.
            if not hint_uids <= selected or (full_catalog and hint_uids != selected):
                raise ValueError('audit set does not match manifest')
            if checks.execute('SELECT format,renderer_sha256 FROM scan_manifest').fetchall() != [
                    ('research-body-math-scan-l188-v1', renderer_sha256())]:
                raise ValueError('audit renderer mismatch')
            for uid, item in by_uid.items():
                row = db.execute('SELECT p.statement,m.review_state FROM problems p JOIN research_meta m ON m.uid=p.problem_uid WHERE p.problem_uid=?', (uid,)).fetchone()
                draft = drafts.execute('SELECT source_hash,draft_source_hash,markdown,status,revision,in_source FROM editorial WHERE uid=?', (uid,)).fetchone()
                scan = checks.execute('SELECT source_hash,draft_sha256,revision,fallbacks,warning FROM body_math_scan WHERE uid=?', (uid,)).fetchone()
                if (not row or not draft or row[1] != 'draft'
                        or draft[3] not in (('pending_review', 'draft') if full_catalog else ('pending_review',))
                        or draft[5] != 1 or _digest(row[0]) != item['source_sha256']
                        or draft[0] != item['source_sha256'] or draft[1] != item['source_sha256']
                        or _digest(draft[2]) != item['draft_sha256'] or draft[4] != item['revision']
                        or (not full_catalog and scan != (item['source_sha256'], item['draft_sha256'], item['revision'], 0, 0))):
                    raise ValueError('candidate content does not match manifest')
        return frozenset(selected)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        raise RuntimeError('Campus trial requires a matching isolated candidate dataset') from exc
