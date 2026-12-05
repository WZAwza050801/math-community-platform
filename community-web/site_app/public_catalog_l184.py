"""Opt-in, loopback-only reader for the prototype's experimental public snapshots.

This trusts the locally configured publication service to enforce approval and
withdrawal. It never queries the candidate endpoints or forwards user credentials.
"""
from __future__ import annotations

import json
import hashlib
import hmac
import os
import re
import ssl
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.responses import RedirectResponse

from site_app.db import connect
from site_app.public_catalog_links_l184 import projection_digest, visible_links
from site_app.research_access_l184 import enabled as research_guard_enabled

_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}\Z')
_MAX_RESPONSE = 1024 * 1024
_ENCODED_CONTROL = re.compile(r'%(?:0[0-9a-f]|1[0-9a-f]|7f|5c)', re.IGNORECASE)
_DOMAINS = (('number-theory', '数论'), ('analysis', '分析学'), ('algebra', '代数学'),
            ('algebraic-geometry', '代数几何'), ('combinatorics-and-graph-theory', '组合与图论'),
            ('geometry', '几何学'), ('topology', '拓扑学'), ('pde-and-numerics', '偏微分方程与数值计算'),
            ('logic-and-tcs', '数理逻辑与理论计算机'))


def _needs_separate_formula(statement: str, latex: str) -> bool:
    """Mirror problem-math delimiters, without treating prose or code as formulas."""
    if not statement or not latex.strip():
        return False

    def escaped(position: int) -> bool:
        start = position
        while start and statement[start - 1] == '\\':
            start -= 1
        return (position - start) % 2 == 1

    def closing(delimiter: str, start: int, single_line: bool) -> int:
        pos = start
        line_end = statement.find('\n', start) if single_line else -1
        while (pos := statement.find(delimiter, pos)) != -1:
            if line_end != -1 and pos > line_end:
                return -1
            if (not escaped(pos) and not (delimiter == '$' and statement[pos:pos + 2] == '$$')
                    and not (delimiter == '$' and (pos == 0 or statement[pos - 1].isspace()))):
                return pos
            pos += len(delimiter)
        return -1

    i = 0
    while i < len(statement):
        if statement[i] == '`' and not escaped(i):
            fence = '```' if statement.startswith('```', i) else '`'
            end = closing(fence, i + len(fence), fence == '`')
            if end >= 0:
                i = end + len(fence)
                continue
        opener = closer = ''
        if not escaped(i):
            if statement.startswith('$$', i):
                opener = closer = '$$'
            elif statement.startswith(r'\(', i):
                opener, closer = r'\(', r'\)'
            elif statement.startswith(r'\[', i):
                opener, closer = r'\[', r'\]'
            elif (statement[i] == '$' and i + 1 < len(statement)
                  and not statement[i + 1].isspace() and statement[i + 1] != '$'):
                opener = closer = '$'
        if not opener:
            i += 1
            continue
        end = closing(closer, i + len(opener), opener == '$')
        if end < 0:
            i += len(opener)
            continue
        if statement[i + len(opener):end].strip() == latex.strip():
            return False
        i = end + len(closer)
    return True


