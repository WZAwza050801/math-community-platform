"""Search a private metadata projection, excluding mismatched source revisions."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def _escape_like(value: str) -> str:
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def _json_array(column: str) -> str:
    return (f"CASE WHEN json_valid({column}) THEN CASE WHEN json_type({column})='array' "
            f"THEN {column} ELSE '[]' END ELSE '[]' END")


def search(index: Path, metadata: Path, editorial: Path | None, query: str = '',
           msc: str = '', state: str = '', offset: int = 0, limit: int = 30,
           reviews: Path | None = None, audit: str = '', issue: str = '',
           variant_audit: Path | None = None, body_audit: Path | None = None) -> dict:
    query, msc = query.strip(), msc.strip().upper()
    if len(query) > 120 or not re.fullmatch(r'[A-Z0-9.-]{0,12}', msc):
        raise ValueError('关键词或分类代码格式无效。')
    if (state not in ('', 'open', 'solved') or audit not in ('', 'noted', 'pending', 'needs_revision', 'consistent')
            or issue not in ('', 'math', 'machine', 'machine_unreviewed', 'unscanned', 'source', 'source_symbol', 'variant', 'variant_unscanned', 'control', 'bare_math', 'escaped_math', 'hints_unscanned') or (issue and issue != 'source_symbol' and not editorial)
            or (audit and not (editorial and reviews)) or offset < 0 or offset > 100000 or not 1 <= limit <= 100):
        raise ValueError('筛选或分页参数无效。')
    with closing(sqlite3.connect(index.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.create_function('source_sha256', 1, lambda value: hashlib.sha256((value or '').encode('utf-8')).hexdigest(),
                           deterministic=True)
        from site_app.research_aux_math_l188 import has_suspicious_control, has_damaging_control, has_pictographic_source_symbol, has_suspected_tex_newline, has_suspected_tex_tab
        db.create_function('has_suspicious_control', 1, has_suspicious_control, deterministic=True)
        db.create_function('has_damaging_control', 1, has_damaging_control, deterministic=True)
        db.create_function('has_suspected_tex_newline', 1, has_suspected_tex_newline, deterministic=True)
        db.create_function('has_suspected_tex_tab', 1, has_suspected_tex_tab, deterministic=True)
        db.create_function('has_pictographic_source_symbol', 1, has_pictographic_source_symbol, deterministic=True)
        db.execute('ATTACH DATABASE ? AS metadata', (metadata.resolve(strict=True).as_uri() + '?mode=ro',))
        if editorial:
            db.execute('ATTACH DATABASE ? AS editorial', (editorial.resolve(strict=True).as_uri() + '?mode=ro',))
        if editorial and reviews:
            db.execute('ATTACH DATABASE ? AS reviews', (reviews.resolve(strict=True).as_uri() + '?mode=ro',))
        if variant_audit:
            db.execute('ATTACH DATABASE ? AS variant_audit', (variant_audit.resolve(strict=True).as_uri() + '?mode=ro',))
        if editorial and body_audit:
            db.execute('ATTACH DATABASE ? AS body_audit', (body_audit.resolve(strict=True).as_uri() + '?mode=ro',))
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        available = {row[0] for row in db.execute("SELECT name FROM editorial.sqlite_master WHERE type='table'")} if editorial else set()
        math_available = False
        if editorial and body_audit:
            from site_app.research_aux_math_l188 import renderer_sha256
            manifest = db.execute('SELECT format,renderer_sha256 FROM body_audit.scan_manifest').fetchall()
            math_available = len(manifest) == 1 and tuple(manifest[0]) == ('research-body-math-scan-l188-v1', renderer_sha256())
        hint_available = False
        if math_available:
            from site_app.research_math_hints_l188 import manifest_matches
            hint_available = manifest_matches(db, 'body_audit')
        machine_available = 'editorial_machine_review' in available
        source_available = 'editorial_source_findings' in available
        variant_available = False
        if variant_audit:
            from site_app.research_aux_math_l188 import renderer_sha256
            manifest = db.execute('SELECT format,renderer_sha256 FROM variant_audit.scan_manifest').fetchall()
            variant_available = len(manifest) == 1 and tuple(manifest[0]) == ('research-aux-math-scan-l188-v2', renderer_sha256())
        if ((issue in ('math', 'unscanned') and not math_available) or (issue in ('machine', 'machine_unreviewed') and not machine_available)
                or (issue == 'source' and not source_available) or (issue in ('variant', 'variant_unscanned') and not variant_available)
                or (issue in ('bare_math', 'escaped_math', 'hints_unscanned') and not hint_available)):
            raise ValueError('该检查记录暂不可用。')
        joins = '''FROM problems s JOIN research_meta rm ON rm.uid=s.problem_uid
            JOIN metadata.source_statement_hash h ON h.canonical_uid=s.problem_uid AND h.card_id=rm.rep_card
                AND h.sha256=source_sha256(s.statement)
            JOIN metadata.canonical_problem cp ON cp.canonical_uid=s.problem_uid
            JOIN metadata.problems p ON p.id=cp.rep_card_id AND p.canonical_uid=cp.canonical_uid
            LEFT JOIN metadata.msc_code mc ON mc.code=p.msc_primary
            LEFT JOIN metadata.msc_branch mb ON mb.code=substr(p.msc_primary,1,2)'''
        title = 's.title'
        if editorial:
            joins += ''' LEFT JOIN editorial.editorial e ON e.uid=s.problem_uid AND e.in_source=1
                AND e.status IN ('draft','reviewed','pending_review') AND e.source_hash=h.sha256 AND e.draft_source_hash=h.sha256'''
            title = """CASE WHEN has_damaging_control(e.title) OR
                (e.status='pending_review' AND (CASE WHEN json_valid(e.provenance) THEN json_extract(e.provenance,'$.kind') END)
                 IN ('machine_rewrite','json_escape_recovery','inline_double_escape_l187','json_math_opener_l187')
                 AND (has_suspected_tex_tab(e.title) OR has_suspected_tex_newline(e.title)))
                THEN s.title ELSE COALESCE(NULLIF(e.title,''),s.title) END"""
        body_match = 'ma.uid=e.uid AND ma.revision=e.revision AND ma.source_hash=e.source_hash AND ma.draft_sha256=source_sha256(e.markdown)'
        math_scanned = f"EXISTS(SELECT 1 FROM body_audit.body_math_scan ma WHERE {body_match})" if math_available else '0'
        math_issue = f"EXISTS(SELECT 1 FROM body_audit.body_math_scan ma WHERE {body_match} AND (ma.fallbacks>0 OR ma.warning=1))" if math_available else '0'
        hint_match = 'mh.uid=e.uid AND mh.revision=e.revision AND mh.source_hash=e.source_hash AND mh.draft_sha256=source_sha256(e.markdown)'
        bare_issue = f"EXISTS(SELECT 1 FROM body_audit.body_math_hints mh WHERE {hint_match} AND mh.bare_ascii=1)" if hint_available else '0'
        escaped_issue = f"EXISTS(SELECT 1 FROM body_audit.body_math_hints mh WHERE {hint_match} AND mh.doubled_escape=1)" if hint_available else '0'
        hint_scanned = f"EXISTS(SELECT 1 FROM body_audit.body_math_hints mh WHERE {hint_match} AND mh.unparsed=0)" if hint_available else '0'
        machine_issue = "EXISTS(SELECT 1 FROM editorial.editorial_machine_review mr WHERE mr.uid=e.uid AND mr.revision=e.revision AND mr.verdict='needs_revision')" if machine_available else '0'
        machine_unreviewed = "(e.uid IS NOT NULL AND NOT EXISTS(SELECT 1 FROM editorial.editorial_machine_review mr WHERE mr.uid=e.uid AND mr.revision=e.revision AND mr.model NOT LIKE 'l188-carried:%' AND mr.model NOT LIKE 'l188-targeted:%'))" if machine_available else '0'
        control_issue = '(has_suspicious_control(e.markdown) OR has_suspicious_control(e.title) OR has_suspected_tex_newline(e.markdown) OR has_suspected_tex_newline(e.title))' if editorial else '0'
        variant_issue = "EXISTS(SELECT 1 FROM variant_audit.variant_math_issue va WHERE va.uid=rm.uid AND va.value_sha256=source_sha256(rm.variant))" if variant_available else '0'
        variant_unscanned = "(rm.variant IS NOT NULL AND trim(rm.variant)!='' AND NOT EXISTS(SELECT 1 FROM variant_audit.variant_math_scan vs WHERE vs.uid=rm.uid AND vs.value_sha256=source_sha256(rm.variant)))" if variant_available else '0'
        source_issue = '0'
        if source_available:
            joins += ''' LEFT JOIN editorial.editorial es ON es.uid=s.problem_uid AND es.in_source=1
                AND es.source_hash=h.sha256 AND (COALESCE(es.markdown,'')='' OR es.draft_source_hash=h.sha256)'''
            source_issue = "EXISTS(SELECT 1 FROM editorial.editorial_source_findings sf WHERE sf.uid=es.uid AND sf.source_hash=h.sha256)"
        audit_available = bool(editorial and reviews)
        audit_expr = 'NULL'
        review_needs = review_consistent = 'NULL'
        if audit_available:
            joins += ''' LEFT JOIN editorial.editorial er ON er.uid=s.problem_uid AND er.in_source=1
                AND er.source_hash=h.sha256 AND (COALESCE(er.markdown,'')='' OR er.draft_source_hash=h.sha256)'''
            audit_expr = '''CASE WHEN er.uid IS NULL THEN NULL ELSE EXISTS(
                SELECT 1 FROM reviews.research_reviews rr WHERE rr.uid=s.problem_uid
                AND rr.source_hash=h.sha256 AND rr.draft_revision=er.revision) END'''
            review_needs = '''CASE WHEN er.uid IS NULL THEN NULL ELSE EXISTS(
                SELECT 1 FROM reviews.research_reviews rr WHERE rr.uid=s.problem_uid
                AND rr.source_hash=h.sha256 AND rr.draft_revision=er.revision AND rr.kind='needs_revision') END'''
            review_consistent = '''CASE WHEN er.uid IS NULL THEN NULL ELSE EXISTS(
                SELECT 1 FROM reviews.research_reviews rr WHERE rr.uid=s.problem_uid
                AND rr.source_hash=h.sha256 AND rr.draft_revision=er.revision AND rr.kind='consistent') END'''
        where, params = [], []
        if query:
            term = '%' + _escape_like(query) + '%'
            where.append(f"(s.problem_uid LIKE ? ESCAPE '\\' OR {title} LIKE ? ESCAPE '\\' OR s.statement LIKE ? ESCAPE '\\' "
                         "OR mc.name_zh LIKE ? ESCAPE '\\' OR mc.name_en LIKE ? ESCAPE '\\' "
                         "OR mb.name_zh LIKE ? ESCAPE '\\' OR mb.name_en LIKE ? ESCAPE '\\')")
            params.extend([term, term, term, term, term, term, term])
        if msc:
            prefix = _escape_like(msc) + '%'
            card_secondary = _json_array('p.msc_secondary_json')
            canonical_secondary = _json_array('cp.msc_secondary')
            where.append("(p.msc_primary LIKE ? ESCAPE '\\' OR cp.msc_primary LIKE ? ESCAPE '\\' "
                         f"OR EXISTS(SELECT 1 FROM json_each({card_secondary}) j WHERE j.type='text' AND j.value LIKE ? ESCAPE '\\') "
                         f"OR EXISTS(SELECT 1 FROM json_each({canonical_secondary}) j WHERE j.type='text' AND j.value LIKE ? ESCAPE '\\'))")
            params.extend([prefix, prefix, prefix, prefix])
        if state:
            where.append('cp.status=?')
            params.append(state)
        if audit in ('noted', 'pending'):
            where.append(f'({audit_expr})=?')
            params.append(1 if audit == 'noted' else 0)
        elif audit:
            where.append('(' + {'needs_revision': review_needs, 'consistent': review_consistent}[audit] + ')=1')
        if issue:
            where.append({'math': math_issue, 'machine': machine_issue, 'machine_unreviewed': machine_unreviewed,
                          'unscanned': f'(e.uid IS NOT NULL AND NOT {math_scanned})', 'source': source_issue,
                          'variant': variant_issue, 'variant_unscanned': variant_unscanned, 'control': control_issue,
                          'source_symbol': 'has_pictographic_source_symbol(s.statement)',
                          'bare_math': bare_issue, 'escaped_math': escaped_issue,
                          'hints_unscanned': f'(e.uid IS NOT NULL AND NOT {hint_scanned})'}[issue])
        condition = ' WHERE ' + ' AND '.join(where) if where else ''
        total = db.execute('SELECT count(*) ' + joins + condition, params).fetchone()[0]
        rows = db.execute(f'''SELECT s.problem_uid AS uid,{title} AS title,cp.status,p.msc_primary AS card_msc,
             cp.msc_primary AS canonical_msc,COALESCE(NULLIF(mc.name_zh,''),NULLIF(mc.name_en,''),NULLIF(mb.name_zh,''),mb.name_en) AS msc_name,
             CASE WHEN COALESCE(NULLIF(mc.name_zh,''),NULLIF(mc.name_en,'')) IS NULL THEN 'branch' ELSE 'exact' END AS msc_name_scope,
             p.msc_secondary_json AS card_secondary,cp.msc_secondary AS canonical_secondary,cp.review_state,p.label AS card_label,
             p.paper_time_status,p.flag_for_human,{audit_expr} AS current_review_note,
             {review_needs} AS review_needs,{review_consistent} AS review_consistent,
             {math_issue} AS math_issue,{machine_issue} AS machine_issue,{machine_unreviewed} AS machine_unreviewed,{source_issue} AS source_issue,
             {variant_issue} AS variant_issue,{variant_unscanned} AS variant_unscanned,
             {control_issue} AS control_issue,{bare_issue} AS bare_issue,{escaped_issue} AS escaped_issue,
             has_pictographic_source_symbol(s.statement) AS source_symbol_hint {joins}{condition}
             ORDER BY s.problem_uid LIMIT ? OFFSET ?''', [*params, limit, offset]).fetchall()
        has_external_status = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='problem_external_status'").fetchone() is not None
        from site_app.problem_status_lts import lookup as lookup_external_status, summarize as summarize_external_status
        items = []
        for row in rows:
            item = dict(row)
            secondary = []
            for key in ('card_secondary', 'canonical_secondary'):
                try:
                    values = json.loads(item[key] or '[]')
                except (ValueError, TypeError):
                    values = []
                if isinstance(values, list):
                    secondary.extend(value for value in values if isinstance(value, str) and value not in secondary)
            item['secondary'] = secondary
            item['external_status'] = lookup_external_status(db, item['uid']) if has_external_status else []
            item['external_status_summary'] = summarize_external_status(item['external_status'])
            items.append(item)
        return {'items': items, 'total': total, 'offset': offset, 'limit': limit,
                'query': query, 'msc': msc, 'state': state, 'audit': audit, 'audit_available': audit_available,
                'issue': issue, 'math_available': math_available, 'machine_available': machine_available,
                'source_available': source_available, 'variant_available': variant_available, 'control_available': bool(editorial),
                'hint_available': hint_available}
