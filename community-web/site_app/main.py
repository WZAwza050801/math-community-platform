"""主站入口：健康检查、公开 JSON 和阅读页。"""

from __future__ import annotations

import asyncio
import secrets
import re
import json
import hashlib
import os
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from site_app.config import Settings
from site_app.db import connect, init_db, seed_demo
from site_app.errors import ApiError
from site_app.file_uploads import content_disposition
from site_app.recommendations import public_features, related_discussions
from site_app.public_statistics import hot_replies, public_statistics
from site_app.read_api import (
    NEWS_KINDS,
    NEWS_PERIODS,
    NEWS_TIMEZONE,
    community_detail,
    community_index,
    discussion_detail,
    discussion_list,
    home_payload,
    hot_period,
    news_detail,
    news_list,
    problem_detail,
    problem_list,
    public_notices,
    public_attachment,
    search,
    source_detail,
)
from site_app.textutil import normalize_query, parse_blocks, render_blocks
from site_app.reply_visibility import has_restricted
from site_app.research_access_l184 import enabled as research_guard_enabled, may_read_candidates
from site_app.writes import install

ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(ROOT / "templates"))

# W8-09：与 /static/sw.js 的 PUBLIC_PAGE_PATTERNS 保持一致；只有这些路径的匿名 HTML 允许离线缓存。
_OFFLINE_PUBLIC_PATHS = (
    re.compile(r'^/$'),
    re.compile(r'^/communities/?$'),
    re.compile(r'^/communities/[^/]+/?$'),
    re.compile(r'^/discussions/?$'),
    re.compile(r'^/discussions/\d+/?$'),
    re.compile(r'^/news/?$'),
    re.compile(r'^/news/[^/]+/?$'),
    re.compile(r'^/problems/?$'),
    re.compile(r'^/problems/[^/]+/?$'),
    re.compile(r'^/help/?$'),
)


def _offline_cacheable_path(path: str) -> bool:
    return any(pattern.match(path) for pattern in _OFFLINE_PUBLIC_PATHS)


