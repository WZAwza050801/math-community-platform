"""Loopback-only research index; not a public archive or production entrypoint."""
from __future__ import annotations

import os
import re
import json
import secrets
import sqlite3
import hashlib
from dataclasses import replace
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse

from site_app.config import Settings
from site_app.main import _conn, _page, create_app, templates

settings = Settings.from_env()
access_mode = os.environ.get('PROBLEM_RESEARCH_ACCESS', 'loopback')
if settings.demo_fixtures or not os.environ.get('COMMUNITY_DB'):
    raise RuntimeError('Internal research index requires an explicit isolated database without demo fixtures')
if access_mode == 'loopback':
    if settings.env != 'test':
        raise RuntimeError('Loopback research index requires the test environment')
elif access_mode == 'campus':
    origin = urlsplit(settings.public_origin)
    if (settings.env != 'staging' or origin.scheme != 'https' or not origin.hostname or origin.username or origin.password
            or origin.path not in ('', '/') or origin.query or origin.fragment or len(settings.session_secret) < 32):
        raise RuntimeError('Campus research access requires staging, an HTTPS origin and a strong session secret')
else:
    raise RuntimeError('Unknown research access mode')
trial_manifest = os.environ.get('PROBLEM_TRIAL_MANIFEST')
release_selection = os.environ.get('PROBLEM_TRIAL_RELEASE_SELECTION')
full_catalog = os.environ.get('PROBLEM_TRIAL_FULL_CATALOG') == '1'
if full_catalog and not release_selection:
    raise RuntimeError('The member catalog requires explicit trial release editions')
if release_selection and not trial_manifest:
    raise RuntimeError('Trial releases require an isolated candidate manifest')
if trial_manifest:
    if (access_mode != 'campus' or os.environ.get('PROBLEM_RESEARCH_ROLE_GUARD', '1') != '1'
            or not os.environ.get('PROBLEM_EDITORIAL_DB') or not os.environ.get('PROBLEM_BODY_AUDIT_DB')
            or any(os.environ.get(name) for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB',
                  'PROBLEM_VARIANT_AUDIT_DB', 'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'))):
        raise RuntimeError('Campus trial requires isolated candidate stores and enabled role guard')
    from site_app.campus_trial_access import validate
    trial_uids = validate(settings.db_path, os.environ['PROBLEM_EDITORIAL_DB'], os.environ['PROBLEM_BODY_AUDIT_DB'],
                          trial_manifest, full_catalog=full_catalog)
    settings = replace(settings, allow_any_email=True)
