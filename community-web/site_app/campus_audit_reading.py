"""Version-pinned, read-only AI drafts in the authenticated campus trial."""
from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from urllib.parse import urlencode

from fastapi import HTTPException, Request

from site_app.main import _conn, _page
from site_app.research_access_l184 import enabled, may_read_candidates

PATH = '/audit-problems/'
SNAPSHOT = 'audit-reading-1090.json'
SHA256 = 'd3f8b349cc361ee5ab46299347f02de7227a1b7aa30b53be26b6bcbf53f7c318'
PLAN_SHA256 = '282eeddeb963431bf80f90d71fb811a90040aeaa6547826845771c68df8f37e9'
GRADES = {'B': '少量待补', 'C': '重要缺口', 'D': '来源严重不足', 'E': '疑误或冲突'}
KINDS = {'added': '新增题目', 'existing': '原有题目', 'candidate': '外部候选'}
SIZE = 30


def _append_batches(folder, index):
    """Each linked file contains exactly one sealed batch from the frozen continuation."""
    if not folder.exists():
        return
    plan = (folder / 'uids.txt').read_bytes()
    if hashlib.sha256(plan).hexdigest() != PLAN_SHA256:
        raise ValueError('Unexpected continuation schedule')
    scheduled = plan.decode('ascii').splitlines()
    previous = SHA256
    fields = {'uid', 'key', 'title', 'msc', 'grade', 'checked', 'markdown', 'kind', 'batch', 'pending'}
    for batch, path in enumerate(sorted(folder.glob('b*.json')), 54):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if path.is_symlink() or batch > 100 or path.name != f'b{batch:03}-{digest}.json':
            raise ValueError('Unbound or out-of-order reading batch')
        payload = json.loads(raw)
        items = payload['rows']
        if (payload['previous'] != previous or payload['batch'] != batch or len(items) != 20
                or not re.fullmatch('[a-f0-9]{64}', payload['checkpoint'])
                or not re.fullmatch('[a-f0-9]{64}', payload['receipt'])):
            raise ValueError('Invalid reading receipt')
        for number, row in enumerate(items, (batch - 1) * 20 + 1):
            if (set(row) != fields or row['uid'] != scheduled[number - 1061] or row['uid'] in index
                    or row['key'] != str(number) or row['batch'] != batch or row['kind'] != 'added'
                    or row['grade'] not in GRADES or not isinstance(row['pending'], list)
                    or not isinstance(row['msc'], list) or not row['msc']
                    or not all(isinstance(v, str) and v.strip() for v in (
                        row['title'], row['markdown'], row['checked'], *row['msc'], *row['pending']))):
                raise ValueError('Unexpected reading row')
            index[row['uid']] = row
        previous = digest


def _load(path, original):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('Unexpected reading snapshot')
    items = json.loads(data)
    index = {r['uid']: r for r in items}
    existing = {r['uid'] for r in items if r['kind'] == 'existing'}
    if len(items) != len(index) or existing != original:
        raise ValueError('Inconsistent campus reading catalog')
    _append_batches(path.with_name('audit-batches'), index)
    return index


def _check_access(request):
    with _conn(request) as db:
        if not enabled(request) or not may_read_candidates(db, request):
            raise HTTPException(404)


def _query(q, grade, kind, page):
    args = {'q': q, 'grade': grade, 'kind': kind, 'page': page if page > 1 else ''}
    query = urlencode({k: v for k, v in args.items() if v})
    return '?' + query if query else ''


def install(app):
    state = app.state
    if not (state.trial_full_catalog and state.campus_trial_members and state.research_role_guard
            and state.research_access_mode == 'campus' and state.settings.env == 'staging'):
        return
    path = state.settings.db_path.with_name(SNAPSHOT)
    if not path.is_file():
        return
    try:
        index = _load(path, state.campus_trial_uids)
    except (ValueError, OSError, KeyError, IndexError, TypeError):
        logging.getLogger(__name__).error('Campus AI reading snapshot failed validation. Reading disabled.')
        return
    state.audit_reading_count = len(index)
    state.expert_index = index
    # This key identifies the original queue. Adding UIDs must preserve its existing tasks.
    state.expert_snapshot = SHA256
    from site_app import expert_review
    expert_review.install(app)
    entries = [(r, ' '.join((r['uid'], r['key'], *r['msc'], r['title'], r['markdown'])).casefold())
               for r in index.values()]

    @app.get(PATH, include_in_schema=False)
    def audit_readings(request: Request, q: str = '', grade: str = '', kind: str = '', page: int = 1):
        _check_access(request)
        q = q.strip()[:120]
        if (grade and grade not in GRADES) or (kind and kind not in KINDS):
            raise HTTPException(404)
        needle = q.casefold()
        uid = 'op-2026-' + needle if len(needle) == 6 and needle.isdecimal() else needle
        if uid in index or re.fullmatch(r'op-2026-[0-9]{6}|candidate-[a-f0-9-]{36}', uid):
            # A pasted ID should open the corresponding record, not every citation of it.
            matches = [index[uid]] if uid in index else []
        else:
            matches = [r for r, text in entries if needle in text]
        if kind:
            matches = [r for r in matches if r['kind'] == kind]
        counts = Counter(r['grade'] for r in matches)
        tabs = [(key, name, counts[key] if key else len(matches), PATH + _query(q, key, kind, 1))
                for key, name in {'': '全部', **GRADES}.items()]
        if grade:
            matches = [r for r in matches if r['grade'] == grade]
        pages = max(1, (len(matches) + SIZE - 1) // SIZE)
        page = min(pages, max(1, page))
        links = [(n, PATH + _query(q, grade, kind, n))
                 for n in sorted({1, pages, *range(max(page-2, 1), min(pages, page+2)+1)})]
        return _page(request, 'audit_reading_list.html', {
            'q': q, 'grade': grade, 'kind': kind, 'grades': GRADES, 'kinds': KINDS,
            'prefix': PATH, 'tabs': tabs, 'page': page, 'pages': pages, 'links': links,
            'suffix': _query(q, grade, kind, page), 'total': len(matches),
            'rows': matches[(page-1)*SIZE:page*SIZE], 'admitted': expert_review.admissions(request)})

    @app.get(PATH + '{uid}', include_in_schema=False)
    def audit_reading(request: Request, uid: str, q: str = '', grade: str = '', kind: str = '', page: int = 1):
        _check_access(request)
        if uid not in index:
            raise HTTPException(404)
        back = _query(q[:120], grade if grade in GRADES else '', kind if kind in KINDS else '', min(page, len(index)))
        return _page(request, 'audit_reading_detail.html', {
            'draft': index[uid], 'back': PATH + back, 'grades': GRADES, 'kinds': KINDS,
            'admitted': uid in expert_review.admissions(request)})