def _content_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _discussion_view_signature(item, user):
    """Fingerprint only the current reader's already-authorized projection."""
    active_user = user if user is not None and not user['closed'] else None
    projection = {
        'viewer': [active_user['forum_user_id'], active_user['csrf']] if active_user else None,
        'targetState': item.get('targetState'),
        'problemUids': item.get('problemUids', []),
        'posts': [{key: post.get(key) for key in
                   ('postNumber', 'version', 'sourceMarkdown', 'blocks', 'attachments', 'quoteRef', 'anonymous')}
                  for post in item['posts']],
    }
    raw = json.dumps(projection, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def _discussion_needs_guard(item, user):
    if user is None or user['closed']:
        return False
    return any(has_restricted(post.get('sourceMarkdown') or '') or post.get('quoteRef') or
               any(inline.get('floorQuote') for block in post['blocks']
                   for inline in block.get('inlines', [])) for post in item['posts'])


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    from site_app.trial_editions import initialize as initialize_trial_editions, installed as trial_editions_installed
    selection = getattr(app.state, 'trial_release_selection', None)
    if settings.db_path.is_file() and not selection:
        with closing(connect(settings.db_path)) as conn:
            if trial_editions_installed(conn):
                raise RuntimeError('A versioned trial index requires trial release mode')
    init_db(settings.db_path)
    if selection:
        with closing(connect(settings.db_path)) as conn, conn:
            from site_app import expert_store
            index = getattr(app.state, 'expert_index', None)
            extra = expert_store.admitted(conn) - app.state.campus_trial_uids if index else set()
            initialize_trial_editions(conn, app.state.campus_trial_uids, selection,
                                      os.environ['PROBLEM_EDITORIAL_DB'], extra=extra)
            if index:
                expert_store.initialize(conn, index, app.state.expert_snapshot)
            from site_app.trial_traffic import PageCounter, initialize as initialize_traffic
            from site_app import reading_corrections
            reading_corrections.initialize(conn)
            initialize_traffic(conn)
            from site_app.academic_identity import SCHEMA as identity_schema
            conn.executescript(identity_schema)
            from site_app import audit_store
            audit_store.initialize(conn)
            from site_app import news_threads
            news_threads.initialize(conn)
            app.state.page_counter = PageCounter(settings.db_path)
            app.state.browse_slots = asyncio.Semaphore(6)
    if settings.demo_fixtures:
        with connect(settings.db_path) as conn:
            seed_demo(conn)
    if (getattr(app.state, 'public_catalog_port', None) and getattr(app.state, 'internal_archive', False)
            and getattr(app.state, 'research_access_mode', None) == 'campus' and app.state.research_role_guard):
        from site_app.public_catalog_links_l184 import initialize
        with connect(settings.db_path) as conn:
            initialize(conn)
    if selection and settings.env == 'staging' and not settings.demo_fixtures:
        from site_app.welcome_mail import delivery_worker
        # Keep one idle connection open so the last request never has to rebuild
        # the shared WAL files. All real transactions still use their own connection.
        # Offline trial archives require a sidecar-free store after shutdown.
        online = getattr(app.state, 'campus_library', None) is not None
        with closing(connect(settings.db_path)) if online else nullcontext() as keeper:
            if online and keeper.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
                raise RuntimeError('Campus catalog requires SQLite WAL')
            async with delivery_worker(app):
                yield
    else:
        yield


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.check()
    app = FastAPI(title="数学社区", lifespan=lifespan)
    app.state.settings = settings
    from site_app.research_contributions import RESEARCH_CONTRIBUTIONS
    app.state.research_contributions = RESEARCH_CONTRIBUTIONS
    app.state.research_role_guard = os.environ.get('PROBLEM_RESEARCH_ROLE_GUARD', '1') == '1'
    from site_app.public_catalog_l184 import install as install_public_catalog
    install_public_catalog(app)
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

    @app.middleware('http')
    async def protect_internal_research(request: Request, call_next):
        path = request.url.path
        if research_guard_enabled(request) and (path == '/internal' or path.startswith('/internal/')):
            try:
                with _conn(request) as conn:
                    from site_app.research_access_l184 import may_review_candidates
                    is_trial_discussion = (getattr(app.state, 'campus_trial_members', False)
                                           and request.method == 'GET'
                                           and path.startswith('/internal/problems/') and path.endswith('/discuss')
                                           and path.count('/') == 4)
                    allowed = (may_read_candidates(conn, request) if is_trial_discussion
                               else may_review_candidates(conn, request))
            except (OSError, sqlite3.Error):
                return HTMLResponse('服务暂不可用。', status_code=503, headers={'Cache-Control': 'no-store'})
            if not allowed:
                return HTMLResponse('内容不存在或不可访问。', status_code=404, headers={'Cache-Control': 'no-store'})
        response = await call_next(request)
        if research_guard_enabled(request) and not path.startswith('/static/'):
            response.headers['Cache-Control'] = 'private, no-store'
        elif not path.startswith('/static/'):
            if request.cookies.get('session'):
                # W8-09：带登录身份的页面永不进入共享缓存或离线缓存，换号后不串页。
                response.headers['Cache-Control'] = 'private, no-store'
            elif not path.startswith('/api/') and 'cache-control' not in response.headers:
                # W8-09：只有公开读路径的匿名 HTML 允许 Service Worker 离线缓存，
                # 且 HTTP 缓存每次回源核对；账户、站务、检索等一律 no-store。
                response.headers['Cache-Control'] = 'no-cache' if _offline_cacheable_path(path) else 'no-store'
        return response

    @app.get('/api/v1/campus-trial-access')
    def campus_trial_access(request: Request):
        headers = {'Cache-Control': 'private, no-store'}
        if not research_guard_enabled(request) or not getattr(app.state, 'campus_trial_members', False):
            return Response(status_code=404, headers=headers)
        try:
            with _conn(request) as conn:
                allowed = may_read_candidates(conn, request)
        except (OSError, sqlite3.Error):
            return Response(status_code=503, headers=headers)
        return Response(status_code=204 if allowed else 404, headers=headers)

    @app.get('/api/v1/research-page-access')
    def research_page_access(request: Request, kind: str = '', uid: str = ''):
        """Narrow recheck for already-rendered experimental internal pages."""
        headers = {'Cache-Control': 'private, no-store'}
        if (not research_guard_enabled(request) or kind not in {'index', 'cards', 'card', 'editorial', 'editorial_queue'}
                or len(uid) > 256 or (kind in {'card', 'editorial'}) != bool(uid)):
            return Response(status_code=404, headers=headers)
        try:
            with _conn(request) as conn:
                from site_app.research_access_l184 import may_review_candidates
                if not may_review_candidates(conn, request):
                    return Response(status_code=404, headers=headers)
                if kind in {'cards', 'card'}:
                    found = conn.execute('SELECT 1 FROM research_cards WHERE id=?', (uid,)).fetchone() if uid else conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_cards'").fetchone()
                    if not found:
                        return Response(status_code=404, headers=headers)
            if kind in {'editorial', 'editorial_queue', 'index'}:
                name = 'PROBLEM_METADATA_DB' if kind == 'index' else 'PROBLEM_EDITORIAL_DB'
                path = os.environ.get(name)
                if not path:
                    return Response(status_code=503, headers=headers)
                from site_app.problem_editorial_store import readonly
                with closing(readonly(Path(path))) as data:
                    if kind == 'index':
                        found = data.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='canonical_problem'").fetchone()
                    elif kind == 'editorial':
                        found = data.execute('SELECT 1 FROM editorial WHERE uid=?', (uid,)).fetchone()
                    else:
                        found = data.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='editorial'").fetchone()
                    if not found:
                        return Response(status_code=404, headers=headers)
        except (OSError, sqlite3.Error, ValueError):
            return Response(status_code=503, headers=headers)
        return Response(status_code=204, headers=headers)

    @app.exception_handler(ApiError)
    async def on_api_error(request: Request, exc: ApiError):
        if request.url.path.startswith("/api/"):
            return JSONResponse(exc.body(), status_code=exc.status)
        return templates.TemplateResponse(
            request,
            "error.html",
            {"message": exc.message, "error_status": exc.status, "query": "", "scope": "all"},
            status_code=exc.status,
        )

    @app.exception_handler(RequestValidationError)
    async def on_request_validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith('/api/') or request.method != 'GET':
            return await request_validation_exception_handler(request, exc)
        return templates.TemplateResponse(
            request, 'error.html',
            {'message': '链接参数无效，请检查地址后重试。', 'error_status': 422, 'query': '', 'scope': 'all'},
            status_code=422,
        )

    @app.get("/health/live")
    def health():
        return {"status": "live"}

    @app.get("/manifest.webmanifest")
    def web_manifest():
        response = FileResponse(ROOT / "static" / "manifest.webmanifest",
                                media_type="application/manifest+json")
        response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @app.get("/sw.js")
    def service_worker():
        # W8-09：Service Worker 必须由根路径提供，作用域才能覆盖全站。
        response = FileResponse(ROOT / "static" / "sw.js", media_type="application/javascript")
        response.headers["Cache-Control"] = "no-cache"
        response.headers["Service-Worker-Allowed"] = "/"
        return response

    @app.get("/api/v1/capabilities")
    def capabilities():
        return JSONResponse({"topicKind": True, "postCorrection": True,
                             "researchContributionKinds": list(RESEARCH_CONTRIBUTIONS)}, headers={"Cache-Control": "no-store"})

    @app.post("/api/v1/content/preview")
    async def content_preview(request: Request):
        headers = {"Cache-Control": "private, no-store"}
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 400000:
                return JSONResponse({"message": "正文过长，无法预览。"}, status_code=422, headers=headers)
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return JSONResponse({"message": "预览请求无效。"}, status_code=400, headers=headers)
        source = payload.get("sourceMarkdown") if isinstance(payload, dict) else None
        if not isinstance(source, str) or len(source) > 50000:
            return JSONResponse({"message": "正文无效或过长，无法预览。"}, status_code=422, headers=headers)
        try:
            source.encode("utf-8")
        except UnicodeEncodeError:
            return JSONResponse({"message": "正文包含无效字符，无法预览。"}, status_code=422, headers=headers)
        blocks = parse_blocks(source)
        if any(item.get('floorQuote') for block in blocks if block['type'] == 'paragraph' for item in block['inlines']):
            from site_app.inline_quotes import resolve_inline_quotes
            from site_app.writes import _optional_user
            with _conn(request) as conn:
                conn.execute('BEGIN')
                resolve_inline_quotes(conn, blocks, _optional_user(conn, request), forum_ok=_forum_ok(request))
        return JSONResponse({"html": render_blocks(blocks), "blocks": blocks}, headers=headers)

    @app.get("/api/v1/home")
    def api_home(request: Request):
        with _conn(request) as conn:
            return home_payload(conn, _origin(request), forum_ok=_forum_ok(request))

    @app.get("/api/v1/news")
    def api_news(request: Request, cursor: str | None = None, limit: int = 20, period: str = "all",
                 date: str | None = None, kind: str = "all"):
        with _conn(request) as conn:
            return news_list(conn, _origin(request), cursor=cursor, limit=limit, period=period,
                             selected_date=date, kind=kind)

    @app.get("/api/v1/news/{slug}")
    def api_news_detail(slug: str, request: Request):
        with _conn(request) as conn:
            return news_detail(conn, _origin(request), slug, include_research=may_read_candidates(conn, request))

    @app.get("/api/v1/communities")
    def api_communities(request: Request):
        with _conn(request) as conn:
            return community_index(conn)

    @app.get("/api/v1/communities/{slug}")
    def api_community(slug: str, request: Request, sort: str = "activity", cursor: str | None = None, limit: int = 20,
                      kind: str = 'all', researchContributionKind: str = 'all'):
        with _conn(request) as conn:
            return community_detail(conn, _origin(request), slug, sort=sort, cursor=cursor, limit=limit,
                                    forum_ok=_forum_ok(request), kind=kind,
                                    research_contribution_kind=researchContributionKind)

    @app.get("/api/v1/discussions")
    def api_discussions(request: Request, sort: str = "new", community: str | None = None, cursor: str | None = None, limit: int = 20):
        with _conn(request) as conn:
            return discussion_list(conn, _origin(request), sort=sort, community=community, cursor=cursor, limit=limit, forum_ok=_forum_ok(request))

    @app.get("/api/v1/discussions/{topic_id}")
    def api_discussion(topic_id: int, request: Request, postNumber: int | None = None):
        from site_app.writes import _optional_user
        with _conn(request) as conn:
            conn.execute('BEGIN')
            item = discussion_detail(conn, _origin(request), topic_id, post_number=postNumber, forum_ok=_forum_ok(request),
                                     viewer=_optional_user(conn, request), include_research=may_read_candidates(conn, request))
        return JSONResponse(item, headers={"Cache-Control": "no-store"})

    @app.get('/api/v1/discussions/{topic_id}/post-window')
    def api_discussion_window(topic_id: int, request: Request, postNumber: int | None = None,
                              after: int | None = None, before: int | None = None,
                              order: str = 'oldest', author: str = 'all', limit: int = 20):
        from site_app.discussion_window import discussion_window
        from site_app.writes import _optional_user
        with _conn(request) as conn:
            conn.execute('BEGIN')
            item = discussion_window(conn, _origin(request), topic_id, post_number=postNumber, after=after,
                                     before=before, order=order, author=author, limit=limit,
                                     forum_ok=_forum_ok(request), viewer=_optional_user(conn, request),
                                     include_research=may_read_candidates(conn, request))
        return JSONResponse(item, headers={'Cache-Control': 'no-store'})

    @app.get("/api/v1/attachments/{attachment_id}/content")
    def api_attachment_content(attachment_id: str, request: Request):
        from site_app.writes import _optional_user
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                   "Content-Security-Policy": "sandbox", "Cross-Origin-Resource-Policy": "same-origin"}
        try:
            with _conn(request) as conn:
                conn.execute('BEGIN')
                attachment = public_attachment(conn, attachment_id, forum_ok=_forum_ok(request), viewer=_optional_user(conn, request))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)
        headers['Content-Disposition'] = content_disposition(attachment['name'], attachment['media_type'])
        return Response(attachment["content"], media_type=attachment["media_type"], headers=headers)

    def pdf_preview_headers():
        return {
            'Cache-Control': 'private, no-store',
            'X-Content-Type-Options': 'nosniff',
            'Referrer-Policy': 'no-referrer',
            'Content-Security-Policy': "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                                       "worker-src 'self' blob:; connect-src 'self'; img-src 'self' data: blob:; "
                                       "font-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
        }

    @app.get('/pdf-preview/{scope}/{attachment_id}')
    def pdf_preview(scope: str, attachment_id: str, request: Request):
        from site_app.writes import _now, _optional_user, _require_user

        headers = pdf_preview_headers()
        try:
            if scope not in {'public', 'draft'} or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', attachment_id):
                raise ApiError(404, 'not_found', '附件不存在。')
            with _conn(request) as conn:
                conn.execute('BEGIN')
                if scope == 'public':
                    item = public_attachment(conn, attachment_id, forum_ok=_forum_ok(request), viewer=_optional_user(conn, request), include_content=False)
                    path = f'/api/v1/attachments/{attachment_id}/content'
                else:
                    user = _require_user(conn, request)
                    item = conn.execute('SELECT name,media_type,length(content) AS content_length FROM attachment_uploads '
                        'WHERE id=? AND actor_id=? AND consumed_topic IS NULL AND expires_at>?',
                        (attachment_id, user['forum_user_id'], _now())).fetchone()
                    path = f'/api/v1/me/file-drafts/{attachment_id}/content'
                if item is None or item['media_type'] != 'application/pdf' or item['content_length'] is None:
                    raise ApiError(404, 'not_found', 'PDF 附件不存在或不可访问。')
            return templates.TemplateResponse(request, 'pdf_preview.html', {'pdf_path': path, 'pdf_name': item['name']}, headers=headers)
        except ApiError as exc:
            return HTMLResponse('PDF 附件不存在或不可访问。', status_code=exc.status, headers=headers)

    @app.get('/pdf-preview/{scope}/{topic_id}/{post_number}/{attachment_id}')
    def pending_reply_pdf_preview(scope: str, topic_id: int, post_number: int, attachment_id: str, request: Request):
        from site_app.writes import _pending_reply_attachment, _require_user

        headers = pdf_preview_headers()
        try:
            if scope not in {'own-reply', 'staff-reply'}:
                raise ApiError(404, 'not_found', '附件不存在。')
            with _conn(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                item = _pending_reply_attachment(conn, user, topic_id, post_number, attachment_id,
                                                 staff=scope == 'staff-reply', include_content=False)
                if item['media_type'] != 'application/pdf' or item['content_length'] is None:
                    raise ApiError(404, 'not_found', 'PDF 附件不存在或不可访问。')
            prefix = 'staff' if scope == 'staff-reply' else 'account'
            path = f'/{prefix}/replies/{topic_id}/{post_number}/attachments/{attachment_id}'
            return templates.TemplateResponse(request, 'pdf_preview.html', {'pdf_path': path, 'pdf_name': item['name']}, headers=headers)
        except ApiError as exc:
            return HTMLResponse('PDF 附件不存在或不可访问。', status_code=exc.status, headers=headers)

    @app.get('/pdf-preview/{scope}/{topic_id}/{attachment_id}')
    def pending_topic_pdf_preview(scope: str, topic_id: int, attachment_id: str, request: Request):
        from site_app.writes import _pending_topic_attachment, _require_user

        headers = pdf_preview_headers()
        try:
            if scope not in {'own-topic', 'staff-topic'}:
                raise ApiError(404, 'not_found', '附件不存在。')
            with _conn(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                item = _pending_topic_attachment(conn, user, topic_id, attachment_id,
                                                 staff=scope == 'staff-topic', include_content=False)
                if item['media_type'] != 'application/pdf' or item['content_length'] is None:
                    raise ApiError(404, 'not_found', 'PDF 附件不存在或不可访问。')
            prefix = 'staff' if scope == 'staff-topic' else 'account'
            path = f'/{prefix}/topics/{topic_id}/attachments/{attachment_id}'
            return templates.TemplateResponse(request, 'pdf_preview.html', {'pdf_path': path, 'pdf_name': item['name']}, headers=headers)
        except ApiError as exc:
            return HTMLResponse('PDF 附件不存在或不可访问。', status_code=exc.status, headers=headers)

    @app.get('/api/v1/attachments/{attachment_id}/thumbnail')
    def api_attachment_thumbnail(attachment_id: str, request: Request):
        from site_app.thumbnail import image_thumbnail
        from site_app.writes import _optional_user
        headers = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _conn(request) as conn:
                conn.execute('BEGIN')
                attachment = public_attachment(conn, attachment_id, forum_ok=_forum_ok(request), viewer=_optional_user(conn, request))
            data = image_thumbnail(attachment['content'], attachment['media_type'])
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)
        return Response(data, media_type='image/png', headers=headers)

    @app.get("/api/v1/problems")
    def api_problems(request: Request, cursor: str | None = None, limit: int = 20):
        with _conn(request) as conn:
            return problem_list(conn, _origin(request), cursor=cursor, limit=limit,
                                include_research=may_read_candidates(conn, request))

    @app.get("/api/v1/problems/{uid}")
    def api_problem(uid: str, request: Request):
        with _conn(request) as conn:
            return problem_detail(conn, _origin(request), uid, include_research=may_read_candidates(conn, request))

    @app.get("/api/v1/sources/{source_id}")
    def api_source(source_id: str, request: Request):
        with _conn(request) as conn:
            return source_detail(conn, source_id, include_research=may_read_candidates(conn, request))

    @app.get("/api/v1/search")
    def api_search(request: Request, q: str = "", scope: str = "all", cursor: str | None = None, limit: int = 20,
                   community: str | None = None, kind: str | None = None):
        with _conn(request) as conn:
            return search(conn, _origin(request), q=q, scope=scope, cursor=cursor, limit=limit, community=community,
                          kind=kind, include_research=may_read_candidates(conn, request))

    @app.get("/", response_class=HTMLResponse)
    def page_home(request: Request):
        with _conn(request) as conn:
            conn.execute('BEGIN')
            home = home_payload(conn, _origin(request), forum_ok=_forum_ok(request))
            now = _content_now()
            notices = public_notices(conn, now)
            features = public_features(conn, now) if _forum_ok(request) else []
            visible = may_read_candidates(conn, request)
            stats = public_statistics(conn, _forum_ok(request), include_research=visible)
            library = getattr(request.app.state, 'campus_library', None)
            reading = library.highlights(conn) if library and visible else None
        selected = request.query_params.get('featured', '0')
        index = int(selected) % len(features) if features and re.fullmatch(r'[0-9]{1,6}', selected) else 0
        return _page(request, "home.html", {"home": home, 'notices': notices, 'features': features, 'featureIndex': index, 'siteStats': stats, 'reading': reading})

    @app.get("/help", response_class=HTMLResponse)
    def page_help(request: Request):
        return _page(request, "help.html", {})
    @app.get('/mathlib-graph', response_class=HTMLResponse)
    @app.get('/mathlib-graph/{uid}', response_class=HTMLResponse)
    @app.get('/mathlib-graph/{uid}/nodes/{node_id}', response_class=HTMLResponse)
    def page_mathlib_graph(request: Request):
        from site_app.campus_graph import context

        if not getattr(request.app.state, 'trial_release_selection', None):
            if request.path_params:
                raise ApiError(404, 'not_found', '图谱暂不可用。')
            return _page(request, "mathlib_graph.html", {})
        response = _page(request, 'campus_graph.html', context(request, **request.path_params))
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get("/news", response_class=HTMLResponse)
    def page_news(request: Request, period: str = "all", cursor: str | None = None,
                  date: str | None = None, kind: str = "all"):
        if getattr(request.app.state, 'trial_release_selection', None):
            from site_app.campus_news import archive_links

            period = request.query_params.get('period', 'latest')
            field = request.query_params.get('field', '')
            with _conn(request) as conn:
                from site_app.news_threads import attach_activity
                from site_app.writes import _optional_user
                user = _optional_user(conn, request)
                include = may_read_candidates(conn, request)
                if period in ('hot', 'personal') and not date:
                    from site_app.news_discovery import ranked_list
                    listing = ranked_list(conn, _origin(request), user, period, kind, field, cursor, include)
                else:
                    listing = news_list(conn, _origin(request), cursor=cursor, limit=6,
                                        period='all' if period == 'latest' else period,
                                        latest=period == 'latest' and not date, selected_date=date, kind=kind,
                                        field=field, include_problems=include)
                attach_activity(conn, listing['items'], user)
                from site_app.news_subscriptions import preferences
                subscriptions = preferences(conn, user) if user else None
            return _page(request, 'campus_news_list.html', {
                'subscriptions': subscriptions,
                'listing': listing, 'period': period, 'selected_date': date, 'kind': kind,
                'today': datetime.now(NEWS_TIMEZONE).date().isoformat(),
                **archive_links(period, date, kind, field, cursor, listing['nextCursor']),
            })
        with _conn(request) as conn:
            listing = news_list(conn, _origin(request), cursor=cursor, limit=20, period=period,
                                selected_date=date, kind=kind)
        filters = {"date": date} if date else {"period": period}
        next_url = None
        if listing["nextCursor"]:
            next_url = "/news?" + urlencode({**filters, "kind": kind, "cursor": listing["nextCursor"]})
        kind_urls = {value: "/news?" + urlencode({**filters, "kind": value}) for value in NEWS_KINDS}
        return _page(request, "news_list.html", {
            "listing": listing, "period": period, "periods": NEWS_PERIODS, "next_url": next_url,
            "selected_date": date, "today": datetime.now(NEWS_TIMEZONE).date().isoformat(),
            "kind": kind, "kinds": NEWS_KINDS, "kind_urls": kind_urls,
        })

    @app.get("/news/{slug}", response_class=HTMLResponse)
    def page_news_detail(slug: str, request: Request):
        with _conn(request) as conn:
            item = news_detail(conn, _origin(request), slug, include_research=may_read_candidates(conn, request))
        if getattr(request.app.state, 'trial_release_selection', None):
            from site_app.campus_news import article_context

            with _conn(request) as conn:
                thread = conn.execute("""SELECT m.topic_id FROM news_threads m JOIN news n ON n.id=m.news_id
                    JOIN topics t ON t.id=m.topic_id JOIN communities c ON c.id=t.community_id
                    JOIN posts p ON p.topic_id=t.id AND p.post_number=1
                    WHERE n.slug=? AND t.state='published' AND t.visibility='public'
                    AND c.visibility='public' AND p.state='published'""", (slug,)).fetchone()
            if thread and _forum_ok(request):
                return page_discussion(thread['topic_id'], request, window=1)
            return _page(request, 'campus_news_detail.html', article_context(item, request.query_params))
        return _page(request, "news_detail.html", {"item": item})

    @app.get("/communities", response_class=HTMLResponse)
    def page_communities(request: Request, q: str = ''):
        if len(q) > 100:
            raise ApiError(422, 'invalid_field', '专题搜索不能超过 100 字。')
        q = q.strip()
        with _conn(request) as conn:
            index = community_index(conn)
            from site_app.campus_fields import public_areas
            library = getattr(request.app.state, 'campus_library', None)
            members = library.area_members(conn, public_areas(conn)) if library else {}
            counts = {slug: len(uids) for slug, uids in members.items()}
        normalized = normalize_query(q)
        if normalized:
            groups = []
            for group in index['groups']:
                matches = [item for item in group['communities'] if normalized in normalize_query(
                    ' '.join((item['name'], item['slug'], item['description'])))]
                if matches:
                    groups.append({'name': group['name'], 'communities': matches})
            index = {'groups': groups}
        template = 'campus_communities.html' if getattr(request.app.state, 'trial_release_selection', None) else 'communities.html'
        return _page(request, template, {"index": index, 'directoryQuery': q, 'areaCounts':counts})

    @app.get("/communities/{slug}", response_class=HTMLResponse)
    def page_community(slug: str, request: Request, sort: str = "activity", kind: str = 'all', cursor: str | None = None,
                       researchContributionKind: str = 'all'):
        from site_app.research_contributions import RESEARCH_CONTRIBUTIONS
        from site_app.writes import _optional_user

        if getattr(request.app.state, 'trial_release_selection', None):
            from site_app.campus_communities import community_context

            def listing(conn):
                context = community_context(conn, _optional_user(conn, request), slug,
                                            sort=sort, kind=kind, contribution=researchContributionKind,
                                            cursor=cursor, status=request.query_params.get('status', 'all'),
                                            size=request.query_params.get('size', '10'))
                from site_app.campus_fields import AREAS
                library = getattr(request.app.state, 'campus_library', None)
                if library and slug in AREAS:
                    from site_app.trial_catalog import search as catalog_search
                    picks = catalog_search(conn, field=slug, library=library)
                    context.update(study=picks['items'][:3],studyCount=picks['total'],area=slug)
                return context

            context = _campus_listing(request, listing)
            response = _page(request, 'campus_community.html', context)
            if context['expired']:
                response.status_code = 409
            return response

        selected_kind = None if kind == 'all' else kind
        expired = False
        with _conn(request) as conn:
            try:
                item = community_detail(conn, _origin(request), slug, sort=sort, cursor=cursor, limit=20,
                                        forum_ok=_forum_ok(request), kind=selected_kind,
                                        research_contribution_kind=researchContributionKind)
            except ApiError as exc:
                if exc.code != 'snapshot_expired':
                    raise
                expired = True
                item = community_detail(conn, _origin(request), slug, sort=sort, cursor=None, limit=20,
                                        forum_ok=_forum_ok(request), kind=selected_kind,
                                        research_contribution_kind=researchContributionKind)
                item.update({'items': [], 'pinned': [], 'nextCursor': None, 'topicsState': 'expired'})
            user = _optional_user(conn, request)
            following = bool(user and conn.execute('SELECT 1 FROM community_follows WHERE user_id=? AND community_id=?',
                                                   (user['forum_user_id'], item['id'])).fetchone())
            follow_state = {'following': following, 'csrf': user['csrf']} if user else None
            # W8-12 二级标签：一次批量查询，避免逐条 N+1；没挂标签的话题不出现键。
            from site_app.taxonomy import tags_for_topics
            listed_ids = [topic['id'] for topic in item.get('pinned', [])] + [topic['id'] for topic in item.get('items', [])]
            topic_tags_map = tags_for_topics(conn, listed_ids)
        params = {'sort': sort, **({'kind': kind} if selected_kind else {}),
                  **({'researchContributionKind': researchContributionKind} if researchContributionKind != 'all' else {})}
        prefix = '/communities/' + slug + '?'
        next_href = prefix + urlencode({**params, 'cursor': item['nextCursor']}) if item['nextCursor'] else None
        response = _page(request, "community.html", {"item": item, "sort": sort, 'kind': kind,
                                                       'researchContributionKind': researchContributionKind,
                                                       'researchContributionFilterSupported': True,
                                                       'researchContributionKinds': RESEARCH_CONTRIBUTIONS,
                                                       'newestHref': prefix + urlencode({**params, 'sort': 'new'}),
                                                       'activityHref': prefix + urlencode({**params, 'sort': 'activity'}),
                                                       'hasCursor': bool(cursor), 'nextHref': next_href,
                                                       'refreshHref': prefix + urlencode(params),
                                                       'followAvailable': True, 'followState': follow_state,
                                                       'topicTags': topic_tags_map})
        # W8-09：匿名公开页允许 Service Worker 离线缓存（HTTP 缓存仍需回源核对）；
        # 登录后页面带个人关注状态，一律 private, no-store。
        response.headers['Cache-Control'] = 'private, no-store' if follow_state else 'no-cache'
        if expired:
            response.status_code = 409
        return response

    @app.get("/discussions", response_class=HTMLResponse)
    def page_discussions(request: Request, sort: str = "new", community: str | None = None, cursor: str | None = None,
                         view: str = 'list', media: int = 0, size: int | None = None):
        campus = bool(getattr(request.app.state, 'trial_release_selection', None))
        channel = request.query_params.get('channel','all') if campus else 'all'
        limit = (10 if size is None else size) if campus else 20
        page_links = {}
        if view not in {'list', 'card'} or media not in (0, 1) or limit not in (10, 20, 50):
            raise ApiError(422, 'invalid_field', '讨论列表视图或筛选无效。')
        community = community or None
        expired = False
        with _conn(request) as conn:
            if media or view == 'card':
                # The cursor may be saved in this transaction, so reserve the writer before reading.
                conn.execute('BEGIN IMMEDIATE')
            try:
                listing = discussion_list(conn, _origin(request), sort=sort, community=community, cursor=cursor, limit=limit,
                                          forum_ok=_forum_ok(request), media_only=bool(media), include_thumbnails=view == 'card',
                                          page_links=page_links if campus else None, channel=channel)
            except ApiError as exc:
                if exc.code != 'snapshot_expired':
                    raise
                expired = True
                listing = {'items': [], 'nextCursor': None, 'topicsState': 'expired'}
            communities = community_index(conn)
            if campus:
                totals = _floor_totals(conn, [topic['id'] for topic in listing['items']])
                for topic in listing['items']:
                    topic['floorCount'] = totals.get(topic['id'], 0)
        params = {'sort': sort, **({'community': community} if community else {}),
                  **({'media': '1'} if media else {}), 'view': view}
        if campus and limit != 10:
            params['size'] = limit
        if channel != 'all':
            params['channel'] = channel
        channels = {k:'/discussions?'+urlencode({**params, 'channel':k}) for k in
                    ('all','proof_attempt','new_question','discussion','unanswered')}

        def page_href(token):
            return '/discussions?' + urlencode({**params, 'cursor': token}) if token else None

        next_href = page_href(listing['nextCursor'])
        if page_links:
            page_links['previous'] = page_href(page_links['previous'])
            page_links['pages'] = [(number, page_href(token)) for number, token in page_links['pages']]
        refresh_href = '/discussions?' + urlencode(params)
        view_params = {**params, **({'cursor': cursor} if cursor else {})}
        list_href = '/discussions?' + urlencode({**view_params, 'view': 'list'})
        card_href = '/discussions?' + urlencode({**view_params, 'view': 'card'})
        newest_href = '/discussions?' + urlencode({**params, 'sort': 'new'})
        activity_href = '/discussions?' + urlencode({**params, 'sort': 'activity'})
        response = _page(request, "discussions.html", {"listing": listing, "sort": sort, 'community': community,
                                                        'communities': communities, 'nextHref': next_href, 'channel':channel, 'channels':channels,
                                                        'pageLinks': page_links, 'pageSize': limit,
                                                        'refreshHref': refresh_href, 'view': view, 'media': bool(media),
                                                        'listHref': list_href, 'cardHref': card_href,
                                                        'newestHref': newest_href, 'activityHref': activity_href})
        if expired:
            response.status_code = 409
        return response

    @app.get('/discussions/hot', response_class=HTMLResponse)
    def page_hot_discussions(request: Request, period: str = 'week'):
        with _conn(request) as conn:
            conn.execute('BEGIN')
            listing = hot_period(conn, _origin(request), period=period, forum_ok=_forum_ok(request))
        return _page(request, 'hot_discussions.html', {'listing': listing})

    @app.get("/discussions/{topic_id}", response_class=HTMLResponse)
    def page_discussion(topic_id: int, request: Request, postNumber: int | None = None,
                        window: int = 0, after: int | None = None, before: int | None = None,
                        order: str = 'oldest', author: str = 'all'):
        from site_app.writes import _optional_user
        from site_app.discussion_window import discussion_window
        from site_app.floor_links import floor_path
        from site_app import polls

        if window not in (0, 1):
            raise ApiError(422, 'invalid_field', '楼层窗口参数无效。')

        with _conn(request) as conn:
            conn.execute('BEGIN')
            user = _optional_user(conn, request)
            include_research = may_read_candidates(conn, request)
            campus = bool(getattr(request.app.state, 'trial_release_selection', None))
            view_check = request.headers.get('X-Discussion-View-Check') == '1'
            floor_pages = []
            if window or postNumber is not None or after is not None or before is not None or order != 'oldest' or author != 'all':
                item = discussion_window(conn, _origin(request), topic_id, post_number=postNumber, after=after,
                                         before=before, order=order, author=author, forum_ok=_forum_ok(request), viewer=user,
                                         include_research=include_research,
                                         page_links=floor_pages if campus and not view_check else None)
            else:
                item = discussion_detail(conn, _origin(request), topic_id, post_number=None, forum_ok=_forum_ok(request),
                                         viewer=user, include_research=include_research)
            if view_check:
                active_user = user if user is not None and not user['closed'] else None
                return JSONResponse({'signature': _discussion_view_signature(item, user),
                                     'viewer': active_user['handle'] if active_user else None},
                                    headers={'Cache-Control': 'private, no-store', 'Vary': 'X-Discussion-View-Check'})
            floor_count = _floor_totals(conn, [topic_id]).get(topic_id, 0) if campus else None
            guard_required = (_discussion_needs_guard(item, user) or
                              (research_guard_enabled(request) and bool(item.get('problemUids')) and user is not None))
            guard_signature = _discussion_view_signature(item, user) if guard_required else ''
            topic_author = conn.execute('SELECT u.handle FROM topics t JOIN users u ON u.forum_user_id=t.author_id WHERE t.id=?',
                                        (topic_id,)).fetchone()
            reply_locked = bool(conn.execute('SELECT reply_locked_at FROM topics WHERE id=?', (topic_id,)).fetchone()['reply_locked_at'])
            current_topic = conn.execute('SELECT community_id,version FROM topics WHERE id=?', (topic_id,)).fetchone()
            raw_seed = request.query_params.get('recommendSeed', '0')
            seed = int(raw_seed) if re.fullmatch(r'[0-9]{1,6}', raw_seed) else 0
            recommendations = related_discussions(conn, topic_id, current_topic['community_id'], _content_now(), seed) if _forum_ok(request) else []
            hotReplies = hot_replies(conn, topic_id) if _forum_ok(request) else []
            next_recommend_params = dict(request.query_params)
            next_recommend_params['recommendSeed'] = str((seed + 1) % 1000000)
            next_recommend_href = request.url.path + '?' + urlencode(next_recommend_params) + '#recommendations'
            traceable = set()
            if 'firstHref' in item and item['posts']:
                handles = list({post['author']['handle'] for post in item['posts']})
                placeholders = ','.join('?' for _ in handles)
                traceable = {row['handle'] for row in conn.execute(
                    'SELECT handle FROM users WHERE closed=0 AND handle IN (' + placeholders + ')', handles)}
            # W8-04：首楼匿名时整帖都不显示楼主标记，否则「楼主」会把匿名楼与同作者实名回复连起来。
            opening = conn.execute('SELECT anonymous FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()
            opening_anonymous = bool(opening and opening['anonymous'])
            for post in item['posts']:
                post['isTopicAuthor'] = bool(topic_author and not post.get('anonymous') and not opening_anonymous
                                            and post['author']['handle'] == topic_author['handle'])
                # 匿名楼没有可追踪的账号入口，「只看 TA」一律不出现。
                post['canTraceAuthor'] = bool(not post.get('anonymous') and post['author']['handle'] in traceable)
            if user is not None:
                saved = bool(conn.execute('SELECT 1 FROM topic_bookmarks WHERE user_id=? AND topic_id=?',
                                          (user['forum_user_id'], topic_id)).fetchone())
                bookmark_state = {'saved': saved, 'csrf': user['csrf']}
                floor_numbers = [post['postNumber'] for post in item['posts']]
                liked = set()
                if floor_numbers and 'firstHref' in item:
                    placeholders = ','.join('?' for _ in floor_numbers)
                    liked = {row['post_number'] for row in conn.execute(
                        'SELECT post_number FROM likes WHERE user_id = ? AND topic_id = ? AND post_number IN (' + placeholders + ')',
                        (user['forum_user_id'], topic_id, *floor_numbers))}
                elif floor_numbers:
                    liked = {row['post_number'] for row in conn.execute(
                        'SELECT post_number FROM likes WHERE user_id = ? AND topic_id = ?', (user['forum_user_id'], topic_id))}
                for post in item['posts']:
                    post['likedByViewer'] = post['postNumber'] in liked
                # W8-04：更正入口按真实账号判定归属，匿名楼只有本人看得到「更正这一楼」。
                mine = {row['post_number'] for row in conn.execute(
                    'SELECT post_number FROM posts WHERE topic_id=? AND author_id=?',
                    (topic_id, user['forum_user_id']))}
                for post in item['posts']:
                    post['mineByViewer'] = post['postNumber'] in mine
            else:
                bookmark_state = None
            topic_poll = polls.poll_state(conn, topic_id, user['forum_user_id'] if user is not None else None)
            poll_owner = bool(user is not None and topic_author and user['handle'] == topic_author['handle'])
            # W8-12 二级标签：没挂标签时 topicTags 为 None，模板整块不渲染。
            from site_app.taxonomy import topic_tags
            topic_tags_view = topic_tags(conn, topic_id)
            article = None
            if campus:
                linked = conn.execute("""SELECT n.slug FROM news_threads m JOIN news n ON n.id=m.news_id
                    JOIN posts p ON p.topic_id=m.topic_id AND p.post_number=1 AND p.state='published'
                    WHERE m.topic_id=?""", (topic_id,)).fetchone()
                if linked:
                    from site_app.campus_news import article_context
                    article = article_context(news_detail(conn, _origin(request), linked['slug'],
                                                          include_research=include_research), request.query_params)
                    from site_app.news_threads import attach_activity
                    attach_activity(conn, [article['item']], user)
                    from site_app.news_discovery import related
                    article['related'] = related(conn, article['item'], include_research)
                    if user:
                        from site_app.news_subscriptions import FIELDS, fields_for, preferences
                        fields = fields_for(conn, {**article['item'],
                                                  'problem_uids': json.dumps(article['item']['problemUids'])})
                        article['fields'] = {code: FIELDS[code] for code in fields}
                        article['subscriptions'] = preferences(conn, user)
                    article['watching'] = bool(user and conn.execute(
                        'SELECT 1 FROM news_watches WHERE news_id=? AND user_id=?',
                        (article['item']['id'], user['forum_user_id'])).fetchone())
        for post in item["posts"]:
            post["html"] = render_blocks(post["blocks"])
            post['pageHref'] = floor_path(topic_id, post['postNumber'])
            quote_ref = post.get('quoteRef')
            if quote_ref and quote_ref['state'] == 'visible':
                quote_ref['pageHref'] = floor_path(quote_ref['topicId'], quote_ref['postNumber'])
            post["reportIntent"] = "floor-report-" + secrets.token_hex(4)
            post['moderationIntent'] = 'floor-moderation-' + secrets.token_hex(8)
        response = _page(request, "discussion.html", {"item": item, "reportCsrfSupported": True,
                                                        "newsArticle": article, "commentIntent": secrets.token_hex(16),
                                                        "canComment": bool(user and user["email_verified"]),
                                                        "blockCsrfSupported": True, "correctionSupported": True,
                                                        'bookmarkAvailable': True, 'bookmarkState': bookmark_state, 'replyLocked': reply_locked,
                                                        'recommendations': recommendations, 'nextRecommendHref': next_recommend_href,
                                                        'hotReplies': hotReplies,
                                                        'guardSignature': guard_signature, 'floorCount': floor_count,
                                                        'floorPages': floor_pages,
                                                        'guardViewer': user['handle'] if guard_signature else '',
                                                        'moderationVersion': current_topic['version'],
                                                        'moderationCsrf': user['csrf'] if user is not None else '',
                                                        'bookmarkReturnTo': request.url.path + ('?' + request.url.query if request.url.query else ''),
                                                        'topicPoll': topic_poll, 'topicPollOwner': poll_owner,
                                                        'topicTags': topic_tags_view, 'openingAnonymous': opening_anonymous})
        # 附件可被单独撤下，离线页不能保留旧名称和入口。
        if user is not None or request.cookies.get('session') or request.headers.get('authorization'):
            response.headers["Cache-Control"] = "private, no-store"
        elif any(post.get("attachments") for post in item["posts"]):
            response.headers["Cache-Control"] = "no-store"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/problems", response_class=HTMLResponse)
    def page_problems(request: Request, q: str = '', paper: str = '', direction: str = '',
                      year_from: str = '', year_to: str = '', offset: int = 0,
                      field: str = '', subfield: str = '', status: str = '', size: int = 30):
        with _conn(request) as conn:
            if getattr(request.app.state, 'trial_full_catalog', False):
                if not may_read_candidates(conn, request):
                    raise ApiError(404, 'not_found', '问题档案暂不可访问。')
                from site_app.trial_catalog import search as search_catalog
                conn.execute('BEGIN')
                catalog = search_catalog(conn, q=q, paper=paper, direction=direction,
                                         library=getattr(request.app.state, 'campus_library', None),
                                         group=request.query_params.get('group', ''),
                                         year_from=year_from, year_to=year_to, offset=offset,
                                         field=field, subfield=subfield, status=status, size=size)
                from site_app.campus_fields import public_areas
                active = field if field and field in public_areas(conn) else ''
                return _page(request, 'problems.html', {'catalog': catalog, 'activeArea':active,
                                                        'currentPage':offset//size+1})
            listing = problem_list(conn, _origin(request), cursor=None, limit=20,
                                   include_research=may_read_candidates(conn, request))
        return _page(request, "problems.html", {"listing": listing})

    @app.get("/problems/{uid}")
    def page_problem(uid: str, request: Request):
        with _conn(request) as conn:
            item = problem_detail(conn, _origin(request), uid, include_research=may_read_candidates(conn, request))
            origin_floor = _origin_floor(conn, item, request)
            catalog_info = None
            has_graph = False
            if getattr(request.app.state, 'trial_full_catalog', False) and 'trialEdition' in item and not item['aliasUsed']:
                from site_app.trial_catalog import reading_info
                from site_app.campus_graph import available
                catalog_info = reading_info(conn, item['problemUid'], item['trialEdition']['version'])
                has_graph = available(conn, request, item['problemUid'])
                library = getattr(request.app.state, 'campus_library', None)
                if library and uid in library.active(conn):
                    catalog_info['revision'] = library.index[uid]
        if item["aliasUsed"]:
            suffix = f"?{urlencode(origin_floor)}" if origin_floor else ""
            return RedirectResponse(f"/problems/{item['problemUid']}{suffix}", status_code=302)
        if catalog_info:
            from site_app.research_metadata_l188 import readable_title
            for source in item["sources"]:
                source["title"] = readable_title(source["title"])
        for source in item["sources"]:
            source["pageHref"] = _source_page_href(source["safeHref"], item["problemUid"], origin_floor)
        for event in item["events"]:
            event["pageSourceHref"] = _source_page_href(event["safeSourceHref"], item["problemUid"], origin_floor)
        archive_lookup = getattr(request.app.state, 'lookup_trial_archive_problem', None)
        trial_archive = archive_lookup(request, item['problemUid']) if archive_lookup else None
        return _page(request, "problem.html", {"item": item, "originFloor": origin_floor,
                                               "trialArchive": trial_archive, "catalogInfo": catalog_info,
                                               "hasReadingGraph": has_graph})

    @app.get("/search", response_class=HTMLResponse)
    def page_search(request: Request, q: str = "", scope: str = "all", community: str | None = None,
                    kind: str | None = None, cursor: str | None = None):
        if getattr(request.app.state, 'trial_release_selection', None):
            from site_app.campus_search import page_context

            def listing(conn):
                return page_context(conn, _origin(request), request.query_params,
                                    library=getattr(request.app.state, 'campus_library', None),
                                    include_research=may_read_candidates(conn, request),
                                    communities=community_index(conn))

            context = _campus_listing(request, listing)
            response = _page(request, 'campus_search.html', context)
            if context['expired']:
                response.status_code = 409
            return response

        message = "请输入关键词。" if not q.strip() and "q" in request.query_params else ""
        expired = False
        result = None
        with _conn(request) as conn:
            communities = community_index(conn)
            if q.strip():
                try:
                    result = search(conn, _origin(request), q=q, scope=scope, cursor=cursor, limit=20,
                                    community=community, kind=kind, include_research=may_read_candidates(conn, request))
                except ApiError as exc:
                    if exc.code != 'snapshot_expired':
                        raise
                    expired = True
        params = {'q': q, 'scope': scope, **({'community': community} if community else {}),
                  **({'kind': kind} if kind and kind != 'all' else {})}
        next_href = '/search?' + urlencode({**params, 'cursor': result['nextCursor']}) if result and result['nextCursor'] else None
        response = _page(request, "search.html", {"result": result, "query": q, "scope": scope, "message": message,
                          'community': community, 'kind': kind or 'all', 'communities': communities,
                          'nextHref': next_href, 'expired': expired, 'refreshHref': '/search?' + urlencode(params)})
        if expired:
            response.status_code = 409
        return response

    @app.get("/sources/{source_id}", response_class=HTMLResponse)
    def page_source(source_id: str, request: Request):
        with _conn(request) as conn:
            include_research = may_read_candidates(conn, request)
            item = source_detail(conn, source_id, include_research=include_research)
            problem = None
            return_to_problem = False
            requested_uid = request.query_params.get("fromProblem", "")
            if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", requested_uid):
                try:
                    candidate = problem_detail(conn, _origin(request), requested_uid, include_research=include_research)
                except ApiError as exc:
                    if exc.status != 404:
                        raise
                else:
                    if (any(source["id"] == source_id for source in candidate["sources"]) or
                            any(event["sourceHref"] == f"/sources/{source_id}" for event in candidate["events"])):
                        problem = candidate
                        return_to_problem = True
            if problem is None and item["problemUid"]:
                try:
                    problem = problem_detail(conn, _origin(request), item["problemUid"], include_research=include_research)
                except ApiError as exc:
                    if exc.status != 404:
                        raise
            origin_floor = _origin_floor(conn, problem, request) if problem else None
            related = [link for link in (problem["discussions"] if problem else [])
                       if _visible_floor(conn, link["topicId"], link["postNumber"])]
        return _page(request, "source.html", {"item": item, "problem": problem, "returnToProblem": return_to_problem,
                                                "originFloor": origin_floor, "relatedDiscussions": related})

    install(app)
    from site_app.social_follows import install_follows
    install_follows(app)
    from site_app.bookmarks import install_bookmarks
    install_bookmarks(app)
    from site_app.problem_workspace_web import install_problem_notes
    install_problem_notes(app)
    from site_app.following import install_following
    install_following(app)
    from site_app.messages import install as install_messages
    install_messages(app)
    from site_app.followers import install_followers
    install_followers(app)
    from site_app.taxonomy import install_taxonomy
    install_taxonomy(app)
    from site_app.contact import install as install_contact
    install_contact(app)
    return app


def _floor_totals(conn, topic_ids):
    if not topic_ids:
        return {}
    placeholders = ','.join('?' for _ in topic_ids)
    return dict(conn.execute(f"""SELECT p.topic_id, count(*) FROM posts p
        JOIN users u ON u.forum_user_id=p.author_id
        WHERE p.state='published' AND p.topic_id IN ({placeholders}) GROUP BY p.topic_id""", topic_ids))


def _visible_floor(conn, topic_id: int, post_number: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM posts WHERE topic_id = ? AND post_number = ? AND state = 'published'",
        (topic_id, post_number),
    ).fetchone() is not None


def _origin_floor(conn, problem: dict, request: Request) -> dict | None:
    raw_topic = request.query_params.get("topicId", "")
    raw_post = request.query_params.get("postNumber", "")
    if not (re.fullmatch(r"[0-9]{1,18}", raw_topic) and re.fullmatch(r"[0-9]{1,18}", raw_post)):
        return None
    topic_id, post_number = int(raw_topic), int(raw_post)
    if topic_id < 1 or post_number < 1:
        return None
    if not any(link["topicId"] == topic_id for link in problem["discussions"]):
        return None
    if not _visible_floor(conn, topic_id, post_number):
        return None
    return {"topicId": topic_id, "postNumber": post_number}


def _source_page_href(href: str | None, problem_uid: str, origin_floor: dict | None) -> str | None:
    if href and re.fullmatch(r"/sources/[A-Za-z0-9_-]+", href):
        params = {"fromProblem": problem_uid, **(origin_floor or {})}
        return f"{href}?{urlencode(params)}"
    return href


@contextmanager
def _conn(request: Request):
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _campus_listing(request, build):
    # Most lists reuse an existing cursor and need only a read transaction.
    # If another commit prevents a snapshot insert, rebuild once from a fresh
    # transaction with the writer reserved, including all visibility checks.
    try:
        with _conn(request) as conn:
            conn.execute('BEGIN')
            return build(conn)
    except sqlite3.OperationalError as exc:
        if (getattr(exc, 'sqlite_errorcode', 0) & 255) != sqlite3.SQLITE_BUSY:
            raise
    with _conn(request) as conn:
        conn.execute('BEGIN IMMEDIATE')
        return build(conn)


def _origin(request: Request) -> str:
    return request.app.state.settings.public_origin


def _forum_ok(request: Request) -> bool:
    if not request.app.state.settings.demo_fixtures:
        return True
    return request.headers.get("x-demo-forum", "ok") != "down"


def _page(request: Request, name: str, context: dict):
    from site_app.writes import CLOSURE_EFFECT, SUPPORT_EMAIL, _optional_user, viewer_context

    context.setdefault("query", "")
    context.setdefault("scope", "all")
    context.setdefault("supportEmail", SUPPORT_EMAIL)
    context.setdefault("closureEffect", CLOSURE_EFFECT)
    context.setdefault('followNavSupported', getattr(request.app.state, 'following_enabled', False))
    with _conn(request) as conn:
        context["viewer"] = viewer_context(conn, request)
        if name in ('problem.html','audit_reading_detail.html') and getattr(request.app.state,'campus_library',None):
            from site_app.campus_fields import AREAS, public_areas, related
            from site_app.writes import _new_intent
            if context['viewer']:
                context['correctionCsrf'] = _optional_user(conn, request)['csrf']
                context['correctionIntent'] = _new_intent()
            record = context.get('draft') or request.app.state.campus_library.index.get(context['item']['problemUid'])
            if record:
                available = public_areas(conn)
                context['studyAreas'] = [(key,AREAS[key][0]) for key in related(record['msc']) if key in available]
        if name in ('problem.html', 'trial_paper.html') and context['viewer'] and getattr(request.app.state, 'trial_release_selection', None):
            user = _optional_user(conn, request)
            context['favoriteCsrf'] = user['csrf']
            if name == 'trial_paper.html':
                saved = conn.execute('SELECT 1 FROM paper_favorites WHERE user_id=? AND paper_ref=?',
                                     (user['forum_user_id'], context['paper']['ref']))
            else:
                saved = conn.execute('SELECT 1 FROM problem_favorites WHERE user_id=? AND problem_uid=?',
                                     (user['forum_user_id'], context['item']['problemUid']))
            context['favoriteSaved'] = bool(saved.fetchone())
        if name == 'discussion.html':
            user = _optional_user(conn, request)
            context['likeCsrf'] = user['csrf'] if user is not None else ''
            context['reportCsrf'] = user['csrf'] if user is not None else ''
            context['blockCsrf'] = user['csrf'] if user is not None else ''
            context['pollCsrf'] = user['csrf'] if user is not None else ''
    response = templates.TemplateResponse(request, name, context)
    if context.get('viewer'):
        response.headers['Cache-Control'] = 'private, no-store'
    return response


app = create_app()