with closing(sqlite3.connect(settings.db_path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as check:
    if not check.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_meta'").fetchone():
        raise RuntimeError('Not an internal research index')

app = create_app(settings)
app.state.internal_archive = True
app.state.research_access_mode = access_mode
app.state.campus_trial_members = bool(trial_manifest)
app.state.campus_trial_uids = trial_uids if trial_manifest else frozenset()
app.state.trial_release_selection = release_selection
app.state.trial_full_catalog = full_catalog
if trial_archive_path := os.environ.get('PROBLEM_TRIAL_ARCHIVE'):
    if not (full_catalog and release_selection):
        raise RuntimeError('Trial paper reading requires an explicitly selected full trial catalog')
    from site_app.trial_research_archive import TrialResearchArchive, install as install_trial_research_archive
    install_trial_research_archive(app, TrialResearchArchive(trial_archive_path))
elif full_catalog and settings.db_path.with_name('paper-index.sqlite').is_file():
    from site_app.trial_research_archive import TrialResearchArchive, install as install_trial_research_archive
    install_trial_research_archive(app, TrialResearchArchive(settings.db_path.parent, index_only=True))
if release_selection:
    from site_app.trial_corrections import install as install_trial_corrections
    from site_app.campus_account import install as install_campus_account
    install_trial_corrections(app)
    install_campus_account(app)
    from site_app import academic_views
    academic_views.install(app)
    from site_app import campus_friends
    campus_friends.install(app)
    from site_app import campus_live
    campus_live.install(app)
    from site_app import campus_spaces
    campus_spaces.install(app)
    from site_app import campus_sharing
    campus_sharing.install(app)
    from site_app import campus_audit_reading
    campus_audit_reading.install(app)
if inventory_path := os.environ.get('PROBLEM_INVENTORY_DB'):
    from site_app.research_inventory import install as install_inventory
    install_inventory(app, inventory_path)


def read_db() -> sqlite3.Connection:
    db = sqlite3.connect(settings.db_path.resolve().as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    return db


def _manual_source_format(provenance: str | None) -> bool:
    if not isinstance(provenance, str):
        return False
    if provenance.startswith(('L188 source-faithful manual formatting', 'L179; source card ')):
        return True
    try:
        value = json.loads(provenance)
    except (TypeError, ValueError):
        return False
    return isinstance(value, dict) and value.get('kind') == 'l188_source_faithful_manual'


def lookup(uid: str) -> dict | None:
    with closing(read_db()) as db:
        row = db.execute('SELECT * FROM research_meta WHERE uid=?', (uid,)).fetchone()
        if not row:
            return None
        meta = dict(row)
        from site_app.research_bootstrap_l188 import COMMUNITY_ID, COMMUNITY_SLUG
        meta['discussion_ready'] = bool(db.execute('''SELECT 1 FROM communities WHERE id=? AND slug=?
                                                      AND visibility='public' ''', (COMMUNITY_ID, COMMUNITY_SLUG)).fetchone())
        from site_app.research_metadata_l188 import readable_title
        meta['source_titles'] = {source_id: readable_title(title) for source_id, title in db.execute(
            'SELECT id,title FROM sources WHERE problem_uid=?', (uid,))}
        meta['card_count'] = db.execute('SELECT count(*) FROM research_cards WHERE canonical_uid=?', (uid,)).fetchone()[0]
        meta['events'] = [dict(event) for event in db.execute(
            'SELECT kind,year,source_card,source_arxiv,source_url FROM research_events WHERE uid=? ORDER BY year, id', (uid,))]
        has_macros = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_macro_candidates'").fetchone()
        meta['macro_candidates'] = [dict(candidate) for candidate in db.execute(
            'SELECT arxiv,macro,definition FROM research_macro_candidates WHERE uid=? ORDER BY macro', (uid,))] if has_macros else []
        statement = db.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        from site_app.research_aux_math_l188 import has_pictographic_source_symbol
        meta['source_symbol_hint'] = bool(statement and has_pictographic_source_symbol(statement[0]))
        has_status = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='problem_external_status'").fetchone()
        if has_status:
            from site_app.problem_status_lts import lookup as lookup_external_status
            meta['external_status'] = lookup_external_status(db, uid)
        editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
        if editorial_path:
            from site_app.research_source_findings_l188 import current_findings, unpinned_macro_revisions
            meta['source_findings'] = current_findings(Path(editorial_path), uid, statement[0]) if statement else []
            macro_history = unpinned_macro_revisions(Path(editorial_path), uid, statement[0]) if statement else []
            meta['unpinned_macro_history'] = bool(macro_history)
            meta['incomplete_macro_cache'] = any(item.get('arxiv') == '1612.04424' and
                item.get('paper_sha256') == '561754282523224539c615969de6a50902a90f525eeb785a73ddb8369a9d50c8'
                for item in macro_history)
            from site_app.problem_editorial_store import readonly
            with closing(readonly(Path(editorial_path))) as evidence_db:
                has_evidence = evidence_db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='editorial_source_macro'").fetchone()
                if has_evidence:
                    existing = {candidate['macro']: candidate['definition'] for candidate in meta['macro_candidates']}
                    for arxiv, macro, definition in evidence_db.execute('SELECT arxiv,macro,definition FROM editorial_source_macro WHERE uid=? ORDER BY macro', (uid,)):
                        if macro not in existing:
                            meta['macro_candidates'].append({'arxiv': arxiv, 'macro': macro, 'definition': definition})
                        elif existing[macro] != definition:
                            meta['macro_candidates'] = [candidate for candidate in meta['macro_candidates'] if candidate['macro'] != macro]
        meta['macro_definitions'] = {candidate['macro']: candidate['definition'] for candidate in meta['macro_candidates']}
        metadata_path = os.environ.get('PROBLEM_METADATA_DB')
        if metadata_path:
            from site_app.research_metadata_l188 import read_problem
            meta['metadata_available'] = True
            try:
                meta['metadata'] = read_problem(Path(metadata_path), uid, meta['rep_card'], statement[0]) if statement else None
            except (OSError, sqlite3.Error):
                meta['metadata'] = None
                meta['metadata_error'] = True
        return meta


app.state.lookup_research_index = lookup
editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
if editorial_path:
    def lookup_internal_editorial(uid: str, statement: str) -> dict | None:
        from site_app.problem_editorial_store import digest, readonly
        with closing(readonly(Path(editorial_path))) as db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM editorial WHERE uid=?', (uid,)).fetchone()
            if (not row or not row['in_source'] or row['status'] not in ('draft', 'reviewed', 'pending_review')
                    or row['source_hash'] != digest(statement or '') or row['draft_source_hash'] != digest(statement or '')):
                return None
            item = dict(row)
            item['manual_source_format'] = _manual_source_format(item.get('provenance'))
            available = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='editorial_machine_review'")}
            item['machine_findings'] = bool(db.execute('''SELECT 1 FROM editorial_machine_review
                WHERE uid=? AND revision=? AND verdict='needs_revision' LIMIT 1''', (uid, row['revision'])).fetchone()) if 'editorial_machine_review' in available else False
            from site_app.research_aux_math_l188 import body_audit_for
            body_path = Path(os.environ['PROBLEM_BODY_AUDIT_DB']) if os.environ.get('PROBLEM_BODY_AUDIT_DB') else None
            try:
                audit = body_audit_for(body_path, uid, row['revision'], row['source_hash'], row['markdown'])
            except (OSError, sqlite3.Error):
                audit = None
            item['math_audit_problem'] = bool(audit and (audit['fallbacks'] or audit['warning']))
            item['math_audit_missing'] = audit is None
            from site_app.research_math_hints_l188 import read_hints
            try:
                hints = read_hints(body_path, uid, statement or '', row['revision'], row['markdown']) if body_path else None
            except (OSError, sqlite3.Error):
                hints = None
            item['bare_math_hint'] = bool(hints and hints['bare_ascii'])
            item['escaped_math_hint'] = bool(hints and hints['doubled_escape'])
            from site_app.research_aux_math_l188 import has_suspicious_control, has_damaging_control, has_suspected_tex_tab, has_suspected_tex_newline
            item['control_issue'] = has_suspicious_control(item.get('markdown')) or has_suspicious_control(item.get('title'))
            try:
                provenance = json.loads(item.get('provenance') or '')
            except (TypeError, ValueError):
                provenance = None
            item['source_exact_paragraphs'] = isinstance(provenance, dict) and provenance.get('kind') == 'l188_source_exact_partial_paragraphs_v1'
            item['source_exact_partial'] = isinstance(provenance, dict) and provenance.get('kind') in ('l188_source_exact_partial_math_v1', 'l188_source_exact_partial_paragraphs_v1')
            item['source_exact_machine_title'] = item['source_exact_partial'] and provenance.get('title_origin') == 'machine'
            item['source_baseline'] = isinstance(provenance, dict) and provenance.get('kind') in ('l188_source_exact_unformatted_v1', 'l188_source_exact_unformatted_paragraphs_v1')
            item['source_baseline_paragraphs'] = item['source_baseline'] and provenance.get('kind') == 'l188_source_exact_unformatted_paragraphs_v1'
            item['source_baseline_machine_title'] = item['source_baseline'] and provenance.get('title_origin') == 'machine'
            item['agent_editorial'] = bool(isinstance(provenance, dict)
                and provenance.get('kind') == 'l188_deepseek_source_compared_candidate'
                and isinstance(provenance.get('generation_usage'), dict)
                and provenance['generation_usage'].get('kind') == 'agent_editorial_wave1')
            item['suspected_tex_tab'] = has_suspected_tex_tab(item.get('markdown')) or has_suspected_tex_tab(item.get('title'))
            item['suspected_tex_newline'] = has_suspected_tex_newline(item.get('markdown')) or has_suspected_tex_newline(item.get('title'))
            item['damaged_title'] = has_damaging_control(item.get('title')) or bool(
                row['status'] == 'pending_review' and isinstance(provenance, dict)
                and provenance.get('kind') in ('machine_rewrite', 'json_escape_recovery', 'inline_double_escape_l187', 'json_math_opener_l187')
                and (has_suspected_tex_tab(item.get('title')) or has_suspected_tex_newline(item.get('title'))))
            item['source_primary'] = bool(statement and row['status'] == 'pending_review'
                and isinstance(provenance, dict) and provenance.get('kind') in (
                    'machine_rewrite', 'json_escape_recovery', 'inline_double_escape_l187', 'json_math_opener_l187')
                and (has_damaging_control(item.get('markdown')) or item['damaged_title'] or item['suspected_tex_tab'] or item['suspected_tex_newline']))
            item['source_damaged'] = item['source_primary'] and (has_damaging_control(statement) or has_suspected_tex_tab(statement) or has_suspected_tex_newline(statement))
            return item
    app.state.lookup_editorial = lookup_internal_editorial

    def lookup_internal_title_macros(uid: str, title: str) -> dict[str, str]:
        audit_path = os.environ.get('PROBLEM_TITLE_AUDIT_DB')
        if not audit_path or not isinstance(title, str) or '\\' not in title:
            return {}
        from site_app.problem_editorial_store import digest, readonly
        from site_app.research_title_macros_l188 import title_macros
        try:
            with closing(read_db()) as source, closing(readonly(Path(editorial_path))) as db:
                original = source.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
                row = db.execute('''SELECT revision,title,source_hash,draft_source_hash,status,in_source,provenance
                                    FROM editorial WHERE uid=?''', (uid,)).fetchone()
                if (not original or original[0] is None or not row or row[1] != title
                        or row[4] not in ('draft', 'reviewed', 'pending_review') or not row[5]
                        or row[2] != digest(original[0]) or row[3] != row[2]):
                    return {}
                urls = [x[0] for x in source.execute('SELECT href FROM sources WHERE problem_uid=?', (uid,))]
            return title_macros(audit=Path(audit_path), uid=uid, revision=row[0], title=title,
                                statement=original[0], provenance=row[6], source_urls=urls)
        except (OSError, sqlite3.Error):
            return {}
    app.state.lookup_title_macros = lookup_internal_title_macros


@app.get('/internal/problem-index')
def internal_problem_index(request: Request, q: str = '', msc: str = '', state: str = '', offset: int = 0, audit: str = '', issue: str = ''):
    from site_app.research_search_l188 import search
    metadata_path = os.environ.get('PROBLEM_METADATA_DB')
    if not metadata_path:
        raise HTTPException(503, '尚未配置内部元数据。')
    try:
        result = search(settings.db_path, Path(metadata_path), Path(editorial_path) if editorial_path else None,
                        query=q, msc=msc, state=state, offset=offset, audit=audit, issue=issue,
                        reviews=Path(os.environ['PROBLEM_REVIEW_DB']) if os.environ.get('PROBLEM_REVIEW_DB') else None,
                        variant_audit=Path(os.environ['PROBLEM_VARIANT_AUDIT_DB']) if os.environ.get('PROBLEM_VARIANT_AUDIT_DB') else None,
                        body_audit=Path(os.environ['PROBLEM_BODY_AUDIT_DB']) if os.environ.get('PROBLEM_BODY_AUDIT_DB') else None)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, '内部索引暂不可用，请稍后重试。')
    params = {'q': result['query'], 'msc': result['msc'], 'state': result['state'], 'audit': result['audit'], 'issue': result['issue']}
    result['previous'] = '/internal/problem-index?' + urlencode({**params, 'offset': max(0, offset-result['limit'])}) if offset else None
    result['next'] = '/internal/problem-index?' + urlencode({**params, 'offset': offset+result['limit']}) if offset+result['limit'] < result['total'] else None
    return _page(request, 'internal_problem_index.html', {'result': result})


@app.get('/internal/problems/{uid}/discuss')
def discuss_problem(request: Request, uid: str):
    from site_app.research_bootstrap_l188 import COMMUNITY_ID, COMMUNITY_SLUG
    from site_app.writes import _html, _new_intent, _optional_user, _public_community
    with _conn(request) as db:
        if release_selection:
            from site_app.trial_editions import current
            if current(db, uid) is None:
                raise HTTPException(404, '问题不存在。')
        if not db.execute('SELECT 1 FROM problems p JOIN research_meta m ON m.uid=p.problem_uid WHERE p.problem_uid=?', (uid,)).fetchone():
            raise HTTPException(404, '问题不存在。')
        if not db.execute('SELECT 1 FROM communities WHERE id=? AND slug=? AND visibility=\'public\'', (COMMUNITY_ID, COMMUNITY_SLUG)).fetchone():
            raise HTTPException(404, '问题讨论专题尚未配置。')
        if not _optional_user(db, request):
            return RedirectResponse('/login?' + urlencode({'next': request.url.path}), status_code=303)
        community = _public_community(db, COMMUNITY_SLUG)
    return _html(request, 'compose.html', {'community': community, 'intent': _new_intent(), 'title': '',
                 'problemUid': uid, 'body': '', 'topicKind': 'discussion', 'topicKindSupported': True})


@app.get('/internal/editorial')
def editorial_queue(request: Request, offset: int = 0, view: str = 'all'):
    if not editorial_path:
        raise HTTPException(404, '未配置整理库')
    offset = max(0, min(offset, 100000))
    from site_app.problem_editorial_store import readonly
    with closing(readonly(Path(editorial_path))) as db:
        db.row_factory = sqlite3.Row
        from site_app.research_aux_math_l188 import body_audit_available
        body_path = Path(os.environ['PROBLEM_BODY_AUDIT_DB']) if os.environ.get('PROBLEM_BODY_AUDIT_DB') else None
        try:
            body_available = body_audit_available(body_path)
            if body_available:
                db.execute('ATTACH DATABASE ? AS body_audit', (body_path.resolve(strict=True).as_uri() + '?mode=ro',))
                db.create_function('draft_sha256', 1, lambda value: hashlib.sha256((value or '').encode('utf-8')).hexdigest(), deterministic=True)
        except (OSError, sqlite3.Error):
            body_available = False
        from site_app.research_numeric_l188 import numeric_available
        numeric_path = Path(os.environ['PROBLEM_NUMERIC_AUDIT_DB']) if os.environ.get('PROBLEM_NUMERIC_AUDIT_DB') else None
        try:
            numeric_ready = numeric_available(numeric_path)
            if numeric_ready:
                db.execute('ATTACH DATABASE ? AS numeric_audit', (numeric_path.resolve(strict=True).as_uri() + '?mode=ro',))
                db.execute('ATTACH DATABASE ? AS numeric_source', (settings.db_path.resolve(strict=True).as_uri() + '?mode=ro',))
                db.create_function('draft_sha256', 1, lambda value: hashlib.sha256((value or '').encode('utf-8')).hexdigest(), deterministic=True)
        except (OSError, sqlite3.Error):
            numeric_ready = False
        if view == 'math' and not body_available:
            raise HTTPException(503, '与当前渲染器匹配的正文公式检查暂不可用。')
        if view in ('numeric_missing', 'numeric_added') and not numeric_ready:
            raise HTTPException(503, '与当前扫描程序匹配的数字对照线索暂不可用。')
        counts = dict(db.execute('SELECT status,count(*) FROM editorial GROUP BY status').fetchall())
        filters = {
            'all': "e.status IN ('pending_review','needs_revision')",
            'math': "e.status='pending_review' AND e.source_hash=e.draft_source_hash AND EXISTS(SELECT 1 FROM body_audit.body_math_scan a WHERE a.uid=e.uid AND a.revision=e.revision AND a.source_hash=e.source_hash AND a.draft_sha256=draft_sha256(e.markdown) AND (a.fallbacks>0 OR a.warning=1))",
            'review': "e.status='pending_review' AND EXISTS(SELECT 1 FROM editorial_machine_review r WHERE r.uid=e.uid AND r.revision=e.revision AND r.verdict='needs_revision')",
            'retry': "e.status='needs_revision'",
            'numeric_missing': "e.in_source=1 AND e.status='pending_review' AND e.source_hash=e.draft_source_hash AND EXISTS(SELECT 1 FROM numeric_source.problems p JOIN numeric_audit.numeric_hints n ON n.uid=p.problem_uid WHERE p.problem_uid=e.uid AND n.revision=e.revision AND n.source_hash=e.source_hash AND n.source_hash=draft_sha256(p.statement) AND n.draft_hash=draft_sha256(e.markdown) AND n.missing_json<>'[]')",
            'numeric_added': "e.in_source=1 AND e.status='pending_review' AND e.source_hash=e.draft_source_hash AND EXISTS(SELECT 1 FROM numeric_source.problems p JOIN numeric_audit.numeric_hints n ON n.uid=p.problem_uid WHERE p.problem_uid=e.uid AND n.revision=e.revision AND n.source_hash=e.source_hash AND n.source_hash=draft_sha256(p.statement) AND n.draft_hash=draft_sha256(e.markdown) AND n.added_json<>'[]')",
        }
        view = view if view in filters else 'all'
        condition = filters[view]
        total = db.execute('SELECT count(*) FROM editorial e WHERE ' + condition).fetchone()[0]
        rows = [dict(row) for row in db.execute("""SELECT e.uid,e.title,e.status,
                EXISTS(SELECT 1 FROM editorial_machine_review r WHERE r.uid=e.uid AND r.revision=e.revision AND r.verdict='needs_revision') AS findings
                FROM editorial e WHERE """ + condition + " ORDER BY e.uid LIMIT 50 OFFSET ?", (offset,))]
    return _page(request, 'internal_editorial.html', {'items': rows, 'counts': counts, 'total': total,
        'view': view, 'numeric_available': numeric_ready,
        'next_offset': offset + 50 if offset + 50 < total else None,
        'prev_offset': max(0, offset - 50) if offset else None})


@app.get('/internal/editorial/{uid}')
def editorial_detail(request: Request, uid: str):
    return _editorial_detail_page(request, uid)


def _editorial_detail_page(request: Request, uid: str, form: dict | None = None, message: str = '', status: int = 200):
    if not editorial_path:
        raise HTTPException(404, '未配置整理库')
    from site_app.problem_editorial_store import readonly
    with closing(readonly(Path(editorial_path))) as db:
        db.row_factory = sqlite3.Row
        row = db.execute('SELECT * FROM editorial WHERE uid=?', (uid,)).fetchone()
        if not row:
            raise HTTPException(404, '记录不存在')
        reviews = [dict(r) for r in db.execute('SELECT model,verdict,notes FROM editorial_machine_review WHERE uid=? AND revision=?', (uid, row['revision']))]
    with closing(read_db()) as db:
        original = db.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
    from site_app.writes import _optional_user
    from site_app.problem_editorial_store import digest
    from site_app.research_aux_math_l188 import body_audit_for
    body_path = Path(os.environ['PROBLEM_BODY_AUDIT_DB']) if os.environ.get('PROBLEM_BODY_AUDIT_DB') else None
    try:
        math_row = (body_audit_for(body_path, uid, row['revision'], row['source_hash'], row['markdown'])
                    if original and digest(original[0] or '') == row['source_hash'] == row['draft_source_hash'] else None)
    except (OSError, sqlite3.Error):
        math_row = None
    from site_app.research_numeric_l188 import numeric_for
    numeric_path = Path(os.environ['PROBLEM_NUMERIC_AUDIT_DB']) if os.environ.get('PROBLEM_NUMERIC_AUDIT_DB') else None
    try:
        numeric_row = (numeric_for(numeric_path, uid, row['revision'], row['source_hash'], row['markdown'])
                       if original and digest(original[0] or '') == row['source_hash'] == row['draft_source_hash'] else None)
    except (OSError, sqlite3.Error, ValueError):
        numeric_row = None
    from site_app.research_review_l188 import list_for_problem
    review_path = os.environ.get('PROBLEM_REVIEW_DB')
    review_user, notes, review_storage_error = None, [], False
    with _conn(request) as db:
        user = _optional_user(db, request)
        if user and user['email_verified'] and user['campus_eligible'] and not user['closed']:
            draft_key = hashlib.sha256((user['forum_user_id'] + '\0' + uid).encode('utf-8')).hexdigest()
            review_user = {'csrf': user['csrf'], 'intent': secrets.token_urlsafe(24), 'draft_key': draft_key,
                           'actor_ref': user['forum_user_id']}
            if review_path:
                try:
                    notes = list_for_problem(Path(review_path), uid)
                except (OSError, sqlite3.Error):
                    review_storage_error = True
                for note in notes:
                    author = db.execute('SELECT nickname,closed FROM users WHERE forum_user_id=?', (note['actor_id'],)).fetchone()
                    note['author'] = author['nickname'] if author and not author['closed'] else '已停用或未知用户'
                    note['stale'] = (note['source_hash'] != row['source_hash'] or note['draft_revision'] != row['revision']
                                     or not original or digest(original[0] or '') != row['source_hash'])
    draft = dict(row)
    draft['manual_source_format'] = _manual_source_format(draft.get('provenance'))
    response = _page(request, 'internal_editorial_detail.html', {'draft': draft, 'reviews': reviews,
                 'math_audit': dict(math_row) if math_row else None, 'numeric_audit': numeric_row, 'research': lookup(uid),
                 'original': original[0] if original else '原始记录不存在', 'review_path_configured': bool(review_path),
                 'review_user': review_user, 'review_notes': notes, 'review_form': form or {}, 'review_message': message,
                 'review_storage_error': review_storage_error,
                 'review_actor_changed': bool(form and review_user and form.get('reviewer') != review_user['actor_ref'])})
    response.status_code = status
    return response


@app.post('/internal/editorial/{uid}/review')
async def submit_editorial_review(request: Request, uid: str):
    from site_app.errors import ApiError
    from site_app.problem_editorial_store import digest, readonly
    from site_app.research_review_l188 import add, receipt
    from site_app.writes import _body, _check_staff_csrf, _require_user
    from fastapi.responses import RedirectResponse

    form = await _body(request)
    try:
        review_path = os.environ.get('PROBLEM_REVIEW_DB')
        if not review_path or not editorial_path:
            raise ApiError(503, 'unavailable', '审校暂未配置。')
        with _conn(request) as db:
            user = _require_user(db, request)
            if not user['email_verified'] or not user['campus_eligible'] or user['closed']:
                raise ApiError(403, 'forbidden', '需要经过验证的校内账号才能提交审校。')
            if form.get('reviewer') != user['forum_user_id']:
                raise ApiError(409, 'session_changed', '当前账号已变化；请先复制意见，再用原账号重新核对。')
            _check_staff_csrf(user, form)
            actor = user['forum_user_id']
            source = db.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
        with closing(readonly(Path(editorial_path))) as db:
            current = db.execute('SELECT source_hash,draft_source_hash,revision,in_source,markdown FROM editorial WHERE uid=?', (uid,)).fetchone()
        try:
            revision = int(form.get('revision', ''))
        except (ValueError, TypeError):
            raise ApiError(422, 'invalid_field', '稿件版本无效，请复制意见后重新打开。')
        intent, kind, body, source_hash = (str(form.get(key, '')) for key in ('intent', 'kind', 'body', 'source_hash'))
        try:
            saved = receipt(Path(review_path), uid, actor, intent, kind, body, source_hash, revision)
        except ValueError as exc:
            raise ApiError(422, 'invalid_field', str(exc))
        destination = f'/internal/editorial/{quote(uid, safe="")}?{urlencode({"review_receipt": intent})}#human-reviews'
        if saved is not None:
            return RedirectResponse(destination, status_code=303)
        if (not source or not current or not current[3] or current[0] != digest(source[0] or '') or
                current[0] != source_hash or current[2] != revision or
                (current[4] and current[1] != current[0])):
            raise ApiError(409, 'version_conflict', '原文或稿件已有变化，请复制意见并重新核对。')
        try:
            add(Path(review_path), uid, actor, intent, kind, body, current[0], revision)
        except ValueError as exc:
            raise ApiError(422, 'invalid_field', str(exc))
        return RedirectResponse(destination, status_code=303)
    except ApiError as exc:
        return _editorial_detail_page(request, uid, form, exc.message, exc.status)
    except (OSError, sqlite3.Error):
        return _editorial_detail_page(request, uid, form, '审校记录暂时不可用，请复制意见并稍后重试。', 503)


def _campus_user(request):
    from site_app.writes import _optional_user
    with closing(read_db()) as db:
        return _optional_user(db, request)


def _busy():
    return PlainTextResponse('服务暂时繁忙，请稍后重试。', status_code=503,
                             headers={'Cache-Control': 'private, no-store', 'Retry-After': '2'})


@app.exception_handler(sqlite3.OperationalError)
async def temporary_database_error(request, exc):
    if access_mode == 'campus' and (getattr(exc, 'sqlite_errorcode', 0) & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return _busy()
    raise exc


@app.middleware('http')
async def protect_research_index(request: Request, call_next):
    # Bound concurrent HTML work without queuing health, static files or writes.
    if release_selection and request.method == 'GET':
        path = request.url.path
        if path in ('/', '/problems', '/search', '/communities', '/discussions', '/news') or path.startswith(
                ('/communities/', '/audit-problems/', '/problems/')):
            async with request.app.state.browse_slots:
                return await _protected_response(request, call_next)
    return await _protected_response(request, call_next)


async def _protected_response(request, call_next):
    landing = False
    if access_mode == 'loopback':
        hostname = urlsplit('http://' + request.headers.get('host', '')).hostname
        if not request.client or request.client.host not in {'127.0.0.1', '::1', 'testclient'} or hostname not in {'127.0.0.1', 'localhost', '::1', 'testserver'}:
            return PlainTextResponse('Internal index is available only on this computer.', status_code=403)
    else:
        try:
            host = urlsplit('//' + request.headers.get('host', ''))
            origin = urlsplit(settings.public_origin)
            if (not host.hostname or host.username or host.password or host.path or host.query or host.fragment
                    or host.hostname.lower() != origin.hostname.lower() or (host.port or 443) != (origin.port or 443)):
                return PlainTextResponse('Host not allowed.', status_code=403, headers={'Cache-Control': 'no-store'})
        except ValueError:
            return PlainTextResponse('Host not allowed.', status_code=403, headers={'Cache-Control': 'no-store'})
        if request.url.scheme != 'https':
            return PlainTextResponse('HTTPS required.', status_code=403, headers={'Cache-Control': 'no-store'})
        path, method = request.url.path, request.method
        if method not in ('GET', 'HEAD', 'OPTIONS'):
            sources = request.headers.getlist('origin')
            sites = request.headers.getlist('sec-fetch-site')
            allowed = {settings.public_origin.rstrip('/')}
            # The campus IP and the QR hostname terminate at the same reverse proxy.
            alternate = os.environ.get('PROBLEM_TRIAL_ALTERNATE_ORIGIN', '')
            if release_selection and alternate.startswith('https://'):
                allowed.add(alternate)
            if ((sources and (len(sources) != 1 or sources[0] not in allowed))
                    or (sites and sites != ['same-origin'])):
                return PlainTextResponse('请在本站页面提交。', status_code=403,
                                         headers={'Cache-Control': 'private, no-store'})
        public = ((method in {'GET', 'HEAD'} and (path.startswith('/static/') or path == '/health/live'))
                  or (method in {'GET', 'POST'} and path in {'/login', '/register', '/verify', '/contact'})
                  or (release_selection and method in {'GET', 'POST'} and path == '/recovery')
                  or (method in {'GET', 'HEAD'} and path == '/contact/thanks')
                  or (method == 'POST' and path in {'/api/v1/auth/login', '/api/v1/auth/register',
                                                     '/api/v1/auth/verify', '/api/v1/auth/resend-verification',
                                                     '/api/v1/auth/request-password-reset', '/api/v1/auth/reset-password'}))
        if not public:
            try:
                user = await run_in_threadpool(_campus_user, request)
            except (OSError, sqlite3.Error):
                return _busy()
            if not user:
                if release_selection and method in {'GET','HEAD'} and re.fullmatch('/s/[a-f0-9]{32}',path):
                    from site_app.share_center import guest
                    return guest(request,path)
                if path.startswith('/api/') or method not in {'GET', 'HEAD'}:
                    return JSONResponse({'code': 'unauthenticated', 'message': '请先登录。'}, status_code=401,
                                        headers={'Cache-Control': 'no-store'})
                if not (release_selection and path == '/'):
                    destination = request.url.path
                    uid = request.query_params.get('uid', '')
                    if (re.fullmatch(r'/papers/[A-Za-z0-9_-]{1,200}', destination)
                            and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', uid)):
                        destination += '?' + urlencode({'uid': uid})
                    elif (release_selection and re.fullmatch(r'/problems/[A-Za-z0-9_-]{1,200}', destination)
                          and request.query_params.get('edition') == 'original'):
                        destination += '?edition=original'
                    return RedirectResponse('/login?' + urlencode({'next': destination}), status_code=303,
                                            headers={'Cache-Control': 'no-store'})
                landing = True
            elif not user['email_verified'] or (not settings.allow_any_email and not user['campus_eligible']) or user['closed']:
                if (release_selection and method == 'GET' and path == '/account/news'
                        and not user['email_verified'] and not user['closed']
                        and (settings.allow_any_email or user['campus_eligible'])):
                    # This 403 contains no member navigation, session tokens or submitted data.
                    return templates.TemplateResponse(request, 'campus_news_submit.html', {'blocked': True},
                                                      status_code=403, headers={'Cache-Control': 'no-store'})
                return PlainTextResponse('请使用已验证的试用账号访问。' if settings.allow_any_email else '仅已验证的校内试用账号可以访问。', status_code=403,
                                         headers={'Cache-Control': 'no-store'})
    if landing:
        # Never build the member home payload for an anonymous visitor.
        response = templates.TemplateResponse(request, 'campus_entry.html', {
            'screen': 'home', 'landing': True, 'allowAnyEmail': settings.allow_any_email,
        })
    else:
        response = await call_next(request)
    response.headers['Cache-Control'] = 'private, no-store'
    if access_mode == 'campus':
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Permissions-Policy'] = 'geolocation=(), payment=()'
        response.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
        if release_selection:
            from site_app.trial_traffic import count_page
            await count_page(request, response)
        response.raw_headers = [(key, value + b'; Secure' if key.lower() == b'set-cookie' and b'; secure' not in value.lower() else value)
                                for key, value in response.raw_headers]
    return response


@app.get('/internal/cards')
def internal_cards(request: Request, offset: int = 0, unlinked: int = 0, canonical: str = '', q: str = '', msc: str = '', issue: str = ''):
    import re
    from site_app.research_search_l188 import _json_array
    offset = max(0, min(offset, 100000))
    canonical, q, msc = canonical.strip()[:160], q.strip()[:160], msc.strip().upper()
    if not re.fullmatch(r'[A-Z0-9.-]{0,12}', msc):
        raise HTTPException(422, '分类代码格式无效。')
    issue_filters = {
        'any': '(a.fallbacks>0 OR a.warning=1 OR a.syntax_flag=1 OR a.bare_macro_flag=1 OR a.format_issue=1 OR a.controls=1)',
        'math': '(a.fallbacks>0 OR a.warning=1)', 'syntax': 'a.syntax_flag=1',
        'bare': 'a.bare_macro_flag=1', 'format': '(a.format_issue=1 OR a.controls=1)',
        'raw': "a.kind='raw'", 'unscanned': 'a.card_id IS NULL',
    }
    if issue and issue not in issue_filters:
        raise HTTPException(422, '题卡筛选条件无效。')
    where, args = [], []
    if unlinked == 1:
        where.append('c.canonical_uid IS NULL')
    if canonical:
        where.append('c.canonical_uid = ?'); args.append(canonical)
    if q:
        escaped = q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        where.append("(c.id LIKE ? ESCAPE '\\' OR c.source_title LIKE ? ESCAPE '\\' OR c.statement LIKE ? ESCAPE '\\')")
        args.extend(['%' + escaped + '%', '%' + escaped + '%', '%' + escaped + '%'])
    metadata_path = os.environ.get('PROBLEM_METADATA_DB')
    editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
    card_audit_path = os.environ.get('PROBLEM_CARD_AUDIT_DB')
    if msc and not metadata_path:
        raise HTTPException(503, '题卡分类数据暂不可用。')
    if issue and not (card_audit_path and editorial_path):
        raise HTTPException(503, '题卡扫描暂不可用。')
    try:
        with closing(read_db()) as db:
            joins, card_msc = 'FROM research_cards c', 'NULL'
            if msc or issue:
                db.create_function('source_sha256', 1, lambda value: hashlib.sha256((value or '').encode('utf-8')).hexdigest(), deterministic=True)
            if msc:
                db.execute('ATTACH DATABASE ? AS metadata', (Path(metadata_path).resolve(strict=True).as_uri() + '?mode=ro',))
                joins += ''' JOIN metadata.card_statement_hash h ON h.card_id=c.id
                    AND h.canonical_uid IS c.canonical_uid AND h.sha256=source_sha256(c.statement)
                    JOIN metadata.problems p ON p.id=c.id'''
                card_msc = 'p.msc_primary'
                where.append(f"(upper(p.msc_primary) LIKE ? OR EXISTS(SELECT 1 FROM json_each({_json_array('p.msc_secondary_json')}) j WHERE j.type='text' AND upper(j.value) LIKE ?))")
                args.extend([msc + '%', msc + '%'])
            if issue:
                from site_app.research_card_scan_l188 import manifest_matches
                db.execute('ATTACH DATABASE ? AS card_editorial', (Path(editorial_path).resolve(strict=True).as_uri() + '?mode=ro',))
                db.execute('ATTACH DATABASE ? AS card_audit', (Path(card_audit_path).resolve(strict=True).as_uri() + '?mode=ro',))
                if not manifest_matches(db, 'card_audit'):
                    raise HTTPException(503, '题卡扫描暂不可用，请重新扫描。')
                joins += ''' LEFT JOIN card_editorial.card_editorial_history ch ON ch.card_id=c.id
                    AND ch.revision=(SELECT max(v.revision) FROM card_editorial.card_editorial_history v WHERE v.card_id=c.id)
                    LEFT JOIN card_audit.card_draft_scan a ON a.card_id=c.id AND a.source_hash=source_sha256(c.statement)
                    AND ((a.kind='draft' AND ch.source_hash=source_sha256(c.statement) AND a.revision=ch.revision
                          AND a.content_hash=source_sha256(ch.markdown))
                      OR (a.kind='raw' AND a.revision=0 AND a.content_hash=source_sha256(c.statement)
                          AND (ch.card_id IS NULL OR COALESCE(ch.source_hash,'')<>source_sha256(c.statement) OR ch.markdown IS NULL)))'''
                where.extend(['c.canonical_uid IS NULL', issue_filters[issue]])
            condition = (' WHERE ' + ' AND '.join(where)) if where else ''
            total = db.execute('SELECT count(*) ' + joins + condition, args).fetchone()[0]
            rows = [dict(row) for row in db.execute(
                f'SELECT c.id,c.canonical_uid,c.label,c.paper_status,c.flagged,c.source_title,c.statement AS raw_statement,substr(c.statement,1,180) AS preview,{card_msc} AS card_msc ' + joins + condition +
                ' ORDER BY c.id LIMIT 50 OFFSET ?', [*args, offset])]
    except (OSError, sqlite3.Error):
        raise HTTPException(503, '题卡数据暂不可用。')
    from site_app.problem_editorial_store import digest, readonly
    from site_app.research_card_editorial_l188 import draft_kind, is_existing_topic_math
    from site_app.research_metadata_l188 import readable_title
    drafts, drafts_unavailable = {}, False
    ids = [row['id'] for row in rows if row['canonical_uid'] is None]
    if editorial_path and ids:
        try:
            with closing(readonly(Path(editorial_path))) as editorial:
                placeholders = ','.join('?' for _ in ids)
                records = editorial.execute('''SELECT h.card_id,h.source_hash,h.title,h.markdown,h.origin,h.provenance
                    FROM card_editorial_history h WHERE h.card_id IN (''' + placeholders + ''')
                    AND h.revision=(SELECT max(v.revision) FROM card_editorial_history v WHERE v.card_id=h.card_id)''', ids)
                drafts = {row[0]: row[1:] for row in records}
        except (OSError, sqlite3.Error):
            drafts_unavailable = True
    for row in rows:
        row['source_title'] = readable_title(row['source_title'])
        original = row.pop('raw_statement') or ''
        draft = drafts.get(row['id'])
        row['display_title'], row['draft_label'] = row['source_title'], ''
        if draft and draft[0] == digest(original):
            _, title, markdown, origin, provenance = draft
            row['display_title'] = title
            kind = draft_kind(provenance)
            row['draft_label'] = ('自动分离原题名 · 待数学核对' if kind == 'l188_external_exact_title_v1'
                                  else ('自动调整公式定界符 · 待数学核对' if kind in ('l188_external_spaced_math_v1','l188_external_spaced_notation_v1')
                                  else ('机器生成主题 · 原文及公式待核对' if kind == 'l188_machine_topic_label_v1'
                                  else ('机器主题 · 部分符号排版 · 待数学核对' if kind == 'l188_topic_simple_math_v1'
                                  else ('机器主题 · 自动分段 · 待数学核对' if kind == 'l188_topic_paragraphs_v1'
                                  else ('机器生成主题 · 正文及公式待数学核对' if kind == 'l188_existing_machine_topic_label_v1'
                                  else ('机器生成主题 · 部分符号排版 · 待数学核对' if is_existing_topic_math(provenance)
                                  else ('人工排版稿 · 待数学核对' if origin == 'manual' else '机器整理稿 · 待数学核对'))))))))
            prefix, separator, body = markdown.partition('\n\n')
            if separator and prefix.startswith('<!-- problem-markdown-v1 -->\n## '):
                row['preview'] = body[:180]
    return _page(request, 'internal_cards.html', {'items': rows, 'total': total, 'offset': offset,
                 'next_offset': offset + 50 if offset + 50 < total else None,
                 'prev_offset': max(0, offset - 50) if offset else None,
                 'unlinked': unlinked == 1, 'canonical': canonical, 'card_query': q,
                 'card_msc': msc, 'metadata_configured': bool(metadata_path), 'drafts_unavailable': drafts_unavailable,
                 'card_issue': issue, 'card_scan_configured': bool(card_audit_path and editorial_path)})


@app.get('/internal/cards/{card_id:path}')
def internal_card(request: Request, card_id: str):
    return _internal_card_page(request, card_id)


def _internal_card_page(request: Request, card_id: str, form: dict | None = None, message: str = '', status: int = 200):
    with closing(read_db()) as db:
        row = db.execute('SELECT * FROM research_cards WHERE id=?', (card_id,)).fetchone()
        if not row:
            raise HTTPException(404, '题卡不存在')
        suggestions = [dict(item) for item in db.execute(
            'SELECT canonical_uid,other_card,verdict,source FROM research_suggestions WHERE card_id=? ORDER BY canonical_uid,source', (card_id,))]
    card = dict(row)
    from site_app.research_metadata_l188 import readable_title
    card['source_title'] = readable_title(card['source_title'])
    metadata_path = os.environ.get('PROBLEM_METADATA_DB')
    metadata, metadata_error = None, False
    if metadata_path:
        from site_app.research_metadata_l188 import read_card
        try:
            metadata = read_card(Path(metadata_path), card_id, card['canonical_uid'], card['statement'])
        except (OSError, sqlite3.Error):
            metadata_error = True
    from site_app.problem_editorial_store import digest
    from site_app.research_card_editorial_l188 import read_card_draft
    from site_app.research_card_review_l188 import draft_content_hash, list_for_card
    from site_app.writes import _optional_user
    editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
    card_draft, card_draft_error = None, False
    if editorial_path and card['canonical_uid'] is None:
        try:
            card_draft = read_card_draft(Path(editorial_path), card_id, card['statement'])
        except (OSError, sqlite3.Error):
            card_draft_error = True
    review_path = os.environ.get('PROBLEM_REVIEW_DB')
    review_user, notes, review_storage_error = None, [], False
    source_hash = digest(card['statement'] or '')
    visible_draft = card_draft if card_draft and not card_draft['stale'] else None
    card_scan_path = os.environ.get('PROBLEM_CARD_AUDIT_DB')
    card_scan, card_scan_error = None, False
    if card_scan_path and card['canonical_uid'] is None:
        from site_app.research_card_scan_l188 import labels, read_card_scan
        try:
            if card_draft_error or not editorial_path:
                raise ValueError('Editorial store unavailable')
            card_scan = read_card_scan(Path(card_scan_path), card_id, card['statement'] or '', visible_draft)
            if card_scan is not None:
                card_scan['labels'] = labels(card_scan)
        except (OSError, sqlite3.Error, ValueError):
            card_scan_error = True
    current_draft_hash = draft_content_hash(visible_draft['title'], visible_draft['markdown']) if visible_draft else ''
    review_revision = f"{visible_draft['revision']}:{current_draft_hash}" if visible_draft else '0'
    with _conn(request) as db:
        user = _optional_user(db, request)
        if user and user['email_verified'] and user['campus_eligible'] and not user['closed']:
            draft_key = hashlib.sha256((user['forum_user_id'] + '\0card\0' + card_id).encode('utf-8')).hexdigest()
            review_user = {'csrf': user['csrf'], 'intent': secrets.token_urlsafe(24), 'draft_key': draft_key,
                           'actor_ref': user['forum_user_id']}
            if review_path:
                try:
                    notes = list_for_card(Path(review_path), card_id)
                except (OSError, sqlite3.Error):
                    review_storage_error = True
                for note in notes:
                    author = db.execute('SELECT nickname,closed FROM users WHERE forum_user_id=?', (note['actor_id'],)).fetchone()
                    note['author'] = author['nickname'] if author and not author['closed'] else '已停用或未知用户'
                    note['source_stale'] = note['source_hash'] != source_hash
                    note['draft_unavailable'] = bool(note['draft_revision'] and card_draft_error)
                    note['draft_stale'] = bool(note['draft_revision'] and not note['source_stale'] and not card_draft_error and
                        (not visible_draft or note['draft_revision'] != visible_draft['revision'] or note['draft_hash'] != current_draft_hash))
    response = _page(request, 'internal_card.html', {'card': card, 'suggestions': suggestions,
                 'metadata': metadata, 'metadata_configured': bool(metadata_path), 'metadata_error': metadata_error,
                 'card_draft': card_draft, 'card_draft_error': card_draft_error,
                 'card_scan': card_scan, 'card_scan_error': card_scan_error,
                 'card_scan_configured': bool(card_scan_path and card['canonical_uid'] is None),
                 'review_revision': review_revision,
                 'card_source_hash': source_hash, 'review_path_configured': bool(review_path),
                 'review_user': review_user, 'review_notes': notes, 'review_form': form or {},
                 'review_message': message, 'review_storage_error': review_storage_error,
                 'review_actor_changed': bool(form and review_user and form.get('reviewer') != review_user['actor_ref'])})
    response.status_code = status
    return response


@app.post('/internal/cards/{card_id:path}/review')
async def submit_card_review(request: Request, card_id: str):
    from site_app.errors import ApiError
    from site_app.problem_editorial_store import digest
    from site_app.research_card_editorial_l188 import read_card_draft
    from site_app.research_card_review_l188 import add_card, card_receipt, draft_content_hash
    from site_app.writes import _body, _check_staff_csrf, _require_user

    form = await _body(request)
    try:
        review_path = os.environ.get('PROBLEM_REVIEW_DB')
        if not review_path:
            raise ApiError(503, 'unavailable', '审校暂未配置。')
        with _conn(request) as db:
            user = _require_user(db, request)
            if not user['email_verified'] or not user['campus_eligible'] or user['closed']:
                raise ApiError(403, 'forbidden', '需要经过验证的校内账号才能提交审校。')
            if form.get('reviewer') != user['forum_user_id']:
                raise ApiError(409, 'session_changed', '当前账号已变化；请先复制意见，再用原账号重新核对。')
            _check_staff_csrf(user, form)
            actor = user['forum_user_id']
            source = db.execute('SELECT statement,canonical_uid FROM research_cards WHERE id=?', (card_id,)).fetchone()
        intent, kind, body, source_hash = (str(form.get(key, '')) for key in ('intent','kind','body','source_hash'))
        import re
        token = str(form.get('revision', ''))
        match = re.fullmatch(r'([1-9][0-9]{0,9}):([0-9a-f]{64})', token)
        if token == '0':
            revision, draft_hash = 0, ''
        elif match:
            revision, draft_hash = int(match.group(1)), match.group(2)
        else:
            raise ApiError(422, 'invalid_field', '题卡版本无效，请复制意见后重新打开。')
        try:
            saved = card_receipt(Path(review_path), card_id, actor, intent, kind, body, source_hash, revision, draft_hash)
        except ValueError as exc:
            raise ApiError(422, 'invalid_field', str(exc))
        destination = f'/internal/cards/{quote(card_id, safe="")}?{urlencode({"review_receipt": intent})}#card-reviews'
        if saved is not None:
            return RedirectResponse(destination, status_code=303)
        if not source or digest(source[0] or '') != source_hash:
            raise ApiError(409, 'version_conflict', '题卡原文已有变化，请复制意见并重新核对。')
        if revision:
            editorial_path = os.environ.get('PROBLEM_EDITORIAL_DB')
            if not editorial_path:
                raise ApiError(503, 'unavailable', '阅读稿暂不可用，请复制意见后重试。')
            current = read_card_draft(Path(editorial_path), card_id, source[0]) if source[1] is None else None
            if (not current or current['stale'] or current['revision'] != revision or
                    draft_content_hash(current['title'], current['markdown']) != draft_hash):
                raise ApiError(409, 'version_conflict', '阅读稿已有变化，请复制意见并重新核对。')
        try:
            add_card(Path(review_path), card_id, actor, intent, kind, body, source_hash, revision, draft_hash)
        except ValueError as exc:
            raise ApiError(422, 'invalid_field', str(exc))
        return RedirectResponse(destination, status_code=303)
    except ApiError as exc:
        return _internal_card_page(request, card_id, form, exc.message, exc.status)
    except (OSError, sqlite3.Error):
        return _internal_card_page(request, card_id, form, '审校记录暂时不可用，请复制意见并稍后重试。', 503)