def install(app):
    raw_port = os.environ.get('PUBLIC_RESEARCH_PORT', '')
    tls_context = None
    service_key = None
    raw_ca = os.environ.get('PUBLIC_RESEARCH_CA_FILE', '')
    if (os.environ.get('PUBLIC_RESEARCH_EXPERIMENT') == '1' and raw_ca
            and re.fullmatch(r'[0-9]{1,5}', raw_port) and 1 <= int(raw_port) <= 65535
            and app.state.settings.env == 'staging'):
        try:
            ca = Path(raw_ca)
            if not ca.is_absolute() or not ca.is_file():
                raise ValueError('CA file must be an existing absolute path')
            ca_data = ca.read_bytes()
            if not ca_data or len(ca_data) > 262144:
                raise ValueError('Invalid CA size')
            tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            tls_context.minimum_version = ssl.TLSVersion.TLSv1_2
            tls_context.load_verify_locations(cadata=ca_data.decode('ascii'))
            service_key = hashlib.sha256(ca_data).hexdigest()
        except (OSError, ValueError, UnicodeError, ssl.SSLError):
            tls_context = None
    app.state.public_catalog_port = int(raw_port) if tls_context is not None else None

    def available(request):
        if (not research_guard_enabled(request) or not request.app.state.research_role_guard
                or not request.app.state.public_catalog_port):
            raise HTTPException(404, 'Not found')
        return request.app.state.public_catalog_port

    def fetch(request, path, params=None):
        port = available(request)
        try:
            with httpx.Client(verify=tls_context, trust_env=False, follow_redirects=False, timeout=3.0) as client:
                with client.stream('GET', f'https://127.0.0.1:{port}{path}', params=params,
                                   headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'}) as response:
                    if response.status_code == 404:
                        raise HTTPException(404, 'Not found')
                    if (response.status_code != 200 or response.headers.get('content-encoding', 'identity').strip().lower() != 'identity'
                            or 'no-store' not in response.headers.get('cache-control', '').lower()
                            or response.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json'):
                        raise ValueError('Invalid upstream response')
                    chunks, size = [], 0
                    deadline = time.monotonic() + 8
                    for chunk in response.iter_raw():
                        size += len(chunk)
                        if size > _MAX_RESPONSE or time.monotonic() > deadline:
                            raise ValueError('Oversized upstream response')
                        chunks.append(chunk)
            return json.loads(b''.join(chunks))
        except (httpx.HTTPError, ValueError, UnicodeError, RecursionError):
            raise HTTPException(503, 'Public catalog unavailable') from None

    def text(value, maximum=50000):
        if not isinstance(value, str) or len(value) > maximum:
            raise ValueError('Invalid public field')
        return value

    def identity(value):
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise ValueError('Invalid identifier')
        return value

    def version(value):
        if type(value) is not int or value < 1:
            raise ValueError('Invalid version')
        return value

    def listing(request, q, domain, page):
        if domain and domain not in dict(_DOMAINS):
            raise HTTPException(422, 'Invalid domain')
        raw = fetch(request, '/api/public/cards', {'q': q, 'domain': domain, 'page': page, 'page_size': 20})
        try:
            if (not isinstance(raw, dict) or not isinstance(raw.get('items'), list) or len(raw['items']) > 20
                    or type(raw.get('total')) is not int or raw['total'] < 0
                    or raw.get('page') != page or raw.get('page_size') != 20):
                raise ValueError('Invalid listing')
            items = [{'problem_id': identity(item['problem_id']), 'reviewed_version': version(item['reviewed_version']),
                      'title': text(item['title'], 1000), 'one_sentence': text(item.get('one_sentence', ''), 5000),
                      'primary_domain': text(item.get('primary_domain', ''), 500),
                      'open_status': text(item.get('open_status', ''), 500)} for item in raw['items']]
            return {'items': items, 'total': raw['total'], 'page': page, 'page_size': 20}
        except (AttributeError, KeyError, TypeError, ValueError):
            raise HTTPException(503, 'Public catalog unavailable') from None

    def detail(request, uid):
        try:
            identity(uid)
        except ValueError:
            raise HTTPException(404, 'Not found') from None
        raw = fetch(request, '/api/public/cards/' + uid)
        try:
            if not isinstance(raw, dict) or identity(raw['problem_id']) != uid:
                raise ValueError('Invalid detail')
            statements = raw['statements']
            original = statements['original']
            normalized = statements['normalized']
            summary = statements['reader_summary']
            urls = raw.get('provenance', {}).get('source_urls', [])
            if not isinstance(urls, list) or len(urls) > 100:
                raise ValueError('Invalid sources')
            safe_urls = [value for value in urls if safe_url(value)]
            status = raw.get('open_status', {})
            if not isinstance(status, dict) or type(status.get('human_verified', False)) is not bool:
                raise ValueError('Invalid status')
            evidence = []
            for kind in ('supporting_evidence', 'contradicting_evidence'):
                records = status.get(kind, [])
                if not isinstance(records, list) or len(records) > 100:
                    raise ValueError('Invalid evidence')
                for record in records:
                    if not isinstance(record, dict):
                        raise ValueError('Invalid evidence item')
                    evidence.append({'kind': kind, 'description': text(record.get('description', ''), 10000),
                                     'source_location': text(record.get('source_location', ''), 2000),
                                     'verification_status': text(record.get('verification_status', ''), 500),
                                     'url': record.get('url') if safe_url(record.get('url')) else None})
            projection = {'problem_id': uid, 'reviewed_version': version(raw['reviewed_version']),
                    'identity': {'title': text(raw['identity']['title'], 1000)},
                    'statements': {'original': {'text': text(original.get('text', '')), 'latex': text(original.get('latex', ''))},
                                   'normalized': {'text': text(normalized.get('text', '')), 'latex': text(normalized.get('latex', ''))},
                                   'reader_summary': {'one_sentence': text(summary.get('one_sentence', ''), 5000)}},
                    'classification': {'primary_domain': text(raw.get('classification', {}).get('primary_domain', ''), 500)},
                    'provenance': {'source_urls': safe_urls,
                                   'original_work': text(raw.get('provenance', {}).get('original_work', ''), 2000),
                                   'exact_citation': text(raw.get('provenance', {}).get('exact_citation', ''), 5000)},
                    'open_status': {'status': text(status.get('status', ''), 500),
                                    'confidence_level': text(status.get('confidence_level', ''), 500),
                                    'last_checked_at': text(status.get('last_checked_at', ''), 500),
                                    'human_verified': status.get('human_verified', False), 'evidence': evidence}}
            digest = projection_digest(projection)
            with closing(connect(request.app.state.settings.db_path)) as conn:
                links = visible_links(conn, service_key, uid, digest)
            return {**projection, 'projectionHash': digest, 'discussions': links}
        except sqlite3.Error:
            raise HTTPException(503, 'Public catalog unavailable') from None
        except (AttributeError, KeyError, TypeError, ValueError):
            raise HTTPException(503, 'Public catalog unavailable') from None

    def contribution_namespace(request, uid, given):
        from site_app.errors import ApiError
        if not _ID.fullmatch(uid) or not re.fullmatch(r'[0-9a-f]{64}', given):
            raise ApiError(422, 'invalid_field', '问题关联无效，请重新打开问题。')
        try:
            available(request)
        except HTTPException:
            raise ApiError(409, 'snapshot_unavailable', '问题关联不可用，请核对后重试。') from None
        return service_key

    def validate_contribution_binding(request, uid, given):
        from site_app.errors import ApiError
        namespace = contribution_namespace(request, uid, given)
        try:
            item = detail(request, uid)
        except HTTPException as exc:
            if exc.status_code == 404:
                raise ApiError(409, 'snapshot_unavailable', '问题已撤下或关联已失效，请核对后重试。') from None
            raise ApiError(503, 'snapshot_unavailable', '暂时无法核对问题，请稍后重试。') from None
        if not hmac.compare_digest(given, item['projectionHash']):
            raise ApiError(409, 'snapshot_changed', '已批准的问题内容已变化，请核对后重试。')
        return namespace

    app.state.catalog_contribution_namespace = contribution_namespace
    app.state.validate_catalog_contribution = validate_contribution_binding

    def safe_url(value):
        if (not isinstance(value, str) or len(value) > 2048 or _ENCODED_CONTROL.search(value)
                or any(ord(c) <= 32 or ord(c) == 127 for c in value) or '\\' in value):
            return False
        try:
            parsed = urlsplit(value)
            _ = parsed.port
            return bool(parsed.scheme in ('https', 'http') and parsed.hostname and not parsed.username and not parsed.password)
        except ValueError:
            return False

    @app.get('/api/v1/discussions/{topic_id}/published-problems')
    def api_discussion_problems(request: Request, topic_id: int, page: int = Query(0, ge=0, le=10000)):
        available(request)
        try:
            with closing(connect(request.app.state.settings.db_path)) as conn:
                rows = conn.execute("""SELECT DISTINCT l.problem_id FROM public_catalog_discussions_l184 l
                    JOIN topics t ON t.id=l.topic_id AND t.author_id=l.actor_id
                    JOIN communities c ON c.id=t.community_id
                    JOIN posts p ON p.topic_id=t.id AND p.post_number=1 AND p.author_id=t.author_id
                    WHERE l.service_key=? AND l.topic_id=? AND l.active=1
                    AND t.state='published' AND t.visibility='public' AND c.visibility='public' AND p.state='published'
                    ORDER BY l.problem_id LIMIT 11 OFFSET ?""", (service_key, topic_id, page * 10)).fetchall()
        except sqlite3.Error:
            raise HTTPException(503, 'Public catalog unavailable') from None
        items = []
        for row in rows[:10]:
            try:
                item = detail(request, row['problem_id'])
            except HTTPException as exc:
                if exc.status_code == 404:
                    continue
                raise
            if any(link['topicId'] == topic_id for link in item['discussions']):
                items.append({'problemId': item['problem_id'], 'title': item['identity']['title']})
        return JSONResponse({'items': items, 'nextPage': page + 1 if len(rows) > 10 and page < 10000 else None},
                            headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/published-problems')
    def api_listing(request: Request, q: str = Query('', max_length=100), domain: str = Query('', max_length=64),
                    page: int = Query(1, ge=1, le=5000)):
        return JSONResponse(listing(request, q, domain, page), headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/published-problems/{uid}')
    def api_detail(request: Request, uid: str):
        return JSONResponse(detail(request, uid), headers={'Cache-Control': 'private, no-store'})

    @app.get('/published-problems')
    def page_listing(request: Request, q: str = Query('', max_length=100), domain: str = Query('', max_length=64),
                     page: int = Query(1, ge=1, le=5000)):
        from site_app.main import _page
        try:
            response = _page(request, 'public_catalog.html', {'listing': listing(request, q, domain, page),
                'catalog_query': q, 'catalog_domain': domain, 'catalog_domains': _DOMAINS})
        except HTTPException as exc:
            response = _page(request, 'public_catalog_error.html', {'error_status': exc.status_code})
            response.status_code = exc.status_code
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/published-problems/{uid}')
    def page_detail(request: Request, uid: str):
        from site_app.main import _page
        from site_app.writes import _optional_user
        try:
            item = detail(request, uid)
            with closing(connect(request.app.state.settings.db_path)) as conn:
                user = _optional_user(conn, request)
                csrf = user['csrf'] if user is not None and not user['closed'] else ''
                communities = [dict(row) for row in conn.execute(
                    "SELECT slug,name,topic_premod FROM communities WHERE visibility='public' ORDER BY group_name,name,slug")]
            statement = item['statements']['normalized']['text'] or item['statements']['original']['text']
            latex = item['statements']['normalized']['latex'] or item['statements']['original']['latex']
            response = _page(request, 'public_catalog_detail.html', {'catalog_item': item, 'link_csrf': csrf,
                'supplementary_formula': _needs_separate_formula(statement, latex),
                'discussion_communities': communities})
        except HTTPException as exc:
            response = _page(request, 'public_catalog_error.html', {'error_status': exc.status_code})
            response.status_code = exc.status_code
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/published-problems/{uid}/discussion-links')
    async def link_discussion(request: Request, uid: str):
        from site_app.errors import ApiError
        from site_app.writes import (_body, _check_staff_csrf, _require_posting_allowed,
                                     _require_user, _require_verified, _run)
        payload = await _body(request)
        raw_topic = str(payload.get('topicId', ''))
        given = str(payload.get('projectionHash', ''))
        action = payload.get('action', 'link')
        if not re.fullmatch(r'[1-9][0-9]{0,18}', raw_topic) or int(raw_topic) > 9223372036854775807:
            raise ApiError(422, 'invalid_field', '请填写有效的讨论编号。')
        if not re.fullmatch(r'[0-9a-f]{64}', given) or action not in ('link', 'unlink'):
            raise ApiError(422, 'invalid_field', '关联请求无效，请重新打开问题。')
        with closing(connect(request.app.state.settings.db_path)) as conn:
            user = _require_user(conn, request)
            _require_verified(user)
            if user['closed']:
                raise ApiError(403, 'forbidden', '账号不可用。')
            _check_staff_csrf(user, payload)
        item = detail(request, uid)
        if not hmac.compare_digest(given, item['projectionHash']):
            raise ApiError(409, 'snapshot_changed', '已发布问题已有变化，请重新核对后再关联。')
        topic_id = int(raw_topic)
        with closing(connect(request.app.state.settings.db_path)) as conn:
            def work():
                user = _require_user(conn, request)
                _require_verified(user)
                if user['closed']:
                    raise ApiError(403, 'forbidden', '账号不可用。')
                _check_staff_csrf(user, payload)
                if action == 'link':
                    _require_posting_allowed(conn, user)
                    topic = conn.execute('''SELECT t.id FROM topics t JOIN communities c ON c.id=t.community_id
                        JOIN posts p ON p.topic_id=t.id AND p.post_number=1 AND p.author_id=t.author_id
                        WHERE t.id=? AND t.author_id=? AND t.state='published' AND t.visibility='public'
                        AND c.visibility='public' AND p.state='published' ''',
                        (topic_id, user['forum_user_id'])).fetchone()
                else:
                    topic = conn.execute('SELECT id FROM topics WHERE id=? AND author_id=?',
                                         (topic_id, user['forum_user_id'])).fetchone()
                if topic is None:
                    raise ApiError(404, 'not_found', '没有可关联的本人公开讨论。')
                now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                if action == 'link':
                    conn.execute('''INSERT INTO public_catalog_discussions_l184
                        (service_key,problem_id,projection_hash,topic_id,actor_id,created_at,updated_at,active)
                        VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(service_key,problem_id,projection_hash,topic_id,actor_id)
                        DO UPDATE SET active=1,updated_at=excluded.updated_at''',
                        (service_key, uid, given, topic_id, user['forum_user_id'], now, now))
                else:
                    conn.execute('''UPDATE public_catalog_discussions_l184 SET active=0,updated_at=?
                        WHERE service_key=? AND problem_id=? AND projection_hash=? AND topic_id=? AND actor_id=?''',
                        (now, service_key, uid, given, topic_id, user['forum_user_id']))
            _run(conn, work)
        return RedirectResponse('/published-problems/' + uid, status_code=303,
                                headers={'Cache-Control': 'private, no-store'})
