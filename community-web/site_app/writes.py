"""账号、发帖、审核、举报和档案编辑。真实论坛未接入时，这些写入只存在于本地演示库。"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode

from anyio import CapacityLimiter, to_thread
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from site_app import audit_store
from site_app.db import hash_password, reindex, reindex_topic
from site_app.errors import ApiError
from site_app.image_uploads import MAX_UPLOAD_BYTES, normalize_png
from site_app.avatar import avatar_state, parse_number, prepare_avatar, save_avatar
from site_app.file_uploads import MAX_FILE_BYTES, content_disposition, validate_file
from site_app.floor_links import floor_path
from site_app import pilot_mail
from site_app.read_api import _basis_source_available, _discussion_source_floor, _discussion_source_identity, _public_floor, _public_topic, derived_overall, news_source_href, problem_detail, problem_list
from site_app.research_access_l184 import check_news_access, news_filter
from site_app.reply_visibility import visible_quote_segments, visibility_policy
from site_app.textutil import parse_blocks, render_blocks

_pages = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))
STATE_LABELS = {
    "pending": "待审",
    "returned": "已退回",
    "needs_revision": "退回",
    "published": "已公开",
    "draft": "草稿",
    "withdrawn": "已撤下",
}
NEWS_STATES = {"draft": "草稿", "published": "已发布", "withdrawn": "已撤下"}
# W8-13：高亮只允许受控色板，避免自由色值破坏阅读对比度。
TOPIC_HIGHLIGHTS = ('amber', 'teal', 'indigo')
# This exact text identifies correction-review notifications created before event keys existed.
CORRECTION_REVIEW_LEGACY_BODY = '楼层更正审核有了结果。'
REPLY_REVIEW_LEGACY_BODY = '你的回复已通过审核。'
REPLY_RETURN_LEGACY_BODY = '你的回复已退回，请查看理由修改后重新提交。'

HANDLE = re.compile(r"^[a-z0-9-]{3,32}$")
INTENT = re.compile(r"^[A-Za-z0-9_-]{8,80}$")
ALLOWED_DOMAINS = ("@campus.example", "@outside.example")
SUPPORT_EMAIL = "support@campus.example"
CLOSURE_CONFIRMATION = "注销社区账号"
CLOSURE_NOTICE = (
    "这将注销整个社区账号。网页、小程序和 App 上的登录会一起失效。"
    "当前站内头像将被清除；简介、研究方向、站内角色和校园认证标记、本人收藏、主动关注、通知、赞同和主动屏蔽也会清除。"
    "所有状态的帖子、楼层、附件、修订和署名仍保留；邮箱、密码摘要、身份审计、治理记录及研究审校意见暂时保留，浏览器本地草稿和历史备份不会自动清除。"
    "这不是只退出这一台设备，也不是只解除微信绑定。"
)
CLOSURE_EFFECT = CLOSURE_NOTICE + f"演示环境不会向外发送邮件。支持联系 {SUPPORT_EMAIL}。"


def install(app: FastAPI) -> None:
    app.state.negative_feedback_enabled = True
    campus_workers = CapacityLimiter(4)
    avatar_workers = CapacityLimiter(2)
    export_workers = CapacityLimiter(2)

    async def run_campus(operation, request, payload):
        result = await to_thread.run_sync(operation, request, payload, limiter=campus_workers)
        if operation is _campus_verify and (wake := getattr(app.state, 'welcome_wakeup', None)) is not None:
            wake.set()
        return result

    def campus(request):
        return request.app.state.settings.env == "staging"

    @app.post("/api/v1/auth/register")
    async def register(request: Request):
        payload = await _body(request)
        if campus(request):
            return await run_campus(_campus_register, request, payload)
        with _db(request) as conn:
            return _run(conn, lambda: _register(conn, payload))

    @app.post("/api/v1/auth/verify")
    async def verify(request: Request):
        payload = await _body(request)
        if campus(request):
            return await run_campus(_campus_verify, request, payload)
        with _db(request) as conn:
            return _run(conn, lambda: _verify(conn, payload))

    @app.post("/api/v1/auth/resend-verification")
    async def resend_verification(request: Request):
        if not campus(request):
            raise ApiError(404, "not_found", "没有这个地址。")
        return await run_campus(_campus_resend, request, await _body(request))

    @app.post("/api/v1/auth/request-password-reset")
    async def request_password_reset(request: Request):
        try:
            _recovery_config(request.app.state.settings)
            result, background = await run_campus(_campus_request_recovery, request, await _recovery_body(request))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={"Cache-Control": "private, no-store"})
        return JSONResponse(result, status_code=202, headers={"Cache-Control": "private, no-store"},
                            background=background)

    @app.post("/api/v1/auth/reset-password")
    async def reset_password(request: Request):
        try:
            _recovery_config(request.app.state.settings)
            result = await run_campus(_campus_reset_password, request, await _recovery_body(request))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={"Cache-Control": "private, no-store"})
        response = JSONResponse(result, headers={"Cache-Control": "private, no-store"})
        response.delete_cookie("session", path="/")
        return response

    @app.post("/api/v1/auth/login")
    async def login(request: Request):
        payload = await _body(request)
        result = await (run_campus(_authenticate, request, payload) if campus(request)
                        else run_in_threadpool(_authenticate, request, payload))
        response = JSONResponse(result)
        response.set_cookie("session", result["token"], httponly=True, samesite="lax", path="/")
        return response

    @app.post("/api/v1/auth/logout")
    def logout(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user:
                conn.execute("DELETE FROM sessions WHERE token = ?", (user["token"],))
        response = JSONResponse({"ok": True, "accountClosed": False})
        response.delete_cookie("session", path="/")
        return response

    @app.post("/api/v1/account/closure")
    async def close_account(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            actor = _optional_user(conn, request)
            body = _run(conn, lambda: _close_account(conn, payload, actor))
        response = JSONResponse(body)
        response.delete_cookie("session", path="/")
        return response

    @app.get("/api/v1/account/closures/{closure_id}")
    def closure_receipt(closure_id: str, request: Request):
        with _db(request) as conn:
            row = conn.execute("SELECT * FROM account_closures WHERE id = ?", (closure_id,)).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "没有这张注销回执。")
        return _closure_body(row)

    @app.get("/api/v1/me/blocks")
    def my_blocks(request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                rows = conn.execute(
                    """
                    SELECT u.handle, u.nickname FROM blocks b
                    JOIN users u ON u.forum_user_id = b.blocked_id
                    WHERE b.blocker_id = ?
                    ORDER BY u.handle
                    """,
                    (user["forum_user_id"],),
                ).fetchall()
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={"Cache-Control": "private, no-store"})
        return JSONResponse({"items": [{"handle": row["handle"], "nickname": row["nickname"]} for row in rows]},
                            headers={"Cache-Control": "private, no-store"})

    @app.get("/api/v1/demo/mailbox")
    def mailbox(request: Request):
        if not request.app.state.settings.demo_fixtures:
            raise ApiError(404, "not_found", "没有这个地址。")
        with _db(request) as conn:
            rows = conn.execute(
                """
                SELECT u.email, t.purpose, t.token, t.consumed
                FROM email_tokens t JOIN users u ON u.forum_user_id = t.forum_user_id
                WHERE t.purpose = 'verify'
                ORDER BY t.token
                """
            ).fetchall()
        return {"items": [dict(row) for row in rows]}

    @app.get("/api/v1/me")
    def me(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            return _public_self(user)

    @app.get("/api/v1/me/posts")
    def my_posts(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            body = _my_posts(conn, user)
        return JSONResponse(body, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/v1/me/submissions/{kind}/{intent_id}")
    def my_submission(kind: str, intent_id: str, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            body = _submission_status(conn, user, kind, intent_id)
        return JSONResponse(body, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/v1/me/reputation")
    def my_reputation(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            body = _reputation(conn, user, include_private=True)
        return JSONResponse(body, headers={"Cache-Control": "private, no-store"})

    @app.get('/api/v1/me/moderation-actions')
    def my_content_moderation(request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                body = {'items': _my_content_moderation(conn, user['forum_user_id'])}
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(body, headers={'Cache-Control': 'private, no-store'})

    @app.get("/api/v1/me/notifications")
    def my_notifications(request: Request, includeKind: bool = False, includeTargetState: bool = False):
        from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL

        with _db(request) as conn:
            user = _require_user(conn, request)
            target = (", CASE WHEN n.kind='review' THEN 'private' WHEN n.topic_id IS NULL OR n.post_number IS NULL THEN 'none' "
                      "WHEN EXISTS (SELECT 1 FROM posts p JOIN topics t ON t.id=p.topic_id "
                      "JOIN communities c ON c.id=t.community_id WHERE p.topic_id=n.topic_id AND p.post_number=n.post_number "
                      "AND p.state='published' AND t.state='published' AND t.visibility='public' AND c.visibility='public') "
                      "THEN 'available' ELSE 'unavailable' END AS target_state") if includeTargetState else ''
            rows = conn.execute(
                "SELECT n.*" + target + " FROM notifications n WHERE n.user_id = ? AND " + VISIBLE_NOTIFICATION_SQL + " ORDER BY n.created_at, n.id",
                (user["forum_user_id"], LEGACY_QUOTE_BODY),
            ).fetchall()
        items = [_notification(row) for row in rows]
        if includeKind:
            for item, row in zip(items, rows):
                item['kind'] = row['kind'] if row['kind'] in {'reply', 'mention', 'review'} else 'system'
        if includeTargetState:
            for item, row in zip(items, rows):
                item['targetState'] = row['target_state']
        return JSONResponse(
            {"items": items},
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get('/api/v1/me/notifications/summary')
    @app.get('/api/v1/me/notifications/unread-count')
    def notification_unread_count(request: Request):
        from site_app.notification_inbox import unread_count
        with _db(request) as conn:
            user = _require_user(conn, request)
            count = unread_count(conn, user['forum_user_id'])
        return JSONResponse({'count': count, 'handle': user['handle']}, headers={'Cache-Control': 'private, no-store'})

    @app.post("/api/v1/me/notifications/{notification_id}/read")
    def read_notification(notification_id: str, request: Request, includeTargetType: bool = False):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _visible_notification(conn, user, notification_id)
            if not request.headers.get('authorization', '').lower().startswith('bearer '):
                _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
            def mark():
                result = _mark_read(conn, user, notification_id)
                if includeTargetType:
                    row = _visible_notification(conn, user, notification_id)
                    if row['kind'] == 'review':
                        if _review_notification_target(row)[0] == '/account/corrections':
                            result['targetType'] = 'correction_review'
                        elif _is_reply_review_notification(row):
                            result['targetType'] = 'reply_review'
                        else:
                            result['targetType'] = 'submission_review'
                    else:
                        result['targetType'] = 'other'
                return result
            return _run(conn, mark)

    @app.put("/api/v1/me")
    async def update_me(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get('authorization', '').lower().startswith('bearer '):
                _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
            return _run(conn, lambda: _update_profile(conn, user, payload))

    @app.get("/api/v1/user-suggestions")
    def user_suggestions(request: Request, q: str = ''):
        with _db(request) as conn:
            user = _require_user(conn, request)
            if user['closed']:
                raise ApiError(403, 'account_closed', '这个社区账号已经注销。')
            query = q.strip()
            if not query or len(query) > 40 or any(ord(char) < 32 for char in query):
                raise ApiError(422, 'invalid_field', '请输入不超过 40 个字符的用户名或昵称。')
            escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            pattern = '%' + escaped + '%'
            rows = conn.execute(
                "SELECT u.handle,u.nickname FROM users u WHERE u.closed=0 AND u.forum_user_id<>? "
                "AND (u.handle LIKE ? ESCAPE '\\' OR u.nickname LIKE ? ESCAPE '\\') "
                "AND NOT EXISTS (SELECT 1 FROM blocks b WHERE "
                "(b.blocker_id=? AND b.blocked_id=u.forum_user_id) OR "
                "(b.blocker_id=u.forum_user_id AND b.blocked_id=?)) "
                "ORDER BY CASE WHEN lower(u.handle)=lower(?) THEN 0 ELSE 1 END,u.handle LIMIT 8",
                (user['forum_user_id'], pattern, pattern, user['forum_user_id'], user['forum_user_id'], query),
            ).fetchall()
        return JSONResponse({'items': [dict(row) for row in rows]}, headers={'Cache-Control': 'private, no-store'})

    @app.get("/api/v1/users/{handle}")
    def public_user(handle: str, request: Request):
        with _db(request) as conn:
            body = _public_profile(conn, handle)
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    @app.post("/api/v1/discussions")
    async def create_discussion(request: Request):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
            return _run(conn, lambda: _create_topic(conn, user, payload,
                                                   allow_problem_refs=may_read_candidates(conn, request)))

    @app.post("/api/v1/me/attachment-drafts/{upload_intent}")
    async def upload_attachment_draft(upload_intent: str, request: Request):
        if request.app.state.settings.env not in {"dev", "test"}:
            raise ApiError(404, "not_found", "本机图片上传暂不可用。")
        if not INTENT.fullmatch(upload_intent):
            raise ApiError(422, "invalid_field", "图片请求标识无效。")
        with _db(request) as conn:
            _require_image_uploader(conn, request)
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "image/png":
            raise ApiError(415, "unsupported_media", "目前只支持 PNG 图片。")
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_UPLOAD_BYTES:
                raise ApiError(413, "image_too_large", "图片超过 2 MB，请缩小后再试。")
            raw.extend(chunk)
        normalized = await run_in_threadpool(normalize_png, bytes(raw))
        digest = hashlib.sha256(raw).hexdigest()
        with _db(request) as conn:
            result = _run(conn, lambda: _stage_image(conn, _require_image_uploader(conn, request), upload_intent, digest, normalized))
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    @app.delete("/api/v1/me/attachment-drafts/{attachment_id}")
    async def delete_attachment_draft(attachment_id: str, request: Request):
        if request.app.state.settings.env not in {"dev", "test"}:
            raise ApiError(404, "not_found", "本机图片上传暂不可用。")
        with _db(request) as conn:
            result = _run(conn, lambda: _discard_staged_image(conn, _require_image_uploader(conn, request), attachment_id))
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    @app.post('/api/v1/me/file-drafts/{upload_intent}')
    async def upload_file_draft(upload_intent: str, request: Request, name: str = ''):
        if not INTENT.fullmatch(upload_intent):
            raise ApiError(422, 'invalid_field', '附件请求标识无效。')
        with _db(request) as conn:
            _require_image_uploader(conn, request)
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_FILE_BYTES:
                raise ApiError(413, 'file_too_large', '单个文件不能超过 20 MB。')
            raw.extend(chunk)
        name, media_type, content = await run_in_threadpool(validate_file, name, bytes(raw))
        digest = hashlib.sha256(name.encode('utf-8') + b'\0' + raw).hexdigest()
        with _db(request) as conn:
            result = _run(conn, lambda: _stage_file(conn, _require_image_uploader(conn, request), upload_intent,
                                                   digest, name, media_type, content))
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.delete('/api/v1/me/file-drafts/{attachment_id}')
    async def delete_file_draft(attachment_id: str, request: Request):
        with _db(request) as conn:
            result = _run(conn, lambda: _discard_staged_image(conn, _require_image_uploader(conn, request), attachment_id))
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/file-drafts/{attachment_id}/content')
    def staged_file_preview(attachment_id: str, request: Request):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        with _db(request) as conn:
            user = _require_user(conn, request)
            item = conn.execute('SELECT name,media_type,content FROM attachment_uploads '
                'WHERE id=? AND actor_id=? AND consumed_topic IS NULL AND expires_at>?',
                (attachment_id, user['forum_user_id'], _now())).fetchone()
            if item is None or item['content'] is None:
                raise ApiError(404, 'not_found', '待发表附件不存在或已过期。')
        headers['Content-Disposition'] = content_disposition(item['name'] or 'attachment', item['media_type'])
        return Response(item['content'], media_type=item['media_type'], headers=headers)

    @app.post("/api/v1/discussions/{topic_id}/replies")
    async def reply(topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
            return _run(conn, lambda: _reply(conn, user, topic_id, payload))

    @app.post("/api/v1/discussions/{topic_id}/revisions")
    async def revise(topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
            return _run(conn, lambda: _revise(conn, user, topic_id, payload))

    @app.post('/api/v1/discussions/{topic_id}/replies/{post_number}/revisions')
    async def resubmit_reply(topic_id: int, post_number: int, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: _resubmit_reply(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/topics/{topic_id}/history')
    def own_topic_history_api(topic_id: int, request: Request):
        from site_app.topic_history_l184 import topic_history
        headers = {'Cache-Control': 'private, no-store'}
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                result = topic_history(conn, user, topic_id, request.query_params.get('before'))
            return JSONResponse(result, headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.post('/api/v1/discussions/{topic_id}/posts/{post_number}/corrections')
    async def correct_post(topic_id: int, post_number: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get('authorization', '').lower().startswith('bearer '):
                _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
            result = _run(conn, lambda: _correct_post(conn, user, topic_id, post_number, payload))
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/staff/corrections')
    def staff_corrections(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            items = _pending_corrections(conn)
        return JSONResponse({'items': items}, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/corrections')
    def my_corrections(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            items = _my_corrections(conn, user)
        return JSONResponse({'items': items}, headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/v1/staff/corrections/{correction_id}/decision')
    async def review_correction(correction_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            if not request.headers.get('authorization', '').lower().startswith('bearer '):
                _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
            result = _run(conn, lambda: _review_correction(conn, user, correction_id, payload))
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.post("/api/v1/discussions/{topic_id}/posts/{post_number}/like")
    async def like(topic_id: int, post_number: int, request: Request):
        try:
            payload = await _body(request)
            with _db(request) as conn:
                user = _require_user(conn, request)
                if not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: _like(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/discussions/{topic_id}/likes')
    def my_discussion_likes(topic_id: int, request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if request.app.state.settings.demo_fixtures and request.headers.get('x-demo-forum', 'ok') == 'down':
                    raise ApiError(503, 'forum_unavailable', '讨论暂时不能核对，请稍后再试。')
                if not 1 <= topic_id <= 2**63 - 1 or _public_topic(conn, topic_id) is None:
                    raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')
                rows = conn.execute(
                    "SELECT l.post_number FROM likes l JOIN posts p ON p.topic_id = l.topic_id AND p.post_number = l.post_number "
                    "WHERE l.user_id = ? AND l.topic_id = ? AND p.state = 'published' ORDER BY l.post_number",
                    (user['forum_user_id'], topic_id),
                ).fetchall()
                body = {'topicId': topic_id, 'likedPostNumbers': [row['post_number'] for row in rows]}
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(body, headers={'Cache-Control': 'private, no-store'})

    @app.post('/api/v1/discussions/{topic_id}/posts/{post_number}/negative-feedback')
    async def negative_feedback(topic_id: int, post_number: int, request: Request):
        try:
            payload = await _body(request)
            with _db(request) as conn:
                def submit():
                    user = _require_user(conn, request)
                    if not request.headers.get('authorization', '').lower().startswith('bearer '):
                        _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                    _negative_feedback_available(request)
                    return _negative_feedback(conn, user, topic_id, post_number, payload)
                result = _run(conn, submit)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.get('/api/v1/me/discussions/{topic_id}/negative-feedback')
    def my_negative_feedback(topic_id: int, request: Request):
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                _negative_feedback_available(request)
                if not 1 <= topic_id <= 2**63 - 1 or _public_topic(conn, topic_id) is None:
                    raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')
                rows = conn.execute(
                    "SELECT f.post_number FROM post_negative_feedback f "
                    "JOIN posts p ON p.topic_id=f.topic_id AND p.post_number=f.post_number "
                    "WHERE f.user_id=? AND f.topic_id=? AND p.state='published' ORDER BY f.post_number",
                    (user['forum_user_id'], topic_id),
                ).fetchall()
                body = {'topicId': topic_id, 'negativeFeedbackPostNumbers': [row['post_number'] for row in rows]}
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(body, headers={'Cache-Control': 'private, no-store'})

    @app.get("/api/v1/staff/topics")
    def staff_topics(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            rows = conn.execute(
                """
                SELECT id, title, state, version, author_id, review_reason
                FROM topics WHERE state IN ('pending', 'needs_revision')
                ORDER BY id
                """
            ).fetchall()
        return {"items": [dict(row) for row in rows]}

    @app.post("/api/v1/staff/topics/{topic_id}/decision")
    async def review_topic(topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
            return _run(conn, lambda: _review_topic(conn, user, topic_id, payload))

    @app.post('/api/v1/staff/discussions/{topic_id}/actions')
    async def topic_moderation_action(topic_id: int, request: Request):
        return await _staff_api_write(request, lambda conn, user, payload: _moderate_topic_action(conn, user, topic_id, payload))

    @app.post('/api/v1/staff/discussions/{topic_id}/posts/{post_number}/actions')
    async def floor_moderation_action(topic_id: int, post_number: int, request: Request):
        return await _staff_api_write(request, lambda conn, user, payload: _moderate_floor_action(conn, user, topic_id, post_number, payload))

    @app.post('/api/v1/staff/discussions/{topic_id}/posts/{post_number}/approve')
    async def approve_pending_reply(topic_id: int, post_number: int, request: Request):
        return await _staff_api_write(request, lambda conn, user, payload: _approve_pending_reply(conn, user, topic_id, post_number, payload))

    @app.post('/api/v1/staff/discussions/{topic_id}/posts/{post_number}/return')
    async def return_pending_reply(topic_id: int, post_number: int, request: Request):
        return await _staff_api_write(request, lambda conn, user, payload: _return_pending_reply(conn, user, topic_id, post_number, payload))

    @app.post('/api/v1/staff/notices')
    async def create_site_notice(request: Request):
        return await _staff_api_write(request, _create_site_notice)

    @app.post('/api/v1/staff/notices/{notice_id}/actions')
    async def change_site_notice(notice_id: int, request: Request):
        return await _staff_api_write(request, lambda conn, user, payload: _change_site_notice(conn, user, notice_id, payload))

    @app.post("/api/v1/reports")
    async def report(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
            return _run(conn, lambda: _report(conn, user, payload))

    @app.post("/api/v1/staff/decisions")
    async def decide(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            return _run(conn, lambda: _decide(conn, user, payload))

    @app.post("/api/v1/me/appeals")
    async def appeal(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: _appeal(conn, user, payload))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.post("/api/v1/staff/appeals/{appeal_id}/decisions")
    async def review_appeal(appeal_id: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            return _run(conn, lambda: _review_appeal(conn, user, appeal_id, payload))

    @app.get("/api/v1/staff/users/{handle}/reputation")
    def staff_reputation(handle: str, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            subject = _user_by_handle(conn, handle)
            body = _reputation(conn, subject, include_private=True)
        return JSONResponse(body, headers={"Cache-Control": "private, no-store"})

    @app.get("/api/v1/me/reports")
    def my_report_list(request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                items = _my_report_receipts(conn, user)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={"Cache-Control": "private, no-store"})
        return JSONResponse({"items": items}, headers={"Cache-Control": "private, no-store"})

    def block_api(request: Request, handle: str, enabled: bool):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                if not request.headers.get('authorization', '').lower().startswith('bearer '):
                    _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
                result = _run(conn, lambda: _block(conn, user, handle, enabled))
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
        return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})

    @app.put("/api/v1/me/blocks/{handle}")
    def block_user(handle: str, request: Request):
        return block_api(request, handle, True)

    @app.delete("/api/v1/me/blocks/{handle}")
    def unblock_user(handle: str, request: Request):
        return block_api(request, handle, False)

    @app.get("/api/v1/me/feed")
    def feed(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            rows = conn.execute(
                """
                SELECT t.id, t.title FROM topics t
                JOIN communities c ON c.id = t.community_id
                WHERE t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
                  AND (EXISTS (SELECT 1 FROM posts p WHERE p.topic_id=t.id AND p.post_number=1 AND p.anonymous=1)
                       OR t.author_id NOT IN (
                         SELECT blocked_id FROM blocks WHERE blocker_id = ?
                       ))
                ORDER BY t.id
                """,
                (user["forum_user_id"],),
            ).fetchall()
        return JSONResponse({"items": [dict(row) for row in rows]}, headers={"Cache-Control": "private, no-store"})

    @app.post("/api/v1/news/submissions")
    async def submit_news(request: Request):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_verified(user)
            return _run(conn, lambda: _submit_news(conn, user, payload,
                                                  allow_problem_refs=may_read_candidates(conn, request)))

    @app.get("/account/news/preview")
    def news_preview(request: Request):
        from site_app.news_mail import preview

        if not getattr(request.app.state, 'trial_release_selection', None):
            raise ApiError(404, 'not_found', '没有这个页面。')
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if not user or user['closed']:
                return RedirectResponse('/login?next=/account/news/preview', status_code=303)
            letter, revision = preview(conn, user['forum_user_id'], request.app.state.settings.public_origin)
            address = user['email']
            context = dict(letter=letter, revision=revision, csrf=user['csrf'],
                           verified=user['email_verified'], masked=address[:1] + '***@' + address.partition('@')[2],
                           enabled=getattr(request.app.state, 'news_mail_enabled', False))
        response = _html(request, 'campus_news_preview.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post("/account/news/preview/send")
    async def news_preview_send(request: Request):
        from site_app.news_mail import reserve_test, send_test

        if not getattr(request.app.state, 'trial_release_selection', None):
            raise ApiError(404, 'not_found', '没有这个页面。')
        form = await _body(request)
        settings = request.app.state.settings
        with _db(request) as conn:
            user = _require_user(conn, request)
            _check_staff_csrf(user, form)
            revision = _run(conn, lambda: reserve_test(conn, user, form, settings.public_origin,
                                                       getattr(request.app.state, 'news_mail_enabled', False)))
        status = await run_in_threadpool(send_test, settings, user['forum_user_id'], user['email'], revision)
        if status == 'cancelled':
            raise ApiError(409, 'changed', '请重新核对注册邮箱和摘要预览。')
        if status == 'uncertain':
            raise ApiError(503, 'uncertain', '无法确认投递结果，请先检查收件箱和垃圾邮件。')
        if status != 'sent':
            raise ApiError(503, 'unavailable', '测试邮件未发出，请稍后再试。')
        return RedirectResponse('/account/news/preview?sent=1', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post("/account/news/subscriptions")
    async def news_subscriptions(request: Request):
        from site_app.news_subscriptions import update
        if not getattr(request.app.state, 'trial_release_selection', None):
            raise ApiError(404, 'not_found', '没有这个页面。')
        form = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _check_staff_csrf(user, form)
            available = getattr(request.app.state, 'news_mail_enabled', False)
            target = _run(conn, lambda: update(conn, user, form, mail_available=available))
        return RedirectResponse(target, status_code=303, headers={'Cache-Control': 'private, no-store'})

    @app.post("/discussions/{topic_id}/news-watch")
    async def news_watch(request: Request, topic_id: int):
        from site_app.news_threads import watch
        from urllib.parse import quote

        if not getattr(request.app.state, 'trial_release_selection', None) or not 0 < topic_id < 2**63:
            raise ApiError(404, 'not_found', '没有这篇新闻。')
        form = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _check_staff_csrf(user, form)
            if form.get('enabled') not in ('0', '1'):
                raise ApiError(422, 'invalid_field', '请选择是否关注评论。')

            def apply():
                news = conn.execute("""SELECT n.id,n.slug FROM news_threads m JOIN news n ON n.id=m.news_id
                    JOIN posts p ON p.topic_id=m.topic_id AND p.post_number=1 AND p.state='published'
                    WHERE m.topic_id=? AND n.state='published'""", (topic_id,)).fetchone()
                if news is None or _public_topic(conn, topic_id) is None:
                    raise ApiError(404, 'not_found', '没有这篇新闻。')
                watch(conn, news['id'], user['forum_user_id'], form['enabled'] == '1')
                return news['slug']

            slug = _run(conn, apply)
        return RedirectResponse('/news/' + quote(slug, safe='') + '#comments', status_code=303)

    @app.get("/account/news")
    def news_submit_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse("/login?next=/account/news", status_code=303)
            verified = bool(user["email_verified"])
        return _html(request, "news_submit.html", {"intent": _new_intent(), "blocked": not verified})

    @app.post("/account/news")
    async def news_submit_form(request: Request):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        if not payload.get("intentId"):
            payload["intentId"] = _new_intent()
        campus = bool(getattr(request.app.state, 'trial_release_selection', None))
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_verified(user)
                if campus:
                    _check_staff_csrf(user, payload, '会话已更改，请核对当前账号和稿件后再提交。')
                    payload.pop('csrf')
                    if not str(payload.get('sourceName') or '').strip():
                        raise ApiError(422, 'invalid_field', '请填写来源名称。')
                    if not str(payload.get('sourceUrl') or '').strip():
                        raise ApiError(422, 'invalid_field', '请填写原始来源链接。')
                saved = _run(conn, lambda: _submit_news(conn, user, payload,
                                                       allow_problem_refs=may_read_candidates(conn, request)))
        except ApiError as exc:
            conflict = campus and exc.code == 'intent_conflict'
            return _html(
                request,
                "news_submit.html",
                {
                    "message": "这份表单已提交过。请先查看我的帖子，确认后再提交修改稿。" if conflict else exc.message,
                    "intent": _new_intent() if conflict else payload.get("intentId") or _new_intent(),
                    "blocked": False,
                    "title": payload.get("title", ""),
                    "summary": payload.get("summary", ""),
                    "body": payload.get("body", ""),
                    "sourceName": payload.get("sourceName", ""),
                    "sourceUrl": payload.get("sourceUrl", ""),
                },
                status=exc.status,
            )
        context = {"saved": saved, "intent": _new_intent(), "blocked": False}
        if saved.get("duplicate"):
            context.update({key: payload.get(key, "") for key in ("title", "summary", "body", "sourceName", "sourceUrl")})
            context["message"] = "该来源已有稿件，当前内容未作为新稿送出；请核对来源，正文已保留。"
        else:
            context["message"] = "已进入编辑草稿，还没有公开。"
        return _html(request, "news_submit.html", context)

    @app.get("/api/v1/staff/news")
    def staff_news(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            restriction = news_filter(conn, request)
            rows = conn.execute(
                """
                SELECT n.id, n.slug, n.title, n.state, n.version, n.source_url,
                       COALESCE(l.origin, 'editor') AS origin
                FROM news n
                LEFT JOIN news_leads l ON l.news_id = n.id
                WHERE n.state = 'draft' """ + restriction + """
                ORDER BY n.id
                """
            ).fetchall()
        return {"items": [dict(row) for row in rows]}

    @app.post("/api/v1/staff/news/ingest")
    async def ingest_news(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            check_news_access(conn, request, payload)
            return _run(conn, lambda: _ingest_news(conn, user, payload))

    @app.get("/staff/news")
    def staff_news_page(request: Request, state: str = "draft", edit: str = "", notice: str = "",
                        page: int = 1, q: str = ""):
        return _staff_news_screen(request, state, edit=edit, notice=notice, page=page, query=q)

    @app.post("/staff/news")
    async def staff_news_form(request: Request):
        payload = await _body(request)
        state = _news_editor_state(payload.get("listState"))
        news_id = str(payload.get("newsId") or "")
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, "news_editor")
                _check_staff_csrf(user, payload)
                check_news_access(conn, request, payload, news_id=news_id)
                preview = payload.get("action") == "preview"
                result = None if preview else _run(conn, lambda: _save_news(conn, user, payload, news_id or None))
        except ApiError as exc:
            return _staff_news_screen(request, state, draft=payload, message=exc.message, status=exc.status)
        if preview:
            return _staff_news_screen(request, state, draft=payload, preview=True)
        return _news_editor_redirect(result["state"], edit=result["newsId"], notice="saved")

    @app.post("/staff/news/{news_id}/{action}")
    async def staff_news_action(news_id: str, action: str, request: Request):
        if action not in {"publish", "withdraw"}:
            raise ApiError(404, "not_found", "没有这个操作。")
        payload = await _body(request)
        state = _news_editor_state(payload.get("listState"))
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, "news_editor")
                _check_staff_csrf(user, payload)
                check_news_access(conn, request, news_id=news_id)
                result = _run(conn, lambda: _publish_news(conn, news_id, payload, withdraw=action == "withdraw"))
        except ApiError as exc:
            return _staff_news_screen(request, state, message=exc.message, status=exc.status)
        return _news_editor_redirect(result["state"], edit=news_id, notice=result["state"])

    @app.post("/api/v1/staff/news")
    async def create_news(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            check_news_access(conn, request, payload)
            return _run(conn, lambda: _save_news(conn, user, payload, news_id=None))

    @app.post("/api/v1/staff/news/{news_id}")
    async def update_news(news_id: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            check_news_access(conn, request, payload, news_id=news_id)
            return _run(conn, lambda: _save_news(conn, user, payload, news_id=news_id))

    @app.post("/api/v1/staff/news/{news_id}/publish")
    async def publish_news(news_id: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            check_news_access(conn, request, news_id=news_id)
            return _run(conn, lambda: _publish_news(conn, news_id, payload, withdraw=False))

    @app.post("/api/v1/staff/news/{news_id}/withdraw")
    async def withdraw_news(news_id: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "news_editor")
            check_news_access(conn, request, news_id=news_id)
            return _run(conn, lambda: _publish_news(conn, news_id, payload, withdraw=True))

    @app.post("/api/v1/staff/problems/{uid}/events")
    async def add_event(uid: str, request: Request):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not may_read_candidates(conn, request):
                raise ApiError(404, "not_found", "没有这个问题。")
            return _run(conn, lambda: _add_event(conn, user, uid, payload))

    @app.post("/api/v1/staff/problems/{uid}/discussion-links")
    async def add_discussion_link(uid: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "archive_editor")
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                raise ApiError(403, "forbidden", "请使用编辑账号的授权会话。")
            result = _run(conn, lambda: _link_problem_discussion(conn, user, uid, payload))
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    @app.post("/api/v1/staff/problems/{uid}/discussion-links/{topic_id}/actions")
    async def change_discussion_link(uid: str, topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "archive_editor")
            if not request.headers.get("authorization", "").lower().startswith("bearer "):
                raise ApiError(403, "forbidden", "请使用编辑账号的授权会话。")
            result = _run(conn, lambda: _change_problem_discussion(conn, user, uid, topic_id, payload))
        return JSONResponse(result, headers={"Cache-Control": "private, no-store"})

    @app.get("/staff/problems")
    def staff_problems(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None or "archive_editor" not in set(json.loads(user["roles"])):
                return RedirectResponse("/login?next=/staff/problems", status_code=303)
            cursor = request.query_params.get('cursor') if getattr(request.app.state, 'trial_release_selection', None) else None
            listing = problem_list(conn, "", cursor=cursor, limit=50)
            for problem in listing["items"]:
                uid = problem["problemUid"]
                projection = conn.execute(
                    "SELECT (SELECT COUNT(*) FROM topic_problems WHERE problem_uid = ?) AS link_count, "
                    "(SELECT MAX(occurred_on) FROM events WHERE problem_uid = ? AND is_public = 1) AS latest_event, "
                    "(SELECT MAX(created_at) FROM archive_topic_link_changes WHERE problem_uid = ?) AS latest_link",
                    (uid, uid, uid),
                ).fetchone()
                problem["linkCount"] = projection["link_count"]
                problem["lastActivity"] = max(
                    (value for value in (projection["latest_event"], projection["latest_link"]) if value),
                    default=None,
                )
        return _html(request, "staff_problems.html", {"listing": listing})

    @app.get("/staff/problems/{uid}")
    def staff_problem(uid: str, request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None or "archive_editor" not in set(json.loads(user["roles"])):
                return RedirectResponse(f"/login?next=/staff/problems/{uid}", status_code=303)
            item = problem_detail(conn, "", uid)
            csrf = user["csrf"]
            link_context = _archive_link_context(conn, item["problemUid"])
        response = _html(request, "staff_problem.html", {"item": item, "intent": _new_intent(), "evidenceChainSupported": True,
                                                          "discussionLinkSupported": True, "linkCsrf": csrf, **link_context})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/staff/problems/{uid}/discussion-links")
    async def staff_discussion_link(uid: str, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "archive_editor")
            _check_staff_csrf(user, {"csrf": payload.get("linkCsrf")})
            try:
                result = _run(conn, lambda: _link_problem_discussion(conn, user, uid, payload))
                message = "已关联公开讨论楼层。" if result["created"] else "该楼层已经关联。"
                status = 200
            except ApiError as exc:
                message, status = exc.message, exc.status
            item = problem_detail(conn, "", uid)
            response = _html(request, "staff_problem.html", {
                "item": item, "intent": _new_intent(), "evidenceChainSupported": True,
                "discussionLinkSupported": True, "linkCsrf": user["csrf"],
                "linkDraft": payload, "message": message, **_archive_link_context(conn, item["problemUid"]),
            }, status=status)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/staff/problems/{uid}/discussion-links/{topic_id}/actions")
    async def staff_discussion_link_action(uid: str, topic_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "archive_editor")
            _check_staff_csrf(user, {"csrf": payload.get("linkCsrf")})
            try:
                result = _run(conn, lambda: _change_problem_discussion(conn, user, uid, topic_id, payload))
                message = "请求已处理，请查看当前关联状态。" if result["replayed"] else {
                    "withdraw": "关联已撤回。", "restore": "关联已恢复。", "correct": "关联楼层已更正。"
                }[payload["action"]]
                status = 200
            except ApiError as exc:
                message, status = exc.message, exc.status
            item = problem_detail(conn, "", uid)
            response = _html(request, "staff_problem.html", {
                "item": item, "intent": _new_intent(), "evidenceChainSupported": True,
                "discussionLinkSupported": True, "linkCsrf": user["csrf"], "message": message,
                "actionDraft": {**payload, "topicId": topic_id}, **_archive_link_context(conn, item["problemUid"]),
            }, status=status)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/staff/problems/{uid}/events")
    async def staff_problem_event(uid: str, request: Request):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        with _db(request) as conn:
            if not may_read_candidates(conn, request):
                raise ApiError(404, "not_found", "没有这个问题。")
        if not payload.get("intentId"):
            payload["intentId"] = _new_intent()
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _run(conn, lambda: _add_event(conn, user, uid, payload))
                item = problem_detail(conn, "", uid)
        except ApiError as exc:
            with _db(request) as conn:
                viewer = _optional_user(conn, request)
                if not may_read_candidates(conn, request):
                    raise ApiError(404, "not_found", "没有这个问题。")
                try:
                    item = problem_detail(conn, "", uid)
                except ApiError:
                    item = None
                can_link = viewer is not None and "archive_editor" in set(json.loads(viewer["roles"]))
                link_context = _archive_link_context(conn, item["problemUid"]) if can_link and item else {}
            response = _html(
                request,
                "staff_problem.html",
                {"item": item, "intent": payload.get("intentId") or _new_intent(), "message": exc.message,
                 "draft": payload, "evidenceChainSupported": True, "discussionLinkSupported": can_link,
                 "linkCsrf": viewer["csrf"] if can_link else "", **link_context},
                status=exc.status,
            )
            response.headers["Cache-Control"] = "private, no-store"
            return response
        can_link = "archive_editor" in set(json.loads(user["roles"]))
        with _db(request) as conn:
            link_context = _archive_link_context(conn, item["problemUid"]) if can_link else {}
        response = _html(request, "staff_problem.html", {"item": item, "intent": _new_intent(), "message": "已记入时间线。",
                         "evidenceChainSupported": True, "discussionLinkSupported": can_link,
                         "linkCsrf": user["csrf"] if can_link else "", **link_context})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/login")
    def login_page(request: Request, next: str = "/account"):
        return _html(request, "login.html", {"next": _safe_next(next)})

    @app.post("/login")
    async def login_form(request: Request):
        payload = await _body(request)
        try:
            result = await (run_campus(_authenticate, request, payload) if campus(request)
                            else run_in_threadpool(_authenticate, request, payload))
        except ApiError as exc:
            return _html(request, "login.html", {"message": exc.message, "next": _safe_next(str(payload.get("next", ""))),
                         "email": str(payload.get("email", "")).strip().lower()[:320]}, status=exc.status)
        response = RedirectResponse(_safe_next(str(payload.get("next", ""))), status_code=303)
        response.set_cookie("session", result["token"], httponly=True, samesite="lax", path="/")
        return response

    @app.get("/recovery")
    def recovery_page(request: Request):
        try:
            _recovery_config(request.app.state.settings)
        except ApiError as exc:
            return _recovery_html(request, {"unavailable": True, "message": exc.message}, status=exc.status)
        return _recovery_html(request, {})

    @app.post("/recovery")
    async def recovery_form(request: Request):
        payload = {}
        try:
            _recovery_config(request.app.state.settings)
            payload = await _recovery_body(request)
            if payload.get("action") == "request":
                result, background = await run_campus(_campus_request_recovery, request, payload)
                response = _recovery_html(request, {"notice": result["message"],
                                                    "email": _auth_form_fields(payload)["email"]}, status=202)
                response.background = background
                return response
            if payload.get("action") != "reset":
                raise ApiError(422, "invalid_field", "请选择申请恢复代码或重置密码。")
            await run_campus(_campus_reset_password, request, payload)
        except ApiError as exc:
            return _recovery_html(request, {"message": exc.message, "unavailable": exc.code == "recovery_unavailable",
                                           "email": _auth_form_fields(payload)["email"]}, status=exc.status)
        response = _recovery_html(request, {"ok": True})
        response.delete_cookie("session", path="/")
        return response

    @app.get("/register")
    def register_page(request: Request):
        unavailable = not campus(request) and not request.app.state.settings.demo_fixtures
        return _html(request, "register.html", {'registrationUnavailable': unavailable})

    @app.post("/register")
    async def register_form(request: Request):
        if not campus(request) and not request.app.state.settings.demo_fixtures:
            return _html(request, "register.html", {'registrationUnavailable': True}, status=503)
        payload = await _body(request)
        if campus(request):
            try:
                if 'confirm_password' in payload and payload['confirm_password'] != payload.get('password'):
                    raise ApiError(422, 'invalid_field', '两次输入的密码不一致，请重新输入。')
                await run_campus(_campus_register, request, payload)
            except ApiError as exc:
                return _html(request, "register.html", {"message": exc.message, "draft": _auth_form_fields(payload)}, status=exc.status)
            return RedirectResponse("/verify", status_code=303)
        try:
            with _db(request) as conn:
                _run(conn, lambda: _register(conn, payload))
        except ApiError as exc:
            return _html(request, "register.html", {"message": exc.message, "draft": _auth_form_fields(payload)}, status=exc.status)
        return RedirectResponse("/demo/mailbox", status_code=303)

    @app.get("/demo/mailbox")
    def mailbox_page(request: Request):
        if not request.app.state.settings.demo_fixtures:
            raise ApiError(404, "not_found", "没有这个地址。")
        with _db(request) as conn:
            rows = conn.execute(
                """
                SELECT u.email, t.token, t.consumed FROM email_tokens t
                JOIN users u ON u.forum_user_id = t.forum_user_id
                WHERE t.purpose = 'verify' ORDER BY t.token
                """
            ).fetchall()
        return _html(request, "mailbox.html", {"items": [dict(row) for row in rows]})

    @app.get("/verify")
    def verify_page(request: Request, token: str = ""):
        if campus(request):
            return _html(request, "verify.html", {})
        try:
            with _db(request) as conn:
                _run(conn, lambda: _verify(conn, {"token": token}))
        except ApiError as exc:
            return _html(request, "verify.html", {"ok": False, "message": exc.message}, status=exc.status)
        return _html(request, "verify.html", {"ok": True})

    @app.post("/verify")
    async def verify_form(request: Request):
        if not campus(request):
            raise ApiError(404, "not_found", "没有这个地址。")
        payload = await _body(request)
        try:
            if payload.get("action") == "resend":
                await run_campus(_campus_resend, request, payload)
                return _html(request, "verify.html", {"notice": "如果该账号等待验证，验证码将发送到邮箱。",
                                                       "email": _auth_form_fields(payload)["email"]})
            await run_campus(_campus_verify, request, payload)
        except ApiError as exc:
            return _html(request, "verify.html", {"message": exc.message, "email": str(payload.get("email", "")).strip().lower()[:320]}, status=exc.status)
        return _html(request, "verify.html", {"ok": True})

    @app.post("/logout")
    def logout_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user:
                conn.execute("DELETE FROM sessions WHERE token = ?", (user["token"],))
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie("session", path="/")
        return response

    @app.get("/account/blocks")
    def blocks_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                response = RedirectResponse("/login?next=/account/blocks", status_code=303)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            rows = conn.execute(
                """
                SELECT u.handle, u.nickname FROM blocks b
                JOIN users u ON u.forum_user_id = b.blocked_id
                WHERE b.blocker_id = ?
                ORDER BY u.handle
                """,
                (user["forum_user_id"],),
            ).fetchall()
        response = _html(request, "blocks.html", {"items": [dict(row) for row in rows],
                                                   "blockCsrf": user['csrf'], "blockCsrfSupported": True})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post("/account/blocks")
    async def block_form(request: Request):
        payload = await _body(request)
        handle = str(payload.get("handle", "")).strip()
        nxt = _safe_next(str(payload.get("next", "/account/blocks")))
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': payload.get('blockCsrf')}, '会话已变更，请核对当前账号后再次操作。')
                _run(conn, lambda: _block(conn, user, handle, True))
        except ApiError as exc:
            response = _html(request, "blocks.html", {"items": [], "message": exc.message,
                                                       "blockCsrfSupported": True}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return RedirectResponse(nxt, status_code=303)

    @app.post("/account/blocks/remove")
    async def unblock_form(request: Request):
        payload = await _body(request)
        handle = str(payload.get("handle", "")).strip()
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': payload.get('blockCsrf')}, '会话已变更，请核对当前账号后再次操作。')
                _run(conn, lambda: _block(conn, user, handle, False))
        except ApiError as exc:
            response = _html(request, "blocks.html", {"items": [], "message": exc.message,
                                                       "blockCsrfSupported": True}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return RedirectResponse("/account/blocks", status_code=303)

    @app.get("/account/closure")
    def closure_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
        return _html(
            request,
            "closure.html",
            {
                "email": user["email"] if user else "",
                "intent": _new_intent(),
                "effect": CLOSURE_EFFECT,
                "confirmation": CLOSURE_CONFIRMATION,
            },
        )

    @app.post("/account/closure")
    async def closure_form(request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                actor = _optional_user(conn, request)
                body = _run(conn, lambda: _close_account(conn, payload, actor))
        except ApiError as exc:
            return _html(
                request,
                "closure.html",
                {
                    "message": exc.message,
                    "email": payload.get("email", ""),
                    "intent": payload.get("intentId") or _new_intent(),
                    "effect": CLOSURE_EFFECT,
                    "confirmation": CLOSURE_CONFIRMATION,
                },
                status=exc.status,
            )
        response = RedirectResponse(f"/account/closed?id={body['closureId']}", status_code=303)
        response.delete_cookie("session", path="/")
        return response

    @app.get("/account/closed")
    def closed_page(request: Request, id: str = ""):
        with _db(request) as conn:
            row = conn.execute("SELECT * FROM account_closures WHERE id = ?", (id,)).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "没有这张注销回执。")
        return _html(request, "closed.html", {"receipt": _closure_body(row)})

    @app.get("/account")
    def account_page(request: Request):
        if getattr(request.app.state, 'trial_release_selection', None):
            return _html(request, 'campus_account.html', {})

        from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL

        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse("/login?next=/account", status_code=303)
            unread = conn.execute(
                "SELECT COUNT(*) FROM notifications n WHERE n.user_id = ? AND n.read_at IS NULL AND " + VISIBLE_NOTIFICATION_SQL,
                (user["forum_user_id"], LEGACY_QUOTE_BODY),
            ).fetchone()[0]
        return _html(request, "account.html", {"unread": unread, "correctionSupported": True, 'bookmarksSupported': True,
                                                'followingSupported': True, 'annualReviewSupported': True})

    @app.get('/account/annual-review')
    def annual_review_page(request: Request):
        from site_app import annual_review
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                response = RedirectResponse('/login?next=/account/annual-review', status_code=303)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            review = annual_review.state(conn, user['forum_user_id'], annual_review.current_year())
        response = _html(request, 'annual_review.html', {'review': review, 'annualCsrf': user['csrf']})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/account/annual-review/enable')
    async def annual_review_enable_form(request: Request):
        from site_app import annual_review
        form = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': form.get('csrf')})
                _run(conn, lambda: annual_review.enable(conn, user))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/account/annual-review', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post('/account/annual-review/regenerate')
    async def annual_review_regenerate_form(request: Request):
        from site_app import annual_review
        form = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': form.get('csrf')})
                _run(conn, lambda: annual_review.regenerate(conn, user))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/account/annual-review', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post('/account/annual-review/disable')
    async def annual_review_disable_form(request: Request):
        from site_app import annual_review
        form = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': form.get('csrf')})
                _run(conn, lambda: annual_review.disable(conn, user))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/account/annual-review', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.get('/account/export')
    def account_export_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None or user['closed']:
                return RedirectResponse('/login?next=/account/export', status_code=303,
                                        headers={'Cache-Control': 'private, no-store'})
            csrf, handle = user['csrf'], user['handle']
        return _html(request, 'account_export.html', {'csrf': csrf, 'export_handle': handle})

    @app.post('/account/export')
    async def account_export_download(request: Request):
        payload = await _body(request)
        return await to_thread.run_sync(_account_export_download, request, payload, limiter=export_workers)

    def _account_export_download(request: Request, payload: dict):
        import io
        import os
        import zipfile
        from site_app.account_export import ExportTooLarge, ResearchExportUnavailable, build_attachment_export, build_export
        from site_app.main import _forum_ok
        from site_app.research_access_l184 import may_read_candidates
        try:
            option = payload.get('includeAttachments')
            include_attachments = option == '1'
            with _db(request) as conn:
                user = _require_user(conn, request)
                if user['closed']:
                    raise ApiError(403, 'account_closed', '账号已注销，无法导出。')
                _check_staff_csrf(user, payload)
                if payload.get('handle') != user['handle']:
                    raise ApiError(409, 'session_changed', '账号已切换，请重新打开导出页面。')
                if option not in (None, '', '1'):
                    raise ApiError(422, 'invalid_field', '附件导出选项无效。')
                pilot_mail.limit_attempt(conn, request.app.state.settings, user['email'], 'export')
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                if user['closed']:
                    raise ApiError(403, 'account_closed', '账号已注销，无法导出。')
                _check_staff_csrf(user, payload)
                if payload.get('handle') != user['handle']:
                    raise ApiError(409, 'session_changed', '账号已切换，请重新打开导出页面。')
                password = payload.get('password')
                if not isinstance(password, str) or len(password) > 256 or not _password_ok(password, user['password_hash']):
                    raise ApiError(401, 'reauthentication_failed', '密码不正确，请重新输入。')
                actor, token = user['forum_user_id'], user['token']
                password_hash = user['password_hash']
                research_path = (Path(os.environ['PROBLEM_REVIEW_DB'])
                                 if getattr(request.app.state, 'internal_archive', False)
                                 and os.environ.get('PROBLEM_REVIEW_DB') and user['campus_eligible']
                                 and user['email_verified'] and may_read_candidates(conn, request) else None)
                data = build_export(conn, user, research_path)
                attachment_metadata, attachment_files = (build_attachment_export(conn, user, _forum_ok(request))
                                                         if include_attachments else ([], []))
            with _db(request) as conn:
                conn.execute('BEGIN')
                current = _optional_user(conn, request)
                if (current is None or current['closed'] or current['forum_user_id'] != actor or current['token'] != token
                        or current['password_hash'] != password_hash):
                    raise ApiError(409, 'session_changed', '会话已变化，请重新登录后导出。')
                if research_path is not None and (not current['campus_eligible'] or not current['email_verified']
                                                  or not may_read_candidates(conn, request)):
                    raise ApiError(409, 'session_changed', '研究审校资格已变化，请重新登录后导出。')
                if build_export(conn, current, research_path) != data:
                    raise ApiError(409, 'export_changed', '导出期间内容或权限发生变化，请重新导出。')
                if include_attachments and build_attachment_export(conn, current, _forum_ok(request))[0] != attachment_metadata:
                    raise ApiError(409, 'export_changed', '导出期间附件或权限发生变化，请重新导出。')
        except ExportTooLarge:
            return _private_error(request, ApiError(413, 'export_too_large', '当前数据量超过单次导出限制，请联系站务。'))
        except ResearchExportUnavailable:
            return _private_error(request, ApiError(503, 'research_export_unavailable', '研究审校数据暂不可用，请稍后重试。'))
        except ApiError as exc:
            return _private_error(request, exc)
        if include_attachments:
            data['scope']['attachment_files'] = attachment_metadata
            data['omitted'].remove('attachment_bytes')
            data['omitted'].append('other_attachment_bytes')
            output = io.BytesIO()
            with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as archive:
                archive.writestr('community-data.json', json.dumps(data, ensure_ascii=False).encode('utf-8'))
                for path, content in attachment_files:
                    archive.writestr(path, content)
            body, media_type, filename = output.getvalue(), 'application/zip', 'community-data.zip'
        else:
            body, media_type, filename = json.dumps(data, ensure_ascii=False).encode('utf-8'), 'application/json', 'community-data.json'
        return Response(body, media_type=media_type,
                        headers={'Cache-Control': 'private, no-store', 'Content-Disposition': f'attachment; filename="{filename}"',
                                 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': 'sandbox'})

    @app.get("/account/profile")
    def profile_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse("/login?next=/account/profile", status_code=303)
            profile = {
                "nickname": user["nickname"],
                "bio": user["bio"],
                "researchAreas": ", ".join(json.loads(user["research_areas"])),
                "campusEligible": bool(user["campus_eligible"]),
                "campusBadgeVisible": bool(user["campus_badge_visible"]),
            }
        return _html(request, "profile.html", {"profile": profile, 'csrf': user['csrf']})

    def avatar_page_response(request: Request, *, message: str = '', status: int = 200, crop: dict | None = None):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None or user['closed']:
                if status == 200:
                    return RedirectResponse('/login?next=/account/avatar', status_code=303,
                                            headers={'Cache-Control': 'private, no-store'})
                return _private_error(request, ApiError(401, 'unauthenticated', '请先登录。'))
            version, present = avatar_state(conn, user['forum_user_id'])
        crop_values = {}
        for name, low, high, default in [('cropX', 0, 1000, 500), ('cropY', 0, 1000, 500), ('zoom', 100, 300, 100)]:
            try:
                crop_values[name] = parse_number((crop or {}).get(name), low, high, name)
            except ApiError:
                crop_values[name] = default
        return _html(request, 'avatar.html', {'avatarVersion': version, 'avatarPresent': present,
                     'avatarCsrf': user['csrf'], 'message': message, 'crop': crop_values}, status=status)

    @app.get('/account/avatar')
    def avatar_page(request: Request, saved: str = ''):
        return avatar_page_response(request, message='头像已更新。' if saved == '1' else '')

    @app.post('/account/avatar')
    async def upload_avatar(request: Request):
        form = {}
        try:
            with _db(request) as conn:
                original = _require_user(conn, request)
                if original['closed']:
                    raise ApiError(401, 'unauthenticated', '请先登录。')
                _require_verified(original)
                actor_id = original['forum_user_id']
            form, raw = await _read_avatar_upload(request)
            with _db(request) as conn:
                user = _require_user(conn, request)
                if user['closed'] or user['forum_user_id'] != actor_id:
                    raise ApiError(403, 'forbidden', '账号已变化，请重新打开后再试。')
                _require_verified(user)
                _check_staff_csrf(user, {'csrf': form['avatarCsrf']}, '账号已变化，请重新打开后再试。')
            version = parse_number(form['expectedVersion'], 0, 9223372036854775807, '头像版本')
            x = parse_number(form['cropX'], 0, 1000, '横向位置')
            y = parse_number(form['cropY'], 0, 1000, '纵向位置')
            zoom = parse_number(form['zoom'], 100, 300, '缩放')
            content = await to_thread.run_sync(prepare_avatar, raw, x, y, zoom, limiter=avatar_workers)
            with _db(request) as conn:
                def save():
                    current = _require_user(conn, request)
                    if current['closed'] or current['forum_user_id'] != actor_id:
                        raise ApiError(403, 'forbidden', '账号已变化，请重新打开后再试。')
                    _require_verified(current)
                    _check_staff_csrf(current, {'csrf': form['avatarCsrf']}, '账号已变化，请重新打开后再试。')
                    save_avatar(conn, actor_id, version, content)
                _run(conn, save)
        except ApiError as exc:
            return avatar_page_response(request, message=exc.message, status=exc.status, crop=form)
        return RedirectResponse('/account/avatar?saved=1', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post('/account/avatar/remove')
    async def remove_avatar(request: Request):
        try:
            with _db(request) as conn:
                original = _require_user(conn, request)
                if original['closed']:
                    raise ApiError(401, 'unauthenticated', '请先登录。')
                actor_id = original['forum_user_id']
            payload = await _read_avatar_remove(request)
            version = parse_number(payload.get('expectedVersion'), 0, 9223372036854775807, '头像版本')
            with _db(request) as conn:
                def remove():
                    user = _require_user(conn, request)
                    if user['closed'] or user['forum_user_id'] != actor_id:
                        raise ApiError(403, 'forbidden', '账号已变化，请重新打开后再试。')
                    _check_staff_csrf(user, {'csrf': payload.get('avatarCsrf')}, '账号已变化，请重新打开后再试。')
                    save_avatar(conn, user['forum_user_id'], version, None)
                _run(conn, remove)
        except ApiError as exc:
            return avatar_page_response(request, message=exc.message, status=exc.status)
        return RedirectResponse('/account/avatar?saved=1', status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.get('/users/{handle}/avatar.png')
    def public_avatar(handle: str, request: Request):
        headers = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        with _db(request) as conn:
            row = conn.execute('SELECT a.content FROM user_avatars a JOIN users u ON u.forum_user_id=a.user_id '
                               'WHERE u.handle=? AND u.closed=0 AND a.content IS NOT NULL', (handle,)).fetchone()
        if row is None:
            return Response(status_code=404, headers=headers)
        return Response(row['content'], media_type='image/png', headers=headers)

    @app.post("/account/profile")
    async def profile_form(request: Request):
        payload = await _body(request)
        areas = [part.strip() for part in str(payload.get("researchAreas", "")).split(",") if part.strip()]
        body = {
            "nickname": payload.get("nickname"),
            "bio": payload.get("bio"),
            "researchAreas": areas,
            "campusBadgeVisible": str(payload.get("campusBadgeVisible", "")).lower() in {"1", "true", "on", "yes"},
        }
        user = None
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                eligible = bool(user["campus_eligible"])
                _check_staff_csrf(user, {'csrf': payload.get('profileCsrf')},
                                  '会话已变化，请核对当前账号后再次提交。')
                _run(conn, lambda: _update_profile(conn, user, body))
                handle = user["handle"]
        except ApiError as exc:
            return _html(
                request,
                "profile.html",
                {
                    "message": exc.message,
                    'csrf': user['csrf'] if user else '',
                    "profile": {
                        "nickname": body.get("nickname") or "",
                        "bio": body.get("bio") or "",
                        "researchAreas": ", ".join(areas),
                        "campusEligible": locals().get("eligible", False),
                        "campusBadgeVisible": body["campusBadgeVisible"],
                    },
                },
                status=exc.status,
            )
        return RedirectResponse(f"/users/{handle}", status_code=303)

    @app.get("/account/notifications")
    def notifications_page(request: Request, kind: str = 'all', unread: str = '0', after: str = ''):
        from site_app.floor_links import floor_path
        from site_app.notification_inbox import inbox_page

        try:
            with _db(request) as conn:
                user = _optional_user(conn, request)
                if user is None:
                    response = RedirectResponse("/login?next=/account/notifications", status_code=303)
                    response.headers["Cache-Control"] = "private, no-store"
                    return response
                if unread not in {'0', '1'}:
                    raise ApiError(422, 'invalid_field', '通知筛选条件无效。')
                conn.execute('BEGIN')
                rows, next_after = inbox_page(conn, user['forum_user_id'], kind, unread == '1', after)
                items = [_notification(row) for row in rows]
                if getattr(request.app.state, 'trial_release_selection', None):
                    from site_app.campus_inbox import notification_details
                    for item, row in zip(items, rows):
                        item.update(notification_details(conn, request, row))
        except ApiError as exc:
            response = _html(request, 'notifications.html', {'items': [], 'message': exc.message, 'kind': 'all',
                             'unread': '0', 'nextAfter': None}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        for item, row in zip(items, rows):
            item['kind'] = row['kind'] if row['kind'] in {'reply', 'mention', 'review'} else 'system'
            if item['kind'] == 'review':
                item['pageHref'], item['pageLabel'] = _review_notification_target(row)
            elif row['kind'] == 'news':
                item['kind'] = 'news'
            elif item['topicId'] and item['postNumber']:
                item['pageHref'] = floor_path(item['topicId'], item['postNumber'])
        response = _html(
            request,
            "notifications.html",
            {"items": items, 'csrf': user['csrf'], 'kind': kind, 'unread': unread, 'nextAfter': next_after},
        )
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post('/api/v1/me/recent-reading/resolve')
    async def resolve_recent_reading(request: Request):
        if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
            raise ApiError(415, 'unsupported_media', '请求格式无效。')
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 16384:
                raise ApiError(413, 'too_large', '阅读记录请求过大。')
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise ApiError(422, 'invalid_field', '阅读记录格式无效。') from None
        if not isinstance(payload, dict) or not isinstance(payload.get('items'), list) or len(payload['items']) > 50:
            raise ApiError(422, 'invalid_field', '阅读记录格式无效。')
        pairs = []
        for item in payload['items']:
            if (not isinstance(item, dict) or type(item.get('topicId')) is not int or
                    type(item.get('postNumber')) is not int or not 0 < item['topicId'] <= 9223372036854775807 or
                    not 0 < item['postNumber'] <= 9223372036854775807):
                raise ApiError(422, 'invalid_field', '阅读记录格式无效。')
            pair = (item['topicId'], item['postNumber'])
            if pair not in pairs:
                pairs.append(pair)
        with _db(request) as conn:
            user = _require_user(conn, request)
            found = {}
            if pairs:
                placeholders = ','.join('(?,?)' for _ in pairs)
                rows = conn.execute(
                    "SELECT t.id,t.title,p.post_number FROM posts p JOIN topics t ON t.id=p.topic_id "
                    "JOIN communities c ON c.id=t.community_id WHERE (p.topic_id,p.post_number) IN (" + placeholders + ") "
                    "AND p.state='published' AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
                    [value for pair in pairs for value in pair],
                ).fetchall()
                found = {(row['id'], row['post_number']): row['title'] for row in rows}
            items = [{'topicId': topic, 'postNumber': number, 'title': found[(topic, number)],
                      'href': floor_path(topic, number)} for topic, number in pairs if (topic, number) in found]
        return JSONResponse({'handle': user['handle'], 'items': items}, headers={'Cache-Control': 'private, no-store'})

    @app.post("/account/notifications/{notification_id}/read")
    async def notification_read_form(notification_id: str, request: Request):
        from site_app.floor_links import floor_path

        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _visible_notification(conn, user, notification_id)
                _check_staff_csrf(user, payload)
                item = _run(conn, lambda: _mark_read(conn, user, notification_id))
                row = conn.execute(
                    "SELECT * FROM notifications WHERE id = ?",
                    (notification_id,),
                ).fetchone()
                target = None
                if row and getattr(request.app.state, 'trial_release_selection', None):
                    from site_app.campus_inbox import problem_notice
                    target = problem_notice(conn, request, row).get('pageHref')
        except ApiError as exc:
            response = _html(request, "notifications.html", {"items": [], "message": exc.message}, status=exc.status)
            response.headers["Cache-Control"] = "private, no-store"
            return response
        if target:
            response = RedirectResponse(target, status_code=303)
        elif row and row['kind'] == 'review':
            response = RedirectResponse(_review_notification_target(row)[0], status_code=303)
        elif row and row["topic_id"] and row["post_number"]:
            response = RedirectResponse(floor_path(row['topic_id'], row['post_number']), status_code=303)
        else:
            response = RedirectResponse("/account/notifications", status_code=303)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/users/{handle}")
    def public_profile_page(handle: str, request: Request, after: str = ''):
        if after and (not re.fullmatch(r'[1-9][0-9]{0,18}', after) or int(after) > 9223372036854775807):
            raise ApiError(422, 'invalid_field', '贡献分页参数无效。')
        campus = bool(getattr(request.app.state, 'trial_release_selection', None))
        section = request.query_params.get('scope', 'all') if campus else 'all'
        search = request.query_params.get('q', '').strip() if campus else ''
        if section not in {'all', 'topic', 'reply'} or len(search) > 100:
            raise ApiError(422, 'invalid_field', '请检查公开贡献筛选条件。')
        with _db(request) as conn:
            conn.execute('BEGIN')
            profile = _public_profile(conn, handle, include_contributions=False)
            target = _user_by_handle(conn, handle)
            _, avatar_present = avatar_state(conn, target['forum_user_id'])
            avatar_present = avatar_present and not target['closed']
            visible = (
                " FROM posts p JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
                "WHERE p.author_id=? AND p.state='published' AND p.anonymous=0 AND t.state='published' "
                "AND t.visibility='public' AND c.visibility='public'"
            )
            params = [target['forum_user_id']]
            counts = None
            if campus:
                counts = conn.execute(
                    'SELECT COUNT(*) AS total, COUNT(CASE WHEN p.post_number=1 THEN 1 END) AS topics' + visible,
                    params,
                ).fetchone()
            if section == 'topic':
                visible += ' AND p.post_number=1'
            elif section == 'reply':
                visible += ' AND p.post_number>1'
            if search:
                visible += ' AND instr(lower(t.title),lower(?))>0'
                params.append(search)
            if after:
                visible += ' AND p.id<?'
                params.append(int(after))
            contributions = conn.execute(
                'SELECT p.id,p.post_number,t.id AS topic_id,t.title' + visible + ' ORDER BY p.id DESC LIMIT 21',
                params,
            ).fetchall()
            viewer = _optional_user(conn, request)
            follow_state = None
            message_state = None
            # W8-12 公开粉丝：默认不披露。未开启时 followerCount 为 None，模板什么都不渲染。
            from site_app.followers import follower_total, is_public as follower_public
            follower_count = None
            if not target['closed'] and follower_public(conn, target['forum_user_id']):
                follower_count = follower_total(conn, target['forum_user_id'])
            if viewer and viewer['forum_user_id'] != target['forum_user_id']:
                actor, target_id = viewer['forum_user_id'], target['forum_user_id']
                following = bool(conn.execute('SELECT 1 FROM user_follows WHERE user_id=? AND target_id=?', (actor, target_id)).fetchone())
                blocked = conn.execute('SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR (blocker_id=? AND blocked_id=?)',
                                       (actor, target_id, target_id, actor)).fetchone()
                if following or (not target['closed'] and not blocked):
                    follow_state = {'following': following, 'csrf': viewer['csrf']}
                if not target['closed'] and not blocked:
                    message_state = {'csrf': viewer['csrf']}
            academic = {}
            if campus:
                from site_app.academic_identity import public
                academic = public(conn, target, viewer)
        items = [{'title': row['title'], 'postNumber': row['post_number'],
                  'href': floor_path(row['topic_id'], row['post_number'])} for row in contributions[:20]]
        template = 'campus_profile.html' if campus else 'user.html'
        response = _html(request, template, {'profile': profile, 'counts': counts, 'scope': section, 'search': search,
                         'academic': academic,
                         'followAvailable': not target['closed'] or bool(follow_state),
                         'followState': follow_state, 'messageState': message_state,
                         'contributions': items, 'after': after,
                         'avatarPresent': avatar_present,
                         'followerCount': follower_count,
                         'nextAfter': contributions[19]['id'] if len(contributions) > 20 else None})
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/account/posts")
    def posts_page(request: Request, message: str = ""):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse("/login?next=/account/posts", status_code=303)
            conn.execute('BEGIN')
            submissions = _my_posts(conn, user)
            topics, replies = submissions['topics'], submissions['replies']
            pending_attachments = {}
            for item in conn.execute(
                'SELECT a.topic_id,a.post_number,a.id,a.name,a.media_type FROM attachments a '
                'JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number '
                'JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id '
                "WHERE p.author_id=? AND p.state IN ('pending','returned') AND a.state='published' "
                "AND t.state='published' AND t.visibility='public' AND c.visibility='public' ORDER BY a.id",
                (user['forum_user_id'],),
            ):
                if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', item['id']):
                    pending_attachments.setdefault((item['topic_id'], item['post_number']), []).append(dict(item))
            for reply in replies:
                reply['pendingAttachments'] = pending_attachments.get((reply['topicId'], reply['postNumber']), [])
            topic_attachments = {}
            if not user['closed']:
                for item in conn.execute(
                    'SELECT a.topic_id,a.id,a.name,a.media_type FROM attachments a '
                    'JOIN topics t ON t.id=a.topic_id JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number '
                    "WHERE t.author_id=? AND p.author_id=t.author_id AND t.state IN ('pending','needs_revision') "
                    "AND p.post_number=1 AND p.state='pending' AND a.state='published' ORDER BY a.id",
                    (user['forum_user_id'],),
                ):
                    if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', item['id']):
                        topic_attachments.setdefault(item['topic_id'], []).append(dict(item))
            for topic in topics:
                topic['pendingAttachments'] = topic_attachments.get(topic['topicId'], [])
        for topic in topics:
            topic["label"] = "未公开" if topic["state"] == "published" and not topic["publiclyListed"] else _topic_label(topic["state"], topic["visibility"])
        for reply in replies:
            reply['label'] = '未公开' if reply['state'] == 'published' and not reply['publiclyListed'] else STATE_LABELS.get(reply['state'], reply['state'])
            if reply['publiclyListed']:
                reply['pageHref'] = floor_path(reply['topicId'], reply['postNumber'])
        response = _html(request, "posts.html", {"topics": topics, "replies": replies, "intent": _new_intent(), "message": message,
                                                  "postsOwner": user['handle'],
                                                  "writeCsrf": user['csrf'], "revisionCsrfSupported": True, "topicHistorySupported": True})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get('/account/topics/{topic_id}/history')
    def own_topic_history_page(topic_id: int, request: Request):
        from site_app.topic_history_l184 import topic_history
        try:
            with _db(request) as conn:
                user = _optional_user(conn, request)
                if user is None:
                    return RedirectResponse(f'/login?next=/account/topics/{topic_id}/history', status_code=303,
                                            headers={'Cache-Control': 'private, no-store'})
                result = topic_history(conn, user, topic_id, request.query_params.get('before'))
            response = _html(request, 'topic_history_l184.html', {'item': result, 'historyOwner': user['handle']})
        except ApiError as exc:
            response = _html(request, 'error.html', {'message': exc.message, 'error_status': exc.status}, status=exc.status)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/account/replies/{topic_id}/{post_number}/attachments/{attachment_id}')
    def own_pending_reply_attachment(request: Request, topic_id: int, post_number: int, attachment_id: str):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                item = _pending_reply_attachment(conn, user, topic_id, post_number, attachment_id, staff=False)
            headers['Content-Disposition'] = content_disposition(item['name'], item['media_type'])
            return Response(item['content'], media_type=item['media_type'], headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.get('/account/topics/{topic_id}/attachments/{attachment_id}')
    def own_pending_topic_attachment(request: Request, topic_id: int, attachment_id: str):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                item = _pending_topic_attachment(conn, user, topic_id, attachment_id, staff=False)
            headers['Content-Disposition'] = content_disposition(item['name'], item['media_type'])
            return Response(item['content'], media_type=item['media_type'], headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.get("/account/reputation")
    def reputation_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                response = RedirectResponse("/login?next=/account/reputation", status_code=303)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            reputation = _reputation(conn, user, include_private=True)
        response = _html(request, "reputation.html", {"reputation": reputation, "appealCsrf": user['csrf'],
                                                        "appealCsrfSupported": True})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get('/account/moderation-actions')
    def my_content_moderation_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                response = RedirectResponse('/login?next=/account/moderation-actions', status_code=303)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            items = _my_content_moderation(conn, user['forum_user_id'])
        response = _html(request, 'my_content_moderation.html', {'items': items})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post("/account/appeals")
    async def appeal_form(request: Request):
        payload = await _body(request)
        csrf = payload.pop('appealCsrf', '')
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': csrf}, '会话已变更，理由已保留；请核对当前账号后再次提交。')
                result = _run(conn, lambda: _appeal(conn, user, payload))
        except ApiError as exc:
            response = _html(request, 'appeal_error.html', {'message': exc.message,
                'reason': str(payload.get('reason', '')), 'decisionId': str(payload.get('decisionId', ''))}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        if result['duplicate']:
            response = _html(request, 'appeal_error.html', {'message': '该处理决定已有申诉，本次理由未另行提交。',
                'reason': str(payload.get('reason', '')), 'decisionId': str(payload.get('decisionId', ''))})
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return RedirectResponse("/account/reputation", status_code=303)

    @app.get("/communities/{slug}/compose")
    def compose_page(request: Request, slug: str):
        with _db(request) as conn:
            community = _public_community(conn, slug)
        return _html(request, "compose.html", {"community": community, "intent": _new_intent(), "title": "", "problemUid": request.query_params.get('problemUid', ''), "body": "", "topicKindSupported": True,
                                               "publishedProblem": request.query_params.get('publishedProblem', '')[:80],
                                               "publishedHash": request.query_params.get('publishedHash', '')[:64]})

    @app.post("/communities/{slug}/compose")
    async def compose_form(request: Request, slug: str):
        from site_app.research_access_l184 import may_read_candidates
        payload = await _body(request)
        csrf = payload.pop("writeCsrf", "")
        image_id = str(payload.pop("attachmentId", ""))
        attachments_json = str(payload.pop('attachmentIdsJson', '[]'))
        published_uid = str(payload.pop('publishedProblem', ''))
        published_hash = str(payload.pop('publishedHash', ''))
        payload.pop('publishedServiceKey', None)
        discard_published = payload.pop('discardPublishedBinding', '') == '1'
        if discard_published:
            published_uid = published_hash = ''
        if payload.get("topicKind") == "":
            payload.pop("topicKind")
        if payload.get("researchContributionKind") == "":
            payload.pop("researchContributionKind")
        payload["communityId"] = slug
        try:
            payload['attachmentIds'] = _form_attachment_ids(attachments_json, image_id)
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": csrf}, "会话已变更，内容已保留；请核对当前账号后再次提交。")
                service_key = None
                if published_uid or published_hash:
                    namespace = getattr(request.app.state, 'catalog_contribution_namespace', None)
                    validate = getattr(request.app.state, 'validate_catalog_contribution', None)
                    if namespace is None or validate is None:
                        raise ApiError(409, 'snapshot_unavailable', '问题关联不可用，请核对后重试。')
                    service_key = namespace(request, published_uid, published_hash)
                    payload['publishedProblem'] = published_uid
                    payload['publishedHash'] = published_hash
                    payload['publishedServiceKey'] = service_key
                    def existing_receipt():
                        current = _require_user(conn, request)
                        _check_staff_csrf(current, {"csrf": csrf}, "会话已变更，内容已保留；请核对当前账号后再次提交。")
                        if payload.get('problemUid') and not may_read_candidates(conn, request):
                            raise ApiError(422, "invalid_field", "没有这个公开问题。", {"problemUid": "问题编号不存在。"})
                        return _replay(conn, current['forum_user_id'], 'create-topic', payload)
                    if _run(conn, existing_receipt) is not None:
                        return RedirectResponse("/account/posts?message=主题已提交", status_code=303,
                                                headers={'Cache-Control': 'private, no-store'})
                    if validate(request, published_uid, published_hash) != service_key:
                        raise ApiError(409, 'snapshot_unavailable', '问题关联不可用，请核对后重试。')
                def submit_topic():
                    current = _require_user(conn, request)
                    _check_staff_csrf(current, {"csrf": csrf}, "会话已变更，内容已保留；请核对当前账号后再次提交。")
                    result = _create_topic(conn, current, payload, allow_problem_refs=may_read_candidates(conn, request))
                    if service_key is not None:
                        topic = conn.execute('SELECT id FROM topics WHERE id=? AND author_id=?',
                                             (result['topicId'], current['forum_user_id'])).fetchone()
                        if topic is None:
                            raise ApiError(409, 'topic_changed', '主题状态已变化，请核对后重试。')
                        now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                        try:
                            conn.execute("""INSERT INTO public_catalog_discussions_l184
                                (service_key,problem_id,projection_hash,topic_id,actor_id,created_at,updated_at,active)
                                VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(service_key,problem_id,projection_hash,topic_id,actor_id)
                                DO NOTHING""",
                                (service_key, published_uid, published_hash, result['topicId'], current['forum_user_id'], now, now))
                        except sqlite3.Error:
                            raise ApiError(503, 'binding_unavailable', '暂时无法保存问题关联，内容已保留，请稍后重试。') from None
                    return result
                _run(conn, submit_topic)
        except ApiError as exc:
            with _db(request) as conn:
                community = _public_community(conn, slug)
            return _html(
                request,
                "compose.html",
                {
                    "message": exc.message,
                    "community": community,
                    "intent": str(payload.get("intentId") or _new_intent()),
                    "title": payload.get("title", ""),
                    "problemUid": payload.get("problemUid", ""),
                    "publishedProblem": published_uid[:80], "publishedHash": published_hash[:64],
                    "topicKind": payload.get("topicKind", ""),
                    "researchContributionKind": payload.get("researchContributionKind", ""),
                    "topicKindSupported": True,
                    "body": payload.get("sourceMarkdown", ""),
                    "anonymous": str(payload.get("anonymous") or "") == "1",
                    "attachmentId": image_id,
                    "attachmentIdsJson": attachments_json,
                },
                status=exc.status,
            )
        return RedirectResponse("/account/posts?message=主题已提交", status_code=303)

    @app.get("/discussions/{topic_id}/reply")
    def reply_page(request: Request, topic_id: int, postNumber: int | None = None):
        with _db(request) as conn:
            conn.execute('BEGIN')
            if _public_topic(conn, topic_id) is None:
                raise ApiError(404, "not_found", "这个楼层不能引用。")
            excerpt = ""
            quote_meta = None
            if postNumber is not None:
                post = conn.execute(
                    "SELECT p.source_markdown, p.state, p.author_id, p.created_at, p.anonymous, u.nickname "
                    "FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
                    "WHERE p.topic_id = ? AND p.post_number = ?",
                    (topic_id, postNumber),
                ).fetchone()
                if post is None or post["state"] != "published":
                    raise ApiError(404, "not_found", "这个楼层不能引用。")
                reveal = visibility_policy(conn, _optional_user(conn, request), topic_id, post['author_id'])
                parts = visible_quote_segments(conn, post['source_markdown'], reveal, topic_id, postNumber)
                excerpt = next((line.strip()[:40] for part in parts for line in part.splitlines() if line.strip()), '')
                from site_app.anonymity import masked_nickname
                quote_meta = {'author': masked_nickname(post['nickname'], post['anonymous']),
                              'anonymous': bool(post['anonymous']),
                              'createdAt': post['created_at'], 'href': floor_path(topic_id, postNumber)}
        response = _html(request, "reply.html", {"topicId": topic_id, "postNumber": postNumber, "excerpt": excerpt, "quoteMeta": quote_meta, "intent": _new_intent()})
        return response

    @app.post("/discussions/{topic_id}/reply")
    async def reply_form(request: Request, topic_id: int):
        payload = await _body(request)
        post_number = 0
        body = {"sourceMarkdown": payload.get("sourceMarkdown", ""), "intentId": payload.get("intentId", ""),
                "anonymous": payload.get("anonymous", "0")}
        image_id = str(payload.get("attachmentId", ""))
        attachments_json = str(payload.get('attachmentIdsJson', '[]'))
        try:
            if payload.get("postNumber"):
                post_number = _form_integer(payload['postNumber'], "楼层号")
                if post_number < 1:
                    post_number = 0
                    raise ApiError(422, "invalid_field", "楼层号必须大于零。")
                body["quoteRef"] = {"topicId": topic_id, "postNumber": post_number, "excerpt": payload.get("excerpt", "")}
            body['attachmentIds'] = _form_attachment_ids(attachments_json, image_id)
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {"csrf": payload.get("writeCsrf")}, "会话已变更，内容已保留；请核对当前账号后再次提交。")
                result = _run(conn, lambda: _reply(conn, user, topic_id, body))
        except ApiError as exc:
            quote_meta = None
            if post_number:
                with _db(request) as conn:
                    if _public_topic(conn, topic_id) is not None:
                        post = conn.execute(
                            "SELECT p.created_at, p.anonymous, u.nickname FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
                            "WHERE p.topic_id=? AND p.post_number=? AND p.state='published'",
                            (topic_id, post_number),
                        ).fetchone()
                        if post:
                            from site_app.anonymity import masked_nickname
                            quote_meta = {'author': masked_nickname(post['nickname'], post['anonymous']),
                                          'anonymous': bool(post['anonymous']),
                                          'createdAt': post['created_at'],
                                          'href': floor_path(topic_id, post_number)}
            response = _html(request, "reply.html", {"message": exc.message, "topicId": topic_id, "postNumber": post_number,
                              "excerpt": payload.get("excerpt", ""), "body": payload.get("sourceMarkdown", ""),
                              "anonymous": str(payload.get("anonymous") or "") == "1",
                              "intent": payload.get("intentId") or _new_intent(), "attachmentId": image_id,
                              "attachmentIdsJson": attachments_json, "quoteMeta": quote_meta}, status=exc.status)
            response.headers["Cache-Control"] = "private, no-store"
            return response
        if result['state'] != 'published':
            return RedirectResponse('/account/posts?message=回复已提交，等待审核', status_code=303)
        return RedirectResponse(floor_path(topic_id, result['postNumber']), status_code=303)

    @app.post("/discussions/{topic_id}/report")
    async def report_form(request: Request, topic_id: int):
        payload = await _body(request)
        csrf = payload.pop('reportCsrf', '')
        payload["topicId"] = topic_id
        session_verified = False
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': csrf}, '会话已变更，说明已保留；请核对当前账号后再次提交。')
                session_verified = True
                result = _run(conn, lambda: _report(conn, user, payload))
        except ApiError as exc:
            intent = str(payload.get("intentId") or "")
            previous = None
            if exc.code == "intent_conflict" and INTENT.fullmatch(intent):
                with _db(request) as conn:
                    user = _optional_user(conn, request)
                    if user is not None:
                        previous = _submission_status(conn, user, "report", intent).get("reportId")
            response = _html(request, "report_error.html", {
                "message": exc.message, "topicId": topic_id, "postNumber": payload.get("postNumber", ""),
                "note": payload.get("note", ""), "ruleCode": payload.get("ruleCode", ""),
                "intent": intent if INTENT.fullmatch(intent) else _new_intent(),
                "conflict": exc.code == "intent_conflict", "previousReportId": previous,
                "reportCsrfSupported": True, "reportCsrf": csrf if session_verified else '',
                "sessionUnverified": not session_verified,
            }, status=exc.status)
            response.headers["Cache-Control"] = "private, no-store"
            return response
        response = RedirectResponse(f"/account/reports/{result['reportId']}", status_code=303)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/account/reports")
    def my_reports_page(request: Request):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                items = _my_report_receipts(conn, user)
        except ApiError as exc:
            return _private_error(request, exc)
        response = _html(request, "reports.html", {"items": items})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.get("/account/reports/{report_id}")
    def report_receipt(request: Request, report_id: str):
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                row = conn.execute(
                    "SELECT id, topic_id, post_number FROM reports WHERE id = ? AND reporter_id = ?",
                    (report_id, user["forum_user_id"]),
                ).fetchone()
                if row is None:
                    raise ApiError(404, "not_found", "没有这张举报回执。")
                receipt = dict(row)
        except ApiError as exc:
            return _private_error(request, exc)
        response = _html(request, "report_receipt.html", {"receipt": receipt})
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/discussions/{topic_id}/posts/{post_number}/like")
    async def like_form(topic_id: int, post_number: int, request: Request):
        payload = await _body(request)
        try:
            raw_desired = payload.get('desired', '1')
            if raw_desired not in {'0', '1'}:
                raise ApiError(422, 'invalid_field', '请选择赞同或取消赞同。')
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': payload.get('likeCsrf')})
                _run(conn, lambda: _like(conn, user, topic_id, post_number, {'desired': raw_desired == '1'}))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f"/discussions/{topic_id}?postNumber={post_number}#post-{post_number}", status_code=303)

    @app.post('/discussions/{topic_id}/posts/{post_number}/negative-feedback')
    async def negative_feedback_form(topic_id: int, post_number: int, request: Request):
        payload = await _body(request)
        try:
            raw_desired = payload.get('desired')
            if not isinstance(raw_desired, str) or raw_desired not in {'0', '1'}:
                raise ApiError(422, 'invalid_field', '请选择负反馈或撤回负反馈。')
            with _db(request) as conn:
                def submit():
                    user = _require_user(conn, request)
                    _check_staff_csrf(user, {'csrf': payload.get('negativeFeedbackCsrf')})
                    _negative_feedback_available(request)
                    return _negative_feedback(conn, user, topic_id, post_number, {'desired': raw_desired == '1'})
                _run(conn, submit)
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(floor_path(topic_id, post_number), status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post('/discussions/{topic_id}/poll')
    async def poll_create_form(topic_id: int, request: Request):
        from site_app import polls

        form = await _body(request)
        raw_options = form.get('pollOptions')
        if raw_options is None:
            options = [form.get(f'pollOption{i}') for i in range(polls.MAX_OPTIONS)]
        elif isinstance(raw_options, list):
            options = raw_options
        else:
            options = [raw_options]
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': form.get('pollCsrf')})
                _require_verified(user)
                _require_posting_allowed(conn, user)
                payload = {'question': form.get('pollQuestion'), 'options': options, 'days': form.get('pollDays')}
                _run(conn, lambda: polls.create_poll(conn, user, topic_id, **payload))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f"/discussions/{topic_id}#topic-poll", status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.post('/discussions/{topic_id}/poll/vote')
    async def poll_vote_form(topic_id: int, request: Request):
        from site_app import polls

        form = await _body(request)
        try:
            with _db(request) as conn:
                def submit():
                    user = _require_user(conn, request)
                    _check_staff_csrf(user, {'csrf': form.get('pollCsrf')})
                    _require_verified(user)
                    return polls.vote(conn, user, topic_id, form.get('option'))
                _run(conn, submit)
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f"/discussions/{topic_id}#topic-poll", status_code=303,
                                headers={'Cache-Control': 'private, no-store'})

    @app.get('/discussions/{topic_id}/posts/{post_number}/correct')
    def correction_page(topic_id: int, post_number: int, request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            if not (1 <= topic_id <= 2**63 - 1 and 1 <= post_number <= 2**63 - 1):
                raise ApiError(404, 'not_found', '没有可以更正的楼层。')
            post = conn.execute("SELECT * FROM posts WHERE topic_id=? AND post_number=? AND state='published'", (topic_id, post_number)).fetchone()
            if post is None or post['author_id'] != user['forum_user_id'] or _public_topic(conn, topic_id) is None:
                raise ApiError(404, 'not_found', '没有可以更正的楼层。')
            draft = {'sourceMarkdown': post['source_markdown'], 'expectedVersion': post['version'],
                     'intentId': _new_intent(), 'writeCsrf': user['csrf'], 'topicId': topic_id, 'postNumber': post_number}
        response = _html(request, 'correction.html', {'draft': draft})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/discussions/{topic_id}/posts/{post_number}/correct')
    async def correction_form(topic_id: int, post_number: int, request: Request):
        form = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': form.get('writeCsrf')}, '会话已变更，内容已保留；请核对当前账号后再次提交。')
                payload = {'sourceMarkdown': form.get('sourceMarkdown'), 'reason': form.get('reason'),
                           'expectedVersion': _form_integer(form.get('expectedVersion'), '版本'), 'intentId': form.get('intentId')}
                _run(conn, lambda: _correct_post(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            response = _html(request, 'correction_error.html', {'message': exc.message,
                'body': str(form.get('sourceMarkdown', '')), 'reason': str(form.get('reason', ''))}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return RedirectResponse('/account/corrections', status_code=303)

    @app.get('/account/corrections')
    def my_corrections_page(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            items = _my_corrections(conn, user)
        response = _html(request, 'my_corrections.html', {'items': items})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post("/discussions/{topic_id}/revisions")
    async def revise_form(request: Request, topic_id: int):
        payload = await _body(request)
        csrf = payload.pop('writeCsrf', '')
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': csrf}, '会话已变更，内容已保留；请核对当前账号后再次提交。')
                _run(conn, lambda: _revise(conn, user, topic_id, payload))
        except ApiError as exc:
            response = _html(
                request,
                "revision_error.html",
                {"message": exc.message, "body": str(payload.get("sourceMarkdown", ""))},
                status=exc.status,
            )
            response.headers["Cache-Control"] = "private, no-store"
            return response
        return RedirectResponse("/account/posts?message=修订已重新提交", status_code=303)

    @app.post('/discussions/{topic_id}/replies/{post_number}/revisions')
    async def resubmit_reply_form(request: Request, topic_id: int, post_number: int):
        payload = await _body(request)
        csrf = payload.pop('writeCsrf', '')
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, {'csrf': csrf}, '会话已变更，内容已保留；请核对当前账号后再次提交。')
                _run(conn, lambda: _resubmit_reply(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            response = _html(
                request,
                "revision_error.html",
                {"message": exc.message, "body": str(payload.get("sourceMarkdown", ""))},
                status=exc.status,
            )
            response.headers["Cache-Control"] = "private, no-store"
            return response
        return RedirectResponse("/account/posts?message=回复已重新提交", status_code=303)

    @app.get("/staff/topics")
    def staff_page(request: Request):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None or "staff" not in set(json.loads(user["roles"])):
                raise ApiError(403, "forbidden", "没有审核权限。")
            rows = conn.execute(
                "SELECT t.id, t.title, t.state, t.version, t.topic_kind, rc.kind AS research_contribution_kind, u.nickname, p.source_markdown, p.anonymous "
                "FROM topics t LEFT JOIN users u ON u.forum_user_id = t.author_id "
                "LEFT JOIN topic_research_contributions rc ON rc.topic_id = t.id "
                "LEFT JOIN posts p ON p.topic_id = t.id AND p.post_number = 1 "
                "AND p.state = 'pending' AND p.author_id = t.author_id "
                "WHERE t.state = 'pending' ORDER BY t.id"
            ).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                source = item.pop('source_markdown')
                item['body_html'] = render_blocks(parse_blocks(source)) if source and source.strip() else None
                item['attachments'] = [dict(image) for image in conn.execute(
                    "SELECT id, name, media_type FROM attachments WHERE topic_id = ? AND post_number = 1 AND state = 'published' ORDER BY id",
                    (item['id'],),
                )]
                items.append(item)
            withdrawn_topics = conn.execute("SELECT t.id,t.title FROM topics t JOIN communities c ON c.id=t.community_id "
                                            "WHERE t.state='withdrawn' AND t.visibility='public' AND c.visibility='public' ORDER BY t.id").fetchall()
        response = _html(request, "staff.html", {"items": items, "intent": _new_intent(), "csrf": user['csrf'], "correctionSupported": True,
                                                  "reviewDetailsSupported": True, "reviewIntegritySupported": True, 'withdrawnTopics': withdrawn_topics})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/staff/corrections')
    def staff_correction_page(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            items = _pending_corrections(conn)
            csrf = user['csrf']
        for item in items:
            item['bodyHtml'] = render_blocks(parse_blocks(item['sourceMarkdown']))
            item['intentId'] = _new_intent()
        response = _html(request, 'staff_corrections.html', {'items': items, 'csrf': csrf})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/staff/replies')
    def staff_pending_replies(request: Request, after: int = 0):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_current_staff(conn, user)
            if not 0 <= after <= 2**63 - 1:
                raise ApiError(422, 'invalid_field', '审核队列位置无效。')
            rows = conn.execute(
                'SELECT p.id,p.topic_id,p.post_number,p.source_markdown,p.version,p.created_at,p.anonymous,'
                'u.nickname,t.title,t.reply_locked_at FROM posts p JOIN users u ON u.forum_user_id=p.author_id '
                'JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id '
                "WHERE p.id>? AND p.post_number>1 AND p.state='pending' AND u.closed=0 "
                "AND t.state='published' AND t.visibility='public' AND c.visibility='public' ORDER BY p.id LIMIT 51",
                (after,),
            ).fetchall()
            items = []
            for row in rows[:50]:
                item = dict(row)
                item['attachments'] = [dict(a) for a in conn.execute(
                    "SELECT id,name,media_type FROM attachments WHERE topic_id=? AND post_number=? AND state='published' ORDER BY id",
                    (row['topic_id'], row['post_number']),
                ) if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', a['id'])]
                items.append(item)
        response = _html(request, 'staff_replies.html', {'items': items, 'csrf': user['csrf'],
                         'intent': _new_intent(), 'nextAfter': items[-1]['id'] if len(rows) > 50 else None})
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.get('/staff/replies/{topic_id}/{post_number}/attachments/{attachment_id}')
    def staff_pending_reply_attachment(request: Request, topic_id: int, post_number: int, attachment_id: str):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                item = _pending_reply_attachment(conn, user, topic_id, post_number, attachment_id, staff=True)
            headers['Content-Disposition'] = content_disposition(item['name'], item['media_type'])
            return Response(item['content'], media_type=item['media_type'], headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.post('/staff/replies/{topic_id}/{post_number}/approve')
    async def staff_approve_reply(request: Request, topic_id: int, post_number: int):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _approve_pending_reply(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/staff/replies', status_code=303)

    @app.post('/staff/replies/{topic_id}/{post_number}/return')
    async def staff_return_reply(request: Request, topic_id: int, post_number: int):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _return_pending_reply(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse('/staff/replies', status_code=303)

    @app.get('/staff/notices')
    def staff_notices_page(request: Request):
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            items = [dict(row) for row in conn.execute('SELECT * FROM site_notices ORDER BY id DESC')]
            for item in items:
                item['intent'] = _new_intent()
            response = _html(request, 'staff_notices.html', {'items': items, 'csrf': user['csrf'],
                             'intent': _new_intent()})
            response.headers['Cache-Control'] = 'private, no-store'
            return response

    @app.post('/staff/notices')
    async def staff_notice_create_form(request: Request):
        payload = await _body(request)
        user = None
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _create_site_notice(conn, user, payload))
        except ApiError as exc:
            if user is not None and exc.status in (409, 422):
                return _notice_form_error(request, exc, payload, user['csrf'])
            return _private_error(request, exc)
        return RedirectResponse('/staff/notices', status_code=303)

    @app.post('/staff/notices/{notice_id}/actions')
    async def staff_notice_change_form(notice_id: int, request: Request):
        payload = await _body(request)
        user = None
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _change_site_notice(conn, user, notice_id, payload))
        except ApiError as exc:
            if user is not None and exc.status in (409, 422) and payload.get('action') == 'save':
                return _notice_form_error(request, exc, payload, user['csrf'])
            return _private_error(request, exc)
        return RedirectResponse('/staff/notices', status_code=303)

    @app.get('/staff/discussions/{topic_id}')
    def staff_discussion_page(topic_id: int, request: Request, anonymousAfter: int = 0):
        if not 1 <= topic_id <= 2**63 - 1:
            raise ApiError(404, 'not_found', '这个讨论不存在。')
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            topic = conn.execute('SELECT t.id,t.title,t.state,t.version,t.author_id,t.reply_locked_at,t.exclude_from_hot,t.highlight,t.community_id,c.pinned_topic_ids FROM topics t '
                                 'JOIN communities c ON c.id=t.community_id '
                                 "WHERE t.id=? AND t.state IN ('published','withdrawn') AND t.visibility='public' AND c.visibility='public'", (topic_id,)).fetchone()
            if topic is None:
                raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')
            history = conn.execute('SELECT a.action,a.reason,a.created_at,u.nickname FROM topic_moderation_actions a '
                                   'LEFT JOIN users u ON u.forum_user_id=a.actor_id '
                                   'WHERE a.topic_id=? ORDER BY a.id DESC LIMIT 100', (topic_id,)).fetchall()
            feature = conn.execute('SELECT * FROM topic_features WHERE topic_id=?', (topic_id,)).fetchone()
            latest_withdrawal = conn.execute("SELECT action,version_after,subject_user_id,content_snapshot FROM topic_moderation_actions WHERE topic_id=? "
                                             "AND action IN ('withdraw_topic','restore_topic') ORDER BY id DESC LIMIT 1", (topic_id,)).fetchone()
            can_restore_topic = bool(topic['state'] == 'withdrawn' and latest_withdrawal and
                                     latest_withdrawal['action'] == 'withdraw_topic' and latest_withdrawal['version_after'] == topic['version']
                                     and latest_withdrawal['subject_user_id'] == topic['author_id'] and latest_withdrawal['content_snapshot'])
            withdrawn_floors = conn.execute("SELECT p.post_number,p.version,p.author_id,p.source_markdown,a.action,a.post_version_after,a.subject_user_id,a.content_snapshot "
                                            "FROM posts p LEFT JOIN floor_moderation_actions a ON a.id=(SELECT MAX(a2.id) "
                                            "FROM floor_moderation_actions a2 WHERE a2.topic_id=p.topic_id AND a2.post_number=p.post_number) "
                                            "WHERE p.topic_id=? AND p.post_number>1 AND p.state='withdrawn' ORDER BY p.post_number LIMIT 20", (topic_id,)).fetchall()
            opening = conn.execute('SELECT source_markdown FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone() if topic['state'] == 'withdrawn' else None
            hidden_attachments = {}
            for attachment in conn.execute("SELECT a.id,a.name,a.post_number FROM attachments a JOIN posts p "
                                           "ON p.topic_id=a.topic_id AND p.post_number=a.post_number "
                                           "WHERE a.topic_id=? AND a.state='published' AND p.state IN ('published','withdrawn') "
                                           "AND (p.state='withdrawn' OR (p.post_number=1 AND ?='withdrawn')) ORDER BY a.post_number,a.id", (topic_id, topic['state'])):
                if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', attachment['id']):
                    hidden_attachments.setdefault(attachment['post_number'], []).append(dict(attachment))
            floor_history = conn.execute('SELECT a.post_number,a.action,a.reason,a.created_at,u.nickname '
                                         'FROM floor_moderation_actions a LEFT JOIN users u ON u.forum_user_id=a.actor_id '
                                         'WHERE a.topic_id=? ORDER BY a.id DESC LIMIT 100', (topic_id,)).fetchall()
            # W8-04 站务追溯：匿名楼层在这里显示真实账号，公开页面只显示「匿名用户」。
            if not 0 <= anonymousAfter <= 2**63 - 1:
                raise ApiError(422, 'invalid_field', '匿名追溯列表位置无效。')
            anonymous_rows = conn.execute(
                'SELECT p.post_number,p.state,p.created_at,u.handle,u.nickname FROM posts p '
                'JOIN users u ON u.forum_user_id=p.author_id '
                'WHERE p.topic_id=? AND p.anonymous=1 AND p.post_number>? ORDER BY p.post_number LIMIT 201',
                (topic_id, anonymousAfter)).fetchall()
            anonymous_floors = anonymous_rows[:200]
            anonymous_next = anonymous_floors[-1]['post_number'] if len(anonymous_rows) > 200 else None
            try:
                pinned = topic_id in json.loads(topic['pinned_topic_ids'])
            except (ValueError, TypeError):
                raise ApiError(409, 'invalid_pins', '专题置顶数据不可用，请先核对数据。')
            destinations = conn.execute("SELECT id,name FROM communities WHERE visibility='public' AND id!=? ORDER BY group_name,name",
                                        (topic['community_id'],)).fetchall()
            response = _html(request, 'staff_discussion.html', {'topic': topic, 'pinned': pinned, 'history': history, 'feature': feature,
                             'canRestoreTopic': can_restore_topic, 'withdrawnFloors': withdrawn_floors, 'floorHistory': floor_history,
                             'anonymousFloors': anonymous_floors, 'anonymousAfter': anonymousAfter, 'anonymousNext': anonymous_next,
                             'withdrawnOpening': opening, 'hiddenAttachments': hidden_attachments,
                             'destinations': destinations, 'topicHighlights': TOPIC_HIGHLIGHTS,
                             'csrf': user['csrf'], 'intent': _new_intent()})
            response.headers['Cache-Control'] = 'private, no-store'
            return response

    @app.post('/staff/discussions/{topic_id}/actions')
    async def staff_discussion_action(topic_id: int, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _moderate_topic_action(conn, user, topic_id, payload))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f'/staff/discussions/{topic_id}', status_code=303)

    @app.post('/staff/discussions/{topic_id}/posts/{post_number}/actions')
    async def staff_floor_action(topic_id: int, post_number: int, request: Request):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _moderate_floor_action(conn, user, topic_id, post_number, payload))
        except ApiError as exc:
            return _private_error(request, exc)
        return RedirectResponse(f'/staff/discussions/{topic_id}', status_code=303)

    @app.get('/staff/discussions/{topic_id}/posts/{post_number}/attachments/{attachment_id}')
    def staff_withdrawn_attachment(topic_id: int, post_number: int, attachment_id: str, request: Request):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                if not (1 <= topic_id <= 2**63 - 1 and 1 <= post_number <= 2**63 - 1 and
                        re.fullmatch(r'[A-Za-z0-9_-]{1,80}', attachment_id)):
                    raise ApiError(404, 'not_found', '附件不存在或已不可用。')
                attachment = conn.execute("SELECT a.content,a.media_type,a.name FROM attachments a "
                    "JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number "
                    "JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id "
                    "WHERE a.id=? AND a.topic_id=? AND a.post_number=? AND a.state='published' "
                    "AND p.state IN ('published','withdrawn') AND t.state IN ('published','withdrawn') "
                    "AND t.visibility='public' AND c.visibility='public' AND (p.state='withdrawn' OR t.state='withdrawn')",
                    (attachment_id, topic_id, post_number)).fetchone()
                if attachment is None:
                    raise ApiError(404, 'not_found', '附件不存在或已不可用。')
            headers['Content-Disposition'] = content_disposition(attachment['name'], attachment['media_type'])
            return Response(attachment['content'], media_type=attachment['media_type'], headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.get('/staff/discussions/{topic_id}/retained-post')
    def staff_retained_post(topic_id: int, postNumber: int, request: Request):
        with _db(request) as conn:
            conn.execute('BEGIN')
            try:
                user = _require_user(conn, request)
                _require_role(user, 'staff')
                if not (1 <= topic_id <= 2**63 - 1 and 1 <= postNumber <= 2**63 - 1):
                    raise ApiError(404, 'not_found', '楼层不存在或已不可用。')
            except ApiError as exc:
                return _private_error(request, exc)
            row = conn.execute("SELECT t.id AS topic_id,t.title,t.state AS topic_state,t.version AS topic_version, "
                               "p.post_number,p.author_id,p.state AS post_state,p.version AS post_version,p.source_markdown "
                               "FROM topics t JOIN communities c ON c.id=t.community_id JOIN posts p ON p.topic_id=t.id "
                               "WHERE t.id=? AND p.post_number=? AND t.visibility='public' AND c.visibility='public' "
                               "AND t.state IN ('published','withdrawn') AND p.state IN ('published','withdrawn') "
                               "AND (t.state='withdrawn' OR p.state='withdrawn')", (topic_id, postNumber)).fetchone()
            if row is None:
                return _private_error(request, ApiError(404, 'not_found', '楼层不存在或已不可用。'))
            last = conn.execute('SELECT action,post_version_after,subject_user_id,content_snapshot FROM floor_moderation_actions '
                                'WHERE topic_id=? AND post_number=? ORDER BY id DESC LIMIT 1', (topic_id, postNumber)).fetchone()
            can_restore = bool(row['topic_state'] == 'published' and row['post_state'] == 'withdrawn' and last and
                               last['action'] == 'withdraw' and last['post_version_after'] == row['post_version'] and
                               last['subject_user_id'] == row['author_id'] and last['content_snapshot'])
            attachments = [dict(item) for item in conn.execute(
                "SELECT id,name FROM attachments WHERE topic_id=? AND post_number=? AND state='published' ORDER BY id",
                (topic_id, postNumber)) if re.fullmatch(r'[A-Za-z0-9_-]{1,80}', item['id'])]
            response = _html(request, 'staff_retained_post.html', {'post': row, 'attachments': attachments,
                             'canRestore': can_restore, 'csrf': user['csrf'], 'intent': _new_intent()})
            response.headers['Cache-Control'] = 'private, no-store'
            return response

    @app.post('/staff/corrections/{correction_id}/decision')
    async def staff_correction_form(correction_id: int, request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            try:
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _review_correction(conn, user, correction_id, payload))
            except ApiError as exc:
                return _private_error(request, exc)
        return RedirectResponse('/staff/corrections', status_code=303)

    @app.get('/staff/topics/{topic_id}/attachments/{attachment_id}')
    def staff_topic_attachment(request: Request, topic_id: int, attachment_id: str):
        headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
                   'Content-Security-Policy': 'sandbox', 'Cross-Origin-Resource-Policy': 'same-origin'}
        try:
            with _db(request) as conn:
                conn.execute('BEGIN')
                user = _require_user(conn, request)
                attachment = _pending_topic_attachment(conn, user, topic_id, attachment_id, staff=True)
            headers['Content-Disposition'] = content_disposition(attachment['name'], attachment['media_type'])
            return Response(attachment['content'], media_type=attachment['media_type'], headers=headers)
        except ApiError as exc:
            return JSONResponse(exc.body(), status_code=exc.status, headers=headers)

    @app.post("/staff/topics/{topic_id}/decision")
    async def staff_form(request: Request, topic_id: int):
        payload = await _body(request)
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _require_role(user, "staff")
                _check_staff_csrf(user, payload)
                payload.pop('csrf', None)
                _run(conn, lambda: _review_topic(conn, user, topic_id, payload))
        except ApiError as exc:
            response = _html(request, "staff.html", {"message": exc.message, "items": [], "intent": _new_intent(),
                                                       "reviewDetailsSupported": True, "reviewIntegritySupported": True}, status=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return RedirectResponse("/staff/topics", status_code=303)

    @app.get("/staff/moderation")
    def moderation_page(request: Request):
        return _moderation_page(request)

    @app.post("/staff/reports/{report_id}/decision")
    async def moderation_report_form(request: Request, report_id: str):
        form = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            try:
                _check_staff_csrf(user, form)
            except ApiError as exc:
                return _private_error(request, exc)
            try:
                expected = _form_integer(form.get("expectedVersion"), "版本")
                points = _form_integer(form.get("pointsDelta"), "分值") if form.get("action") == "uphold" else 0
                payload = {"reportId": report_id, "action": form.get("action"), "pointsDelta": points,
                           "reason": form.get("reason", ""), "expectedVersion": expected, "intentId": form.get("intentId", "")}
                if form.get("restrictionKind"):
                    payload["restrictionKind"] = form["restrictionKind"]
                if form.get("expiresAt"):
                    payload["expiresAt"] = form["expiresAt"]
                _run(conn, lambda: _decide(conn, user, payload))
            except ApiError as exc:
                return _moderation_page(request, message=exc.message, status=exc.status,
                                        draft={**form, "kind": "report", "id": report_id})
        return RedirectResponse("/staff/moderation", status_code=303)

    @app.post("/staff/appeals/{appeal_id}/decision")
    async def moderation_appeal_form(request: Request, appeal_id: str):
        form = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, "staff")
            try:
                _check_staff_csrf(user, form)
            except ApiError as exc:
                return _private_error(request, exc)
            try:
                expected = _form_integer(form.get("expectedVersion"), "版本")
                payload = {"outcome": form.get("outcome"), "reason": form.get("reason", ""),
                           "expectedVersion": expected, "intentId": form.get("intentId", "")}
                if form.get("outcome") == "adjust":
                    payload["adjustedPointsDelta"] = _form_integer(form.get("adjustedPointsDelta"), "调整后分值")
                _run(conn, lambda: _review_appeal(conn, user, appeal_id, payload))
            except ApiError as exc:
                return _moderation_page(request, message=exc.message, status=exc.status,
                                        draft={**form, "kind": "appeal", "id": appeal_id})
        return RedirectResponse("/staff/moderation", status_code=303)


async def _read_avatar_remove(request: Request) -> dict[str, str]:
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/x-www-form-urlencoded':
        raise ApiError(422, 'invalid_field', '头像表单无效，请重新打开后再试。')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise ApiError(413, 'request_too_large', '头像表单过大。')
        body.extend(chunk)
    try:
        items = parse_qsl(body.decode('utf-8'), keep_blank_values=True, strict_parsing=True,
                          max_num_fields=2, encoding='utf-8', errors='strict')
    except (UnicodeDecodeError, ValueError):
        raise ApiError(422, 'invalid_field', '头像表单无效，请重新打开后再试。') from None
    if len(items) != 2 or {key for key, _ in items} != {'avatarCsrf', 'expectedVersion'}:
        raise ApiError(422, 'invalid_field', '头像表单无效，请重新打开后再试。')
    return dict(items)


async def _read_avatar_upload(request: Request) -> tuple[dict[str, str], bytes]:
    if not request.headers.get('content-type', '').lower().startswith('multipart/form-data;'):
        raise ApiError(422, 'invalid_field', '请选择 PNG 头像。')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD_BYTES + 65536:
            raise ApiError(413, 'image_too_large', '头像图片不能超过 2 MB。')
        body.extend(chunk)

    async def bounded_body():
        yield bytes(body)

    try:
        form = await MultiPartParser(request.headers, bounded_body(), max_files=1, max_fields=5,
                                     max_part_size=4096).parse()
    except (MultiPartException, ValueError):
        raise ApiError(422, 'invalid_field', '头像表单无效，请重新选择图片。') from None
    try:
        keys = ['avatarCsrf', 'expectedVersion', 'cropX', 'cropY', 'zoom', 'avatar']
        items = form.multi_items()
        if len(items) != len(keys) or set(form.keys()) != set(keys):
            raise ApiError(422, 'invalid_field', '头像表单无效，请重新选择图片。')
        values = {key: form[key] for key in keys if key != 'avatar'}
        file = form['avatar']
        if not all(isinstance(value, str) for value in values.values()) or not isinstance(file, UploadFile):
            raise ApiError(422, 'invalid_field', '头像表单无效，请重新选择图片。')
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise ApiError(413, 'image_too_large', '头像图片不能超过 2 MB。')
        return values, raw
    finally:
        await form.close()


def _check_staff_csrf(user, form: dict, message: str = "页面已失效，请重新打开后再试。") -> None:
    supplied = str(form.get("csrf", "")).encode("utf-8", errors="replace")
    if not secrets.compare_digest(supplied, user["csrf"].encode("utf-8")):
        raise ApiError(403, "forbidden", message)


def _private_error(request: Request, exc: ApiError):
    response = _html(request, "error.html", {"message": exc.message, "error_status": exc.status}, status=exc.status)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _form_integer(value, name: str) -> int:
    text = str(value).strip()
    if not re.fullmatch(r"-?[0-9]+", text):
        raise ApiError(422, "invalid_field", f"{name}必须是整数。")
    try:
        number = int(text)
    except (TypeError, ValueError):
        raise ApiError(422, "invalid_field", f"{name}必须是整数。") from None
    if not -(2**63) <= number < 2**63:
        raise ApiError(422, "invalid_field", f"{name}超出范围。")
    return number


def _moderation_page(request: Request, *, message: str = "", status: int = 200, draft: dict | None = None):
    with _db(request) as conn:
        user = _require_user(conn, request)
        _require_role(user, "staff")
        reports = [dict(row) for row in conn.execute(
            """
            SELECT r.id, r.topic_id, r.post_number, r.rule_code, r.note, r.version, r.created_at,
                   reporter.handle AS reporter, subject.handle AS subject, t.title AS topic_title,
                   p.state AS post_state, t.state AS topic_state, t.visibility AS topic_visibility
            FROM reports r
            LEFT JOIN users reporter ON reporter.forum_user_id = r.reporter_id
            LEFT JOIN posts p ON p.topic_id = r.topic_id AND p.post_number = r.post_number
            LEFT JOIN users subject ON subject.forum_user_id = p.author_id
            LEFT JOIN topics t ON t.id = r.topic_id
            WHERE r.state = 'open' ORDER BY r.created_at, r.id
            """
        )]
        appeals = [dict(row) for row in conn.execute(
            """
            SELECT a.id, a.reason AS appeal_reason, a.version, a.created_at, d.actor_id,
                   d.reason AS decision_reason, d.points_delta, d.rule_code,
                   actor.handle AS actor, subject.handle AS subject, r.topic_id, r.post_number
            FROM appeals a JOIN decisions d ON d.id = a.decision_id
            LEFT JOIN users actor ON actor.forum_user_id = d.actor_id
            LEFT JOIN users subject ON subject.forum_user_id = a.appellant_id
            LEFT JOIN reports r ON r.id = d.report_id
            WHERE a.state = 'open' ORDER BY a.created_at, a.id
            """
        )]
        for row in reports + appeals:
            row["intent"] = _new_intent()
        csrf, staff_id = user["csrf"], user["forum_user_id"]
    response = _html(request, "moderation.html", {"reports": reports, "appeals": appeals,
                     "csrf": csrf, "staffId": staff_id, "message": message, "draft": draft or {}}, status=status)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _run(conn: sqlite3.Connection, work):
    conn.execute("BEGIN IMMEDIATE")
    try:
        value = work()
    except Exception:
        conn.rollback()
        raise
    conn.commit()
    return value


def _register(conn: sqlite3.Connection, payload: dict) -> dict:
    email = str(payload.get("email", "")).strip().lower()
    handle = str(payload.get("handle", "")).strip().lower()
    password = str(payload.get("password", ""))
    nickname = str(payload.get("nickname", "")).strip()
    if not email.endswith(ALLOWED_DOMAINS) or not HANDLE.match(handle) or len(password) < 8 or not nickname:
        raise ApiError(422, "invalid_field", "请检查邮箱、用户名、昵称和密码。", {"form": "邮箱需使用 campus.example 或 outside.example。"})
    from site_app.anonymity import reserved_author_filter
    if reserved_author_filter(handle):
        # W8-04：匿名标识是全站保留名，注册时挡住，避免冒用「匿名用户」身份。
        raise ApiError(422, "invalid_field", "这个邮箱或用户名不能使用。", {"form": "请换一个邮箱或用户名。"})
    taken = conn.execute(
        "SELECT 1 FROM users WHERE email = ? OR handle = ?",
        (email, handle),
    ).fetchone()
    if taken:
        raise ApiError(422, "invalid_field", "这个邮箱或用户名不能使用。", {"form": "请换一个邮箱或用户名。"})
    user_id = "user-" + secrets.token_hex(4)
    campus = email.endswith("@campus.example")
    conn.execute(
        """
        INSERT INTO users (
          forum_user_id, handle, email, password_hash, nickname, bio, research_areas,
          campus_eligible, campus_badge_visible, email_verified, roles, trust_base, private_note
        ) VALUES (?, ?, ?, ?, ?, '', '[]', ?, 0, 0, '["member"]', 10, NULL)
        """,
        (user_id, handle, email, hash_password(password, user_id), nickname, 1 if campus else 0),
    )
    _issue_token(conn, user_id, "verify")
    return {"ok": True, "handle": handle, "emailVerified": False}


def _verify(conn: sqlite3.Connection, payload: dict) -> dict:
    token = str(payload.get("token", ""))
    row = conn.execute(
        "SELECT t.* FROM email_tokens t JOIN users u ON u.forum_user_id=t.forum_user_id "
        "WHERE t.token = ? AND t.purpose = 'verify' AND u.closed=0",
        (token,),
    ).fetchone()
    if row is None or row["consumed"] or row["expires_at"] < _now():
        raise ApiError(400, "invalid_token", "这个验证链接无效或已过期。")
    conn.execute("UPDATE email_tokens SET consumed = 1 WHERE token = ?", (token,))
    conn.execute("UPDATE users SET email_verified = 1 WHERE forum_user_id = ?", (row["forum_user_id"],))
    return {"ok": True, "emailVerified": True}


def _recovery_config(settings) -> pilot_mail.CampusMail:
    if settings.env != "staging" or settings.demo_fixtures:
        raise ApiError(503, "recovery_unavailable", "自助密码恢复暂未开放，请通过社区已公布的站务渠道核实账号。")
    try:
        return pilot_mail.CampusMail.from_settings(settings)
    except ApiError as exc:
        if exc.code != "registration_unavailable":
            raise
        raise ApiError(503, "recovery_unavailable", "自助密码恢复暂未开放，请通过社区已公布的站务渠道核实账号。") from None


def _recovery_available(settings) -> bool:
    try:
        _recovery_config(settings)
    except ApiError as exc:
        if exc.code != "recovery_unavailable":
            raise
        return False
    return True


async def _recovery_body(request: Request) -> dict:
    try:
        return await _body(request)
    except (ValueError, RecursionError):
        raise ApiError(422, "invalid_field", "请求格式无效。") from None


def _recovery_html(request: Request, context: dict, status: int = 200):
    response = _html(request, "recovery.html", context, status=status)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _campus_request_recovery(request: Request, payload: dict) -> tuple[dict, BackgroundTasks]:
    settings = request.app.state.settings
    config = _recovery_config(settings)
    with _db(request) as conn:
        pilot_mail.limit_attempt(conn, settings, config.email(payload.get("email")), "recovery-mail")
        email, code = pilot_mail.request_recovery(conn, config, payload)
    # Schedule only after commit and close. In-process delivery is not durable across shutdown.
    background = BackgroundTasks()
    if code is not None:
        background.add_task(_deliver_recovery, config, email, code)
    return ({"ok": True, "message": "如果该邮箱对应可恢复账号，恢复代码将发送到邮箱。代码 15 分钟内有效；未收到请至少等待一分钟后重试。"},
            background)


def _deliver_recovery(config: pilot_mail.CampusMail, email: str, code: str) -> None:
    try:
        config.send_recovery(email, code)
    except Exception as exc:
        # Response is already sent; never expose delivery details or propagate a traceback.
        logging.getLogger(__name__).warning("recovery mail delivery error: %s", type(exc).__name__)


def _campus_reset_password(request: Request, payload: dict) -> dict:
    settings = request.app.state.settings
    config = _recovery_config(settings)
    with _db(request) as conn:
        pilot_mail.limit_attempt(conn, settings, config.email(payload.get("email")), "recovery-reset")
        result = pilot_mail.reset_password(conn, config, payload)
    return result


def _campus_register(request: Request, payload: dict) -> dict:
    settings = request.app.state.settings
    config = pilot_mail.CampusMail.from_settings(settings)
    with _db(request) as conn:
        pilot_mail.limit_attempt(conn, settings, config.email(payload.get("email")), "mail")
        email, code = pilot_mail.enroll(conn, config, payload)
    if code is not None:
        config.send(email, code)
    return {"ok": True, "emailVerified": False}


def _campus_resend(request: Request, payload: dict) -> dict:
    settings = request.app.state.settings
    config = pilot_mail.CampusMail.from_settings(settings)
    with _db(request) as conn:
        pilot_mail.limit_attempt(conn, settings, config.email(payload.get("email")), "mail")
        email, code = pilot_mail.resend(conn, config, payload)
    if code is not None:
        config.send(email, code)
    return {"ok": True}


def _campus_verify(request: Request, payload: dict) -> dict:
    settings = request.app.state.settings
    config = pilot_mail.CampusMail.from_settings(settings)
    with _db(request) as conn:
        pilot_mail.limit_attempt(conn, settings, config.email(payload.get("email")), "verify")
        enabled = getattr(request.app.state, 'welcome_wakeup', None) is not None
        return pilot_mail.verify(conn, config, payload, welcome=enabled)


def _authenticate(request: Request, payload: dict) -> dict:
    with _db(request) as conn:
        settings = request.app.state.settings
        campus = settings.env == "staging"
        if campus:
            pilot_mail.limit_attempt(conn, settings, payload.get("email"), "login")
        return _login(conn, payload, campus=campus)


def _login(conn: sqlite3.Connection, payload: dict, *, campus=False) -> dict:
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or len(password) > 256 or not _password_ok(password, user["password_hash"]):
        raise ApiError(401, "unauthenticated", "邮箱或密码不正确。")
    if user["closed"]:
        raise ApiError(403, "account_closed", "这个社区账号已经注销，网页、小程序和 App 都不能再登录。")
    if campus and not user["email_verified"]:
        raise ApiError(403, "email_unverified", "请先验证邮箱。")
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(16)
    expires = (datetime.now(timezone.utc) + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    # Password verification runs before any write lock. Recheck its input at session creation.
    inserted = conn.execute(
        """INSERT INTO sessions (token, forum_user_id, generation, csrf, expires_at)
           SELECT ?, forum_user_id, 1, ?, ? FROM users
           WHERE forum_user_id=? AND password_hash=? AND closed=0""",
        (token, csrf, expires, user["forum_user_id"], user["password_hash"]),
    )
    if inserted.rowcount != 1:
        raise ApiError(401, "unauthenticated", "账号状态已变化，请重新登录。")
    current = conn.execute("SELECT * FROM users WHERE forum_user_id=?", (user["forum_user_id"],)).fetchone()
    if campus:
        pilot_mail.audit(conn, current["forum_user_id"], "login_success")
    return {"token": token, "csrf": csrf, "user": _public_self(current)}


def _update_profile(conn, user, payload: dict) -> dict:
    nickname = str(payload.get("nickname", user["nickname"])).strip()
    bio = str(payload.get("bio", user["bio"])).strip()
    areas = payload.get("researchAreas", json.loads(user["research_areas"]))
    if not nickname or not isinstance(areas, list):
        raise ApiError(422, "invalid_field", "昵称不能为空。", {"nickname": "请填写昵称。"})
    badge = bool(payload.get("campusBadgeVisible", False)) and bool(user["campus_eligible"])
    conn.execute(
        """
        UPDATE users SET nickname = ?, bio = ?, research_areas = ?, campus_badge_visible = ?
        WHERE forum_user_id = ?
        """,
        (nickname, bio, json.dumps(areas, ensure_ascii=False), 1 if badge else 0, user["forum_user_id"]),
    )
    return {"ok": True, "nickname": nickname, "campusBadge": badge}


def _form_attachment_ids(value: str, old_id: str) -> list[str]:
    try:
        items = json.loads(value)
    except (ValueError, RecursionError):
        raise ApiError(422, 'invalid_field', '附件列表无效。') from None
    if not isinstance(items, list) or len(items) > 10 or any(not isinstance(item, dict) or not isinstance(item.get('id'), str) for item in items):
        raise ApiError(422, 'invalid_field', '附件列表无效。')
    return ([old_id] if old_id else []) + [item['id'] for item in items]


def _require_image_uploader(conn, request: Request):
    user = _require_user(conn, request)
    if not request.headers.get("authorization", "").lower().startswith("bearer "):
        _check_staff_csrf(user, {"csrf": request.headers.get("x-csrf-token")})
    _require_verified(user)
    _require_posting_allowed(conn, user)
    return user


def _stage_image(conn, user, intent: str, digest: str, content: bytes) -> dict:
    owner = user["forum_user_id"]
    now = _now()
    previous = conn.execute("SELECT * FROM attachment_uploads WHERE actor_id = ? AND intent_id = ?",
                            (owner, intent)).fetchone()
    if previous is not None:
        if previous["body_hash"] != digest:
            raise ApiError(409, "intent_conflict", "同一图片请求标识对应了不同图片。")
        if previous["consumed_topic"] is None and previous["expires_at"] <= now:
            raise ApiError(409, "upload_expired", "图片已过期，请重新选择。")
        return {"attachmentId": previous["id"], "expiresAt": previous["expires_at"]}
    conn.execute("DELETE FROM attachment_uploads WHERE actor_id = ? AND consumed_topic IS NULL AND expires_at <= ?",
                 (owner, now))
    count = conn.execute("SELECT COUNT(*) FROM attachment_uploads WHERE actor_id = ? AND consumed_topic IS NULL",
                         (owner,)).fetchone()[0]
    if count >= 5:
        raise ApiError(429, "upload_limit", "未使用的图片过多，请移除后再试。")
    attachment_id = "img-" + secrets.token_hex(16)
    expires = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute("INSERT INTO attachment_uploads (id, actor_id, intent_id, body_hash, content, created_at, expires_at) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)", (attachment_id, owner, intent, digest, content, now, expires))
    return {"attachmentId": attachment_id, "expiresAt": expires}


def _stage_file(conn, user, intent: str, digest: str, name: str, media_type: str, content: bytes) -> dict:
    owner = user['forum_user_id']
    now = _now()
    previous = conn.execute('SELECT * FROM attachment_uploads WHERE actor_id=? AND intent_id=?', (owner, intent)).fetchone()
    if previous is not None:
        if previous['body_hash'] != digest or previous['name'] != name or previous['media_type'] != media_type:
            raise ApiError(409, 'intent_conflict', '同一附件请求标识对应了不同文件。')
        if previous['consumed_topic'] is None and previous['expires_at'] <= now:
            raise ApiError(409, 'upload_expired', '附件已过期，请重新选择。')
        return {'attachmentId': previous['id'], 'expiresAt': previous['expires_at'], 'name': name, 'mediaType': media_type}
    conn.execute('DELETE FROM attachment_uploads WHERE actor_id=? AND consumed_topic IS NULL AND expires_at<=?', (owner, now))
    count = conn.execute('SELECT COUNT(*) FROM attachment_uploads WHERE actor_id=? AND consumed_topic IS NULL', (owner,)).fetchone()[0]
    if count >= 10:
        raise ApiError(429, 'upload_limit', '未使用的附件过多，请移除后再试。')
    attachment_id = 'file-' + secrets.token_hex(16)
    expires = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
    conn.execute('INSERT INTO attachment_uploads (id,actor_id,intent_id,body_hash,content,name,media_type,created_at,expires_at) '
                 'VALUES (?,?,?,?,?,?,?,?,?)', (attachment_id, owner, intent, digest, content, name, media_type, now, expires))
    return {'attachmentId': attachment_id, 'expiresAt': expires, 'name': name, 'mediaType': media_type}


def _discard_staged_image(conn, user, attachment_id: str) -> dict:
    row = conn.execute("SELECT consumed_topic FROM attachment_uploads WHERE id = ? AND actor_id = ?",
                       (attachment_id, user["forum_user_id"])).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "没有这张待发表图片。")
    if row["consumed_topic"] is not None:
        raise ApiError(409, "already_attached", "图片已经用于发表，不能从这里移除。")
    conn.execute("DELETE FROM attachment_uploads WHERE id = ? AND actor_id = ?", (attachment_id, user["forum_user_id"]))
    return {"removed": True}


def _pending_images(conn, user, payload: dict) -> list:
    ids = payload.get("attachmentIds", [])
    if not isinstance(ids, list) or len(ids) > 10 or not all(isinstance(item, str) and re.fullmatch(r"(?:img|file)-[0-9a-f]{32}", item) for item in ids) or len(set(ids)) != len(ids):
        raise ApiError(422, "invalid_field", "附件列表无效，最多选择十个不同的文件。")
    rows = []
    for attachment_id in ids:
        row = conn.execute("SELECT * FROM attachment_uploads WHERE id = ? AND actor_id = ?",
                           (attachment_id, user["forum_user_id"])).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "待发表图片不存在。")
        if row["consumed_topic"] is not None or row["expires_at"] <= _now() or row["content"] is None:
            raise ApiError(409, "upload_unavailable", "图片已使用或过期，请重新选择。")
        rows.append(row)
    return rows


def _bind_images(conn, rows: list, topic_id: int, post_number: int) -> None:
    for row in rows:
        conn.execute("INSERT INTO attachments (id, topic_id, post_number, name, media_type, content, state) "
                     "VALUES (?, ?, ?, ?, ?, ?, 'published')",
                     (row["id"], topic_id, post_number, row['name'] or "图片-" + row["id"][-8:] + ".png", row['media_type'], row["content"]))
        conn.execute("UPDATE attachment_uploads SET consumed_topic = ?, consumed_post = ?, content = NULL WHERE id = ?",
                     (topic_id, post_number, row["id"]))


def _create_topic(conn, user, payload: dict, *, allow_problem_refs: bool = True) -> dict:
    if payload.get('problemUid') and not allow_problem_refs:
        raise ApiError(422, "invalid_field", "没有这个公开问题。", {"problemUid": "问题编号不存在。"})
    stored = _replay(conn, user["forum_user_id"], "create-topic", payload)
    if stored:
        return stored
    _require_verified(user)
    _require_posting_allowed(conn, user)
    community_key = payload.get("communityId") or payload.get("communitySlug")
    community = conn.execute(
        "SELECT * FROM communities WHERE (slug = ? OR id = ?) AND visibility = 'public'",
        (community_key, community_key),
    ).fetchone()
    title = str(payload.get("title", "")).strip()
    markdown = str(payload.get("sourceMarkdown", ""))
    if community is None or not title or not markdown.strip():
        raise ApiError(422, "invalid_field", "专题、标题和正文都要填写。", {"form": "请补全专题、标题和正文。"})
    topic_kind = payload.get("topicKind")
    if topic_kind is not None and (not isinstance(topic_kind, str) or topic_kind not in {"discussion", "proof_attempt", "new_question"}):
        raise ApiError(422, "invalid_field", "主题类型无效。", {"topicKind": "请选择有效的主题类型。"})
    from site_app.research_contributions import RESEARCH_CONTRIBUTIONS
    contribution_kind = payload.get('researchContributionKind')
    if contribution_kind is not None and (not isinstance(contribution_kind, str) or contribution_kind not in RESEARCH_CONTRIBUTIONS):
        raise ApiError(422, 'invalid_field', '研究贡献类型无效。', {'researchContributionKind': '请选择有效的研究贡献类型。'})
    problem_uid = payload.get("problemUid")
    if problem_uid:
        from site_app.trial_editions import current, installed

        found = conn.execute("SELECT 1 FROM problems WHERE problem_uid = ?", (problem_uid,)).fetchone()
        if found is None or (installed(conn) and current(conn, problem_uid) is None):
            raise ApiError(422, "invalid_field", "没有这个公开问题。", {"problemUid": "问题编号不存在。"})
    from site_app.anonymity import parse_flag
    anonymous = parse_flag(payload)
    images = _pending_images(conn, user, payload)
    state = "pending" if community["topic_premod"] else "published"
    topic_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM topics").fetchone()[0]
    post_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM posts").fetchone()[0]
    stamp = _activity_stamp(conn) if state == "published" else None
    conn.execute(
        """
        INSERT INTO topics (
          id, community_id, title, author_id, state, visibility, published_at,
          last_public_activity_at, views, views_known, reply_count, like_count, version, intent_id, topic_kind
        ) VALUES (?, ?, ?, ?, ?, 'public', ?, ?, 0, 1, 0, 0, 1, ?, ?)
        """,
        (topic_id, community["id"], title, user["forum_user_id"], state, stamp, stamp, payload["intentId"], topic_kind),
    )
    conn.execute(
        """
        INSERT INTO posts (
          id, topic_id, post_number, author_id, source_markdown, state, created_at, version, intent_id, anonymous
        ) VALUES (?, ?, 1, ?, ?, ?, ?, 1, ?, ?)
        """,
        (post_id, topic_id, user["forum_user_id"], markdown, state, _activity_stamp(conn), payload["intentId"], anonymous),
    )
    _bind_images(conn, images, topic_id, 1)
    if contribution_kind is not None:
        conn.execute('INSERT INTO topic_research_contributions (topic_id, kind) VALUES (?, ?)', (topic_id, contribution_kind))
    if problem_uid:
        conn.execute(
            "INSERT INTO topic_problems (problem_uid, topic_id, post_number) VALUES (?, ?, 1)",
            (problem_uid, topic_id),
        )
    if state == "published":
        reindex_topic(conn, topic_id)
        from site_app.publication_notifications import emit_post_publication_notifications
        emit_post_publication_notifications(conn, post_id)
    body = {"topicId": topic_id, "postNumber": 1, "state": state, "version": 1, "submissionId": f"topic-{topic_id}"}
    if anonymous:
        # W8-04：把匿名写进幂等回执，重放时回执与首次一致。
        body["anonymous"] = True
    if topic_kind is not None:
        body["topicKind"] = topic_kind
    if contribution_kind is not None:
        body['researchContributionKind'] = contribution_kind
    _remember(conn, user["forum_user_id"], "create-topic", payload, body)
    return body


def _reply(conn, user, topic_id: int, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "reply", payload, target=("topicId", topic_id))
    if stored:
        return stored
    _require_verified(user)
    _require_posting_allowed(conn, user)
    topic = conn.execute(
        """
        SELECT t.*, c.reply_premod FROM topics t
        JOIN communities c ON c.id = t.community_id
        WHERE t.id = ? AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
        """,
        (topic_id,),
    ).fetchone()
    markdown = str(payload.get("sourceMarkdown", ""))
    if topic is None or not markdown.strip():
        raise ApiError(404, "not_found", "这个讨论已经不能回复。")
    if topic['reply_locked_at'] is not None:
        raise ApiError(409, 'topic_locked', '该主题已锁定，暂不能回复。')
    quote = payload.get("quoteRef") or {}
    quote_topic = quote.get("topicId")
    quote_number = quote.get("postNumber")
    excerpt = None
    quote_source_version = None
    if quote_topic or quote_number:
        if _public_topic(conn, quote_topic) is None:
            raise ApiError(404, "not_found", "要引用的楼层已经不能使用。")
        target = conn.execute(
            "SELECT source_markdown, state, version, author_id FROM posts WHERE topic_id = ? AND post_number = ?",
            (quote_topic, quote_number),
        ).fetchone()
        if target is None or target["state"] != "published":
            raise ApiError(404, "not_found", "要引用的楼层已经不能使用。")
        reveal = visibility_policy(conn, user, quote_topic, target['author_id'])
        parts = visible_quote_segments(conn, target['source_markdown'], reveal, quote_topic, quote_number)
        excerpt = str(quote.get('excerpt') or next((part[:80] for part in parts if part.strip()), ''))
        if excerpt and not any(excerpt in part for part in parts):
            raise ApiError(422, "invalid_field", "引用片段不在原楼中。", {"excerpt": "请重新选择原文。"})
        quote_source_version = target["version"]
    from site_app.anonymity import parse_flag
    anonymous = parse_flag(payload)
    images = _pending_images(conn, user, payload)
    state = "pending" if topic["reply_premod"] else "published"
    stamp = _activity_stamp(conn)
    number = conn.execute(
        "SELECT COALESCE(MAX(post_number), 0) + 1 FROM posts WHERE topic_id = ?",
        (topic_id,),
    ).fetchone()[0]
    post_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM posts").fetchone()[0]
    conn.execute(
        """
        INSERT INTO posts (
          id, topic_id, post_number, author_id, source_markdown, state, created_at,
          quote_topic_id, quote_post_number, quote_excerpt, quote_source_version, version, intent_id, anonymous
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            post_id,
            topic_id,
            number,
            user["forum_user_id"],
            markdown,
            state,
            stamp,
            quote_topic,
            quote_number,
            excerpt,
            quote_source_version,
            payload["intentId"],
            anonymous,
        ),
    )
    _bind_images(conn, images, topic_id, number)
    if state == "published":
        conn.execute(
            """
            UPDATE topics
            SET reply_count = reply_count + 1, last_public_activity_at = ?, version = version + 1
            WHERE id = ?
            """,
            (stamp, topic_id),
        )
    from site_app.publication_notifications import emit_post_publication_notifications
    emit_post_publication_notifications(conn, post_id)
    body = {
        "topicId": topic_id,
        "postNumber": number,
        "postId": post_id,
        "state": state,
        "version": 1,
        "submissionId": f"post-{post_id}",
    }
    if anonymous:
        body["anonymous"] = True
    _remember(conn, user["forum_user_id"], "reply", payload, body)
    return body


def _correct_post(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    stored = _replay(conn, user['forum_user_id'], 'correct-post', payload, target=('topicId', topic_id))
    if stored:
        if stored['postNumber'] != post_number:
            raise ApiError(409, 'intent_conflict', '同一请求标识对应了不同楼层。')
        return stored
    _require_verified(user)
    _require_posting_allowed(conn, user)
    if not (1 <= topic_id <= 2**63 - 1 and 1 <= post_number <= 2**63 - 1):
        raise ApiError(404, 'not_found', '没有可以更正的楼层。')
    topic = _public_topic(conn, topic_id)
    post = conn.execute("SELECT * FROM posts WHERE topic_id=? AND post_number=? AND state='published'", (topic_id, post_number)).fetchone()
    if topic is None or post is None or post['author_id'] != user['forum_user_id']:
        raise ApiError(404, 'not_found', '没有可以更正的楼层。')
    text, reason, expected = payload.get('sourceMarkdown'), payload.get('reason'), payload.get('expectedVersion')
    if not isinstance(text, str) or not text.strip() or len(text) > 50000 or not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ApiError(422, 'invalid_field', '请填写更正正文和理由。')
    try:
        text.encode('utf-8')
        reason.encode('utf-8')
    except UnicodeEncodeError:
        raise ApiError(422, 'invalid_field', '正文或理由包含无效字符。')
    if isinstance(expected, bool) or not isinstance(expected, int) or expected != post['version']:
        raise ApiError(409, 'version_conflict', '原楼已经有新版本，请刷新后核对。')
    if conn.execute("SELECT 1 FROM post_corrections WHERE post_id=? AND state='pending'", (post['id'],)).fetchone():
        raise ApiError(409, 'correction_pending', '这一楼已有待审核的更正。')
    if text == post['source_markdown']:
        raise ApiError(422, 'invalid_field', '更正正文与原文相同。')
    community = conn.execute('SELECT topic_premod, reply_premod FROM communities WHERE id=?', (topic['community_id'],)).fetchone()
    premod = community['topic_premod'] if post_number == 1 else community['reply_premod']
    created = _now()
    row = conn.execute("INSERT INTO post_corrections (post_id,author_id,source_markdown,reason,expected_version,state,created_at) VALUES (?,?,?,?,?,'pending',?)",
                       (post['id'], user['forum_user_id'], text, reason.strip(), expected, created))
    correction_id = row.lastrowid
    if not premod:
        _publish_correction(conn, correction_id, post, reviewer_id=None)
    body = {'correctionId': correction_id, 'topicId': topic_id, 'postNumber': post_number,
            'state': 'pending' if premod else 'published', 'version': expected if premod else expected + 1}
    _remember(conn, user['forum_user_id'], 'correct-post', payload, body)
    return body


def _publish_correction(conn, correction_id: int, post, reviewer_id: str | None, review_reason: str | None = None) -> None:
    correction = conn.execute("SELECT * FROM post_corrections WHERE id=? AND state='pending'", (correction_id,)).fetchone()
    if correction is None or post['state'] != 'published' or post['version'] != correction['expected_version'] or post['author_id'] != correction['author_id'] or _public_topic(conn, post['topic_id']) is None:
        raise ApiError(409, 'version_conflict', '原楼不可用或已有新版本，请重新核对。')
    affected = set()
    for event in conn.execute("SELECT e.problem_uid,e.source_href FROM events e JOIN problems p ON p.problem_uid=e.problem_uid "
                              "WHERE e.is_public=1 AND e.source_href LIKE '/discussions/%'"):
        floor = _discussion_source_floor(conn, event['source_href'])
        if floor and floor[:2] == (post['topic_id'], post['post_number']):
            affected.add(event['problem_uid'])
    previously_verified = {uid for uid in affected if derived_overall(conn, uid) == 'verified'}
    conn.execute("INSERT INTO post_versions (post_id,source_markdown,version,created_at) VALUES (?,?,?,?)",
                 (post['id'], post['source_markdown'], post['version'], _now()))
    if post['post_number'] == 1:
        conn.execute('INSERT INTO topic_author_revisions (post_id,topic_id,author_id,source_markdown,version,created_at) VALUES (?,?,?,?,?,?)',
                     (post['id'], post['topic_id'], post['author_id'], post['source_markdown'], post['version'], _now()))
    changed = conn.execute("UPDATE posts SET source_markdown=?, version=version+1 WHERE id=? AND state='published' AND version=?",
                           (correction['source_markdown'], post['id'], post['version'])).rowcount
    if changed != 1:
        raise ApiError(409, 'version_conflict', '原楼已有新版本，请重新核对。')
    from site_app.publication_notifications import hide_removed_mentions
    hide_removed_mentions(conn, post['id'], correction['source_markdown'])
    conn.execute("UPDATE post_corrections SET state='published',reviewed_at=?,reviewer_id=?,review_reason=? WHERE id=? AND state='pending'",
                 (_now(), reviewer_id, review_reason, correction_id))
    reindex_topic(conn, post['topic_id'])
    for uid in affected:
        if uid in previously_verified and derived_overall(conn, uid) != 'verified':
            _notify_archive_change(conn, uid)
        else:
            for recipient in conn.execute("SELECT forum_user_id, roles FROM users WHERE closed = 0"):
                if 'archive_editor' in set(json.loads(recipient['roles'])):
                    _notify(conn, recipient['forum_user_id'], f'问题 {uid} 的证据来源楼层已更正，请核对档案。', None, None)


def _pending_corrections(conn) -> list[dict]:
    return [{'correctionId': row['id'], 'topicId': row['topic_id'], 'postNumber': row['post_number'],
             'sourceMarkdown': row['source_markdown'], 'reason': row['reason'], 'expectedVersion': row['expected_version']}
            for row in conn.execute("SELECT c.*,p.topic_id,p.post_number FROM post_corrections c JOIN posts p ON p.id=c.post_id WHERE c.state='pending' ORDER BY c.id")]


def _my_corrections(conn, user) -> list[dict]:
    return [{'correctionId': row['id'], 'topicId': row['topic_id'], 'postNumber': row['post_number'],
             'state': row['state'], 'reason': row['reason'], 'reviewReason': row['review_reason'],
             'sourceMarkdown': row['source_markdown'] if row['state'] in {'pending', 'returned'} else None}
            for row in conn.execute("SELECT c.*,p.topic_id,p.post_number FROM post_corrections c JOIN posts p ON p.id=c.post_id WHERE c.author_id=? ORDER BY c.id DESC", (user['forum_user_id'],))]


def _review_correction(conn, user, correction_id: int, payload: dict) -> dict:
    stored = _replay(conn, user['forum_user_id'], 'review-correction', payload, target=('correctionId', correction_id))
    if stored:
        return stored
    if not 1 <= correction_id <= 2**63 - 1:
        raise ApiError(404, 'not_found', '没有这份楼层更正。')
    action, reason = payload.get('action'), payload.get('reason', '')
    if action not in {'approve', 'return'} or not isinstance(reason, str) or len(reason) > 500 or (action == 'return' and not reason.strip()):
        raise ApiError(422, 'invalid_field', '请选择通过或退回；退回时请填写理由。')
    correction = conn.execute("SELECT * FROM post_corrections WHERE id=?", (correction_id,)).fetchone()
    if correction is None or correction['state'] != 'pending':
        raise ApiError(409, 'version_conflict', '这份更正已经处理或不可用。')
    if correction['author_id'] == user['forum_user_id']:
        raise ApiError(403, 'forbidden', '不能审核自己的更正。')
    post = conn.execute('SELECT * FROM posts WHERE id=?', (correction['post_id'],)).fetchone()
    if post is None:
        raise ApiError(409, 'version_conflict', '原楼不可用，请重新核对。')
    if action == 'approve':
        author = conn.execute('SELECT * FROM users WHERE forum_user_id=? AND closed=0', (correction['author_id'],)).fetchone()
        if author is None:
            raise ApiError(409, 'version_conflict', '作者账号不可用，请重新核对。')
        _require_verified(author)
        _require_posting_allowed(conn, author)
        _publish_correction(conn, correction_id, post, user['forum_user_id'], reason.strip() or None)
    else:
        conn.execute("UPDATE post_corrections SET state='returned',reviewed_at=?,reviewer_id=?,review_reason=? WHERE id=? AND state='pending'",
                     (_now(), user['forum_user_id'], reason.strip(), correction_id))
    _notify(conn, correction['author_id'], CORRECTION_REVIEW_LEGACY_BODY, post['topic_id'], post['post_number'],
            kind='review', event_key=f'review:correction:{correction_id}')
    body = {'correctionId': correction_id, 'topicId': post['topic_id'], 'postNumber': post['post_number'],
            'state': 'published' if action == 'approve' else 'returned',
            'version': post['version'] + 1 if action == 'approve' else post['version']}
    _remember(conn, user['forum_user_id'], 'review-correction', payload, body)
    return body


def _revise(conn, user, topic_id: int, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "revise", payload, target=("topicId", topic_id))
    if stored:
        return stored
    _require_posting_allowed(conn, user)
    topic = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    markdown = str(payload.get("sourceMarkdown", ""))
    if topic is None or topic["author_id"] != user["forum_user_id"]:
        raise ApiError(404, "not_found", "没有可以修订的主题。")
    if topic["state"] != "needs_revision" or int(payload.get("expectedVersion", -1)) != topic["version"] or not markdown.strip():
        raise ApiError(409, "version_conflict", "内容已有新版本，请刷新后核对。")
    post = conn.execute(
        "SELECT * FROM posts WHERE topic_id = ? AND post_number = 1",
        (topic_id,),
    ).fetchone()
    version_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM post_versions").fetchone()[0]
    conn.execute(
        "INSERT INTO post_versions (id, post_id, source_markdown, version, created_at) VALUES (?, ?, ?, ?, ?)",
        (version_id, post["id"], post["source_markdown"], post["version"], _now()),
    )
    conn.execute('INSERT INTO topic_author_revisions (post_id,topic_id,author_id,source_markdown,version,created_at) VALUES (?,?,?,?,?,?)',
                 (post['id'], topic_id, user['forum_user_id'], post['source_markdown'], post['version'], _now()))
    conn.execute(
        "UPDATE posts SET source_markdown = ?, state = 'pending', version = version + 1 WHERE id = ?",
        (markdown, post["id"]),
    )
    changed = conn.execute(
        """
        UPDATE topics SET state = 'pending', review_reason = NULL, version = version + 1
        WHERE id = ? AND version = ? AND state = 'needs_revision'
        """,
        (topic_id, topic["version"]),
    ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "内容已有新版本，请刷新后核对。")
    body = {"topicId": topic_id, "state": "pending", "version": topic["version"] + 1}
    _remember(conn, user["forum_user_id"], "revise", payload, body)
    return body


def _notice_form_error(request: Request, exc: ApiError, payload: dict, csrf: str):
    response = _html(request, 'notice_form_error.html', {'message': exc.message, 'draft': payload,
                     'csrf': csrf, 'canRetry': exc.status == 422}, status=exc.status)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


async def _staff_api_write(request: Request, work):
    try:
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_role(user, 'staff')
            if not request.headers.get('authorization', '').lower().startswith('bearer '):
                _check_staff_csrf(user, {'csrf': request.headers.get('x-csrf-token')})
            result = _run(conn, lambda: work(conn, user, payload))
    except ApiError as exc:
        return JSONResponse(exc.body(), status_code=exc.status, headers={'Cache-Control': 'private, no-store'})
    return JSONResponse(result, headers={'Cache-Control': 'private, no-store'})


def _notice_values(payload: dict) -> tuple[str, str, str | None, str | None]:
    title, body = payload.get('title'), payload.get('body')
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 160:
        raise ApiError(422, 'invalid_field', '请填写不超过 160 字的公告标题。')
    if not isinstance(body, str) or not body.strip() or len(body.strip()) > 12000:
        raise ApiError(422, 'invalid_field', '请填写不超过 12000 字的公告正文。')
    starts, ends = _optional_timestamp(payload.get('startsAt')), _optional_timestamp(payload.get('endsAt'))
    if starts and ends and starts >= ends:
        raise ApiError(422, 'invalid_field', '结束时间须晚于开始时间。')
    return title.strip(), body.strip(), starts, ends


def _optional_timestamp(value) -> str | None:
    if value is None or value == '':
        return None
    if not isinstance(value, str) or len(value) > 40:
        raise ApiError(422, 'invalid_field', '时间格式无效。')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None or parsed.utcoffset() is None or parsed.microsecond:
            raise ValueError('timezone and whole seconds required')
        return parsed.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (ValueError, OverflowError):
        raise ApiError(422, 'invalid_field', '时间须含时区，精确到秒。')


def _pending_topic_attachment(conn, user, topic_id, attachment_id, *, staff, include_content=True):
    if staff:
        _require_current_staff(conn, user)
    if (not staff and user['closed']) or not (1 <= topic_id <= 2**63 - 1
                                               and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', attachment_id)):
        raise ApiError(404, 'not_found', '待审附件不可用。')
    columns = 'a.content' if include_content else 'length(a.content) AS content_length'
    state = "t.state='pending'" if staff else "t.state IN ('pending','needs_revision') AND t.author_id=? AND p.author_id=t.author_id"
    args = (topic_id, attachment_id) if staff else (topic_id, attachment_id, user['forum_user_id'])
    item = conn.execute(f'SELECT a.name,a.media_type,{columns} FROM attachments a '
        'JOIN topics t ON t.id=a.topic_id JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number '
        f"WHERE t.id=? AND a.id=? AND a.state='published' AND p.post_number=1 AND p.state='pending' AND {state}", args).fetchone()
    if item is None:
        raise ApiError(404, 'not_found', '待审附件不可用。')
    return item


def _pending_reply_attachment(conn, user, topic_id, post_number, attachment_id, *, staff, include_content=True):
    if staff:
        _require_current_staff(conn, user)
    if (not staff and user['closed']) or not (1 <= topic_id <= 2**63 - 1 and 2 <= post_number <= 2**63 - 1
                                               and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', attachment_id)):
        raise ApiError(404, 'not_found', '待审附件不可用。')
    columns = 'a.content' if include_content else 'length(a.content) AS content_length'
    author_join = 'JOIN users u ON u.forum_user_id=p.author_id ' if staff else ''
    author_clause = 'u.closed=0' if staff else 'p.author_id=?'
    args = (attachment_id, topic_id, post_number) if staff else (attachment_id, topic_id, post_number, user['forum_user_id'])
    item = conn.execute(f'SELECT a.name,a.media_type,{columns} FROM attachments a '
        'JOIN posts p ON p.topic_id=a.topic_id AND p.post_number=a.post_number '
        f'{author_join}JOIN topics t ON t.id=p.topic_id JOIN communities c ON c.id=t.community_id '
        "WHERE a.id=? AND a.topic_id=? AND a.post_number=? AND a.state='published' "
        f"AND p.state IN ('pending','returned') AND {author_clause} AND t.state='published' AND t.visibility='public' AND c.visibility='public'", args).fetchone()
    if item is None:
        raise ApiError(404, 'not_found', '待审附件不可用。')
    return item


def _require_current_staff(conn, user):
    current = conn.execute('SELECT * FROM users WHERE forum_user_id=? AND closed=0', (user['forum_user_id'],)).fetchone()
    if current is None:
        raise ApiError(403, 'forbidden', '没有这个操作的权限。')
    _require_role(current, 'staff')


def _integer_field(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,19}', value):
        return int(value)
    raise ApiError(422, 'invalid_field', '请提供有效的整数。')


def _create_site_notice(conn, user, payload: dict) -> dict:
    _require_current_staff(conn, user)
    actor = user['forum_user_id']
    stored = _replay(conn, actor, 'notice-create', payload)
    if stored:
        return stored
    title, body, starts, ends = _notice_values(payload)
    notice_id = conn.execute('INSERT INTO site_notices '
                             '(title,body,state,starts_at,ends_at,updated_by,version) VALUES (?,?,\'draft\',?,?,?,1)',
                             (title, body, starts, ends, actor)).lastrowid
    result = {'noticeId': notice_id, 'state': 'draft', 'version': 1}
    _remember(conn, actor, 'notice-create', payload, result)
    audit_store.record(conn, actor, 'notice', 'create', notice_id, version=1)
    return result


def _change_site_notice(conn, user, notice_id: int, payload: dict) -> dict:
    _require_current_staff(conn, user)
    actor = user['forum_user_id']
    stored = _replay(conn, actor, 'notice-action', payload, target=('noticeId', notice_id))
    if stored:
        return stored
    action = payload.get('action')
    if not isinstance(action, str) or action not in {'save', 'publish', 'withdraw'}:
        raise ApiError(422, 'invalid_field', '请选择保存、发布或撤下。')
    expected = _integer_field(payload.get('expectedVersion'))
    notice = conn.execute('SELECT * FROM site_notices WHERE id=?', (notice_id,)).fetchone()
    if notice is None:
        raise ApiError(404, 'not_found', '公告不存在。')
    if notice['version'] != expected:
        raise ApiError(409, 'version_conflict', '公告已发生变化，请刷新后重试。')
    if action == 'save':
        title, body, starts, ends = _notice_values(payload)
        conn.execute('UPDATE site_notices SET title=?,body=?,starts_at=?,ends_at=?,updated_by=?,version=version+1 WHERE id=?',
                     (title, body, starts, ends, actor, notice_id))
        state = notice['state']
    else:
        state = 'published' if action == 'publish' else 'withdrawn'
        if notice['state'] == state or (action == 'withdraw' and notice['state'] != 'published'):
            raise ApiError(409, 'state_conflict', '公告状态已变化，请刷新后重试。')
        conn.execute('UPDATE site_notices SET state=?,published_at=?,updated_by=?,version=version+1 WHERE id=?',
                     (state, _activity_stamp(conn) if action == 'publish' else notice['published_at'], actor, notice_id))
    result = {'noticeId': notice_id, 'state': state, 'version': expected + 1}
    _remember(conn, actor, 'notice-action', payload, result)
    audit_store.record(conn, actor, 'notice', action, notice_id, version=expected + 1)
    return result


def _moderation_content_snapshot(conn, topic_id: int, post_number: int | None = None) -> str:
    digest = hashlib.sha256()
    def add(row):
        digest.update(json.dumps(tuple(row), ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
        digest.update(b'\n')
    if post_number is None:
        topic = conn.execute('SELECT id,title,author_id,community_id,visibility,topic_kind,published_at FROM topics WHERE id=?', (topic_id,)).fetchone()
        add(topic)
    clause = 'topic_id=?' if post_number is None else 'topic_id=? AND post_number=?'
    args = (topic_id,) if post_number is None else (topic_id, post_number)
    fields = ('post_number,author_id,state,version,source_markdown,created_at,quote_topic_id,quote_post_number,quote_excerpt,quote_source_version'
              if post_number is None else
              'post_number,author_id,source_markdown,created_at,quote_topic_id,quote_post_number,quote_excerpt,quote_source_version')
    for row in conn.execute(f'SELECT {fields} FROM posts WHERE {clause} ORDER BY post_number', args):
        add(row)
    for row in conn.execute(f'SELECT post_number,id,name,media_type,state,length(content) FROM attachments WHERE {clause} ORDER BY post_number,id', args):
        add(row)
    return digest.hexdigest()


def _moderate_topic_action(conn, user, topic_id: int, payload: dict) -> dict:
    actor = user['forum_user_id']
    _require_current_staff(conn, user)
    stored = _replay(conn, actor, 'topic-lock', payload, target=('topicId', topic_id))
    if stored:
        return stored
    action = payload.get('action')
    reason = payload.get('reason', '')
    expected = payload.get('expectedVersion')
    if not isinstance(action, str) or action not in {'lock', 'unlock', 'pin', 'unpin', 'exclude_hot', 'include_hot', 'feature', 'unfeature', 'withdraw_topic', 'restore_topic', 'highlight', 'unhighlight', 'move_topic'} or not isinstance(reason, str) or len(reason.strip()) > 500:
        raise ApiError(422, 'invalid_field', '请选择有效操作，并检查理由长度。')
    if action in {'withdraw_topic', 'restore_topic', 'move_topic'} and not reason.strip():
        raise ApiError(422, 'invalid_field', '撤下、恢复或移动主题时请填写理由。')
    if not 1 <= topic_id <= 2**63 - 1:
        raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')
    expected = _integer_field(expected)
    topic = conn.execute('SELECT t.version,t.state,t.author_id,t.reply_locked_at,t.exclude_from_hot,t.highlight,t.community_id,c.pinned_topic_ids FROM topics t JOIN communities c ON c.id=t.community_id '
                         "WHERE t.id=? AND (t.state='published' OR (t.state='withdrawn' AND ?='restore_topic')) "
                         "AND t.visibility='public' AND c.visibility='public'", (topic_id, action)).fetchone()
    if topic is None:
        raise ApiError(404, 'not_found', '这个讨论已经撤下或不存在。')
    if topic['version'] != expected:
        raise ApiError(409, 'version_conflict', '主题已发生变化，请刷新后重试。')
    stamp = _activity_stamp(conn)
    content_snapshot = None
    if action in {'withdraw_topic', 'restore_topic'}:
        affected = _archive_source_states(conn, topic_id)
        content_snapshot = _moderation_content_snapshot(conn, topic_id)
        if action == 'restore_topic':
            last = conn.execute("SELECT action,version_after,subject_user_id,content_snapshot FROM topic_moderation_actions WHERE topic_id=? "
                                "AND action IN ('withdraw_topic','restore_topic') ORDER BY id DESC LIMIT 1", (topic_id,)).fetchone()
            if (topic['state'] != 'withdrawn' or last is None or last['action'] != 'withdraw_topic'
                    or last['version_after'] != topic['version'] or last['subject_user_id'] != topic['author_id']
                    or last['content_snapshot'] is None or last['content_snapshot'] != content_snapshot):
                raise ApiError(409, 'state_conflict', '无法核对此前撤下记录，请先检查主题。')
        elif topic['state'] != 'published':
            raise ApiError(409, 'state_conflict', '主题状态已变化，请刷新后重试。')
        state = 'withdrawn' if action == 'withdraw_topic' else 'published'
        conn.execute('UPDATE topics SET state=?,version=version+1 WHERE id=?', (state, topic_id))
        reindex_topic(conn, topic_id)
        _notify_archive_source_states(conn, affected)
    elif action in {'lock', 'unlock'}:
        if (topic['reply_locked_at'] is not None) == (action == 'lock'):
            raise ApiError(409, 'state_conflict', '主题状态已变化，请刷新后重试。')
        conn.execute('UPDATE topics SET reply_locked_at=?,version=version+1 WHERE id=?',
                     (stamp if action == 'lock' else None, topic_id))
    elif action in {'exclude_hot', 'include_hot'}:
        exclude = action == 'exclude_hot'
        if bool(topic['exclude_from_hot']) == exclude:
            raise ApiError(409, 'state_conflict', '主题状态已变化，请刷新后重试。')
        conn.execute('UPDATE topics SET exclude_from_hot=?,version=version+1 WHERE id=?', (int(exclude), topic_id))
    elif action in {'highlight', 'unhighlight'}:
        wanted = None if action == 'unhighlight' else payload.get('highlight')
        if action == 'highlight' and wanted not in TOPIC_HIGHLIGHTS:
            raise ApiError(422, 'invalid_field', '高亮颜色必须来自受控色板。')
        if (topic['highlight'] or None) == wanted:
            raise ApiError(409, 'state_conflict', '主题状态已变化，请刷新后重试。')
        conn.execute('UPDATE topics SET highlight=?,version=version+1 WHERE id=?', (wanted, topic_id))
    elif action == 'move_topic':
        destination = payload.get('communityId')
        if not isinstance(destination, str) or not destination.strip():
            raise ApiError(422, 'invalid_field', '请选择要移动到的公开专题。')
        target = conn.execute("SELECT id FROM communities WHERE id=? AND visibility='public'", (destination,)).fetchone()
        if target is None:
            raise ApiError(422, 'invalid_field', '目标专题不存在或尚未公开。')
        if target['id'] == topic['community_id']:
            raise ApiError(409, 'state_conflict', '主题已经在这个专题中。')
        # 移出原专题时同步清理原专题置顶，避免置顶列表指向别的专题的主题。
        try:
            pins = json.loads(topic['pinned_topic_ids'])
        except (ValueError, TypeError):
            raise ApiError(409, 'invalid_pins', '专题置顶数据不可用，请先核对数据。')
        if not isinstance(pins, list) or any(type(item) is not int for item in pins):
            raise ApiError(409, 'invalid_pins', '专题置顶数据不可用，请先核对数据。')
        if topic_id in pins:
            conn.execute('UPDATE communities SET pinned_topic_ids=? WHERE id=?',
                         (json.dumps([item for item in pins if item != topic_id]), topic['community_id']))
        conn.execute('UPDATE topics SET community_id=?,version=version+1 WHERE id=?', (target['id'], topic_id))
    elif action in {'pin', 'unpin'}:
        try:
            pins = json.loads(topic['pinned_topic_ids'])
        except (ValueError, TypeError):
            raise ApiError(409, 'invalid_pins', '专题置顶数据不可用，请先核对数据。')
        if not isinstance(pins, list) or any(type(item) is not int for item in pins):
            raise ApiError(409, 'invalid_pins', '专题置顶数据不可用，请先核对数据。')
        if (topic_id in pins) == (action == 'pin'):
            raise ApiError(409, 'state_conflict', '主题状态已变化，请刷新后重试。')
        if action == 'pin':
            pins.append(topic_id)
        else:
            pins = [item for item in pins if item != topic_id]
        conn.execute('UPDATE communities SET pinned_topic_ids=? WHERE id=?', (json.dumps(pins), topic['community_id']))
        conn.execute('UPDATE topics SET version=version+1 WHERE id=?', (topic_id,))
    else:
        current = conn.execute('SELECT * FROM topic_features WHERE topic_id=?', (topic_id,)).fetchone()
        feature_version = _integer_field(payload.get('expectedFeatureVersion'))
        if feature_version != (current['version'] if current else 0):
            raise ApiError(409, 'version_conflict', '精选已发生变化，请刷新后重试。')
        if action == 'unfeature':
            if current is None or current['state'] != 'published':
                raise ApiError(409, 'state_conflict', '精选状态已变化，请刷新后重试。')
            conn.execute("UPDATE topic_features SET state='withdrawn',updated_by=?,version=version+1 WHERE topic_id=?", (actor, topic_id))
        else:
            source = payload.get('source')
            rank = _integer_field(payload.get('rank'))
            starts, ends = _optional_timestamp(payload.get('startsAt')), _optional_timestamp(payload.get('endsAt'))
            if (not reason.strip() or not isinstance(source, str) or not source.strip() or len(source.strip()) > 160
                    or not 0 <= rank <= 9999 or (starts and ends and starts >= ends)):
                raise ApiError(422, 'invalid_field', '请检查精选理由、来源、顺序和时间。')
            if current:
                conn.execute("UPDATE topic_features SET reason=?,source=?,rank=?,state='published',starts_at=?,ends_at=?,updated_by=?,version=version+1 WHERE topic_id=?",
                             (reason.strip(), source.strip(), rank, starts, ends, actor, topic_id))
            else:
                conn.execute("INSERT INTO topic_features (topic_id,reason,source,rank,state,starts_at,ends_at,updated_by,version) VALUES (?,?,?,?,'published',?,?,?,1)",
                             (topic_id, reason.strip(), source.strip(), rank, starts, ends, actor))
        conn.execute('UPDATE topics SET version=version+1 WHERE id=?', (topic_id,))
    conn.execute('INSERT INTO topic_moderation_actions '
                 '(topic_id,actor_id,action,reason,version_before,version_after,intent_id,created_at,subject_user_id,content_snapshot) '
                 'VALUES (?,?,?,?,?,?,?,?,?,?)',
                 (topic_id, actor, action, reason.strip(), expected, expected + 1, payload['intentId'], stamp, topic['author_id'], content_snapshot))
    if action in {'withdraw_topic', 'restore_topic'}:
        _notify_content_author(conn, topic['author_id'], actor)
    body = {'topicId': topic_id, 'version': expected + 1}
    if action in {'withdraw_topic', 'restore_topic'}:
        body['state'] = 'withdrawn' if action == 'withdraw_topic' else 'published'
    elif action in {'lock', 'unlock'}:
        body['locked'] = action == 'lock'
    elif action in {'pin', 'unpin'}:
        body['pinned'] = action == 'pin'
    elif action in {'exclude_hot', 'include_hot'}:
        body['excludedFromHot'] = action == 'exclude_hot'
    elif action in {'highlight', 'unhighlight'}:
        body['highlight'] = wanted
    elif action == 'move_topic':
        body['communityId'] = target['id']
    else:
        body['featureVersion'] = feature_version + 1
        body['featured'] = action == 'feature'
    _remember(conn, actor, 'topic-lock', payload, body)
    return body


def _approve_pending_reply(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    _require_current_staff(conn, user)
    actor = user['forum_user_id']
    stored = _replay(conn, actor, 'approve-reply', payload, target=('topicId', topic_id))
    if stored:
        if stored.get('postNumber') != post_number:
            raise ApiError(409, 'intent_conflict', '同一请求标识对应了不同目标。')
        return stored
    reason = payload.get('reason')
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
        raise ApiError(422, 'invalid_field', '请填写不超过 500 字的审核理由。')
    expected = _integer_field(payload.get('expectedPostVersion'))
    if not 1 <= topic_id <= 2**63 - 1 or not 2 <= post_number <= 2**63 - 1:
        raise ApiError(422, 'invalid_field', '请审核有效的回复楼层。')
    topic = conn.execute('SELECT t.* FROM topics t JOIN communities c ON c.id=t.community_id '
                         "WHERE t.id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
                         (topic_id,)).fetchone()
    post = conn.execute('SELECT p.*,u.closed FROM posts p JOIN users u ON u.forum_user_id=p.author_id '
                        'WHERE p.topic_id=? AND p.post_number=?', (topic_id, post_number)).fetchone()
    if topic is None or post is None:
        raise ApiError(404, 'not_found', '讨论或回复当前不可审核。')
    if topic['reply_locked_at'] is not None:
        raise ApiError(409, 'topic_locked', '主题已锁定，请先核对后再审核回复。')
    if post['closed'] or post['state'] != 'pending' or post['version'] != expected or not post['source_markdown'].strip():
        raise ApiError(409, 'state_conflict', '回复或作者状态已变化，请刷新后核对。')
    if post['quote_topic_id'] or post['quote_post_number']:
        quote = conn.execute('SELECT source_markdown,state,version,author_id FROM posts WHERE topic_id=? AND post_number=?',
                             (post['quote_topic_id'], post['quote_post_number'])).fetchone()
        author = conn.execute('SELECT * FROM users WHERE forum_user_id=? AND closed=0', (post['author_id'],)).fetchone()
        if (_public_topic(conn, post['quote_topic_id']) is None or quote is None or quote['state'] != 'published'
                or quote['version'] != post['quote_source_version'] or author is None):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
        reveal = visibility_policy(conn, author, post['quote_topic_id'], quote['author_id'])
        if post['quote_excerpt'] and not any(post['quote_excerpt'] in part for part in visible_quote_segments(
                conn, quote['source_markdown'], reveal, post['quote_topic_id'], post['quote_post_number'])):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
    versions = conn.execute('SELECT source_markdown FROM post_versions WHERE post_id=? AND version=?',
                            (post['id'], post['version'])).fetchall()
    if any(row['source_markdown'] != post['source_markdown'] for row in versions):
        raise ApiError(409, 'version_conflict', '楼层历史版本与当前源码不一致，请先核对。')
    if not versions:
        conn.execute('INSERT INTO post_versions (post_id,source_markdown,version,created_at) VALUES (?,?,?,?)',
                     (post['id'], post['source_markdown'], post['version'], _now()))
    before_count = conn.execute("SELECT COUNT(*) FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
                                "WHERE p.topic_id=? AND p.post_number>1 AND p.state='published'", (topic_id,)).fetchone()[0]
    changed = conn.execute("UPDATE posts SET state='published',version=version+1 WHERE id=? AND state='pending' AND version=?",
                           (post['id'], expected)).rowcount
    if changed != 1:
        raise ApiError(409, 'state_conflict', '回复状态已变化，请刷新后核对。')
    count = before_count + 1 if topic['reply_count'] is not None and topic['reply_count'] == before_count else None
    stamp = _activity_stamp(conn)
    conn.execute('UPDATE topics SET reply_count=?,last_public_activity_at=?,version=version+1 WHERE id=?',
                 (count, stamp, topic_id))
    existing_review = conn.execute('SELECT id FROM reply_review_actions WHERE post_id=?', (post['id'],)).fetchone()
    if existing_review:
        conn.execute('UPDATE reply_review_actions SET action=?,reason=?,post_version_before=?,post_version_after=?,'
                     'actor_id=?,subject_user_id=?,intent_id=?,created_at=? WHERE post_id=?',
                     ('approve', reason.strip(), expected, expected + 1, actor, post['author_id'], payload['intentId'], stamp, post['id']))
    else:
        conn.execute('INSERT INTO reply_review_actions '
                     '(topic_id,post_number,post_id,actor_id,subject_user_id,reason,action,post_version_before,post_version_after,intent_id,created_at) '
                     'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                     (topic_id, post_number, post['id'], actor, post['author_id'], reason.strip(), 'approve', expected, expected + 1, payload['intentId'], stamp))
    _notify(conn, post['author_id'], REPLY_REVIEW_LEGACY_BODY, topic_id, post_number,
            kind='review', event_key=f"review:reply:{post['id']}")
    from site_app.publication_notifications import emit_post_publication_notifications
    emit_post_publication_notifications(conn, post['id'])
    result = {'topicId': topic_id, 'postNumber': post_number, 'postId': post['id'], 'state': 'published', 'version': expected + 1}
    _remember(conn, actor, 'approve-reply', payload, result)
    return result


def _return_pending_reply(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    _require_current_staff(conn, user)
    actor = user['forum_user_id']
    stored = _replay(conn, actor, 'return-reply', payload, target=('topicId', topic_id))
    if stored:
        if stored.get('postNumber') != post_number:
            raise ApiError(409, 'intent_conflict', '同一请求标识对应了不同目标。')
        return stored
    reason = payload.get('reason')
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
        raise ApiError(422, 'invalid_field', '请填写不超过 500 字的退回理由。')
    expected = _integer_field(payload.get('expectedPostVersion'))
    if not 1 <= topic_id <= 2**63 - 1 or not 2 <= post_number <= 2**63 - 1:
        raise ApiError(422, 'invalid_field', '请审核有效的回复楼层。')
    topic = conn.execute('SELECT t.* FROM topics t JOIN communities c ON c.id=t.community_id '
                         "WHERE t.id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public'",
                         (topic_id,)).fetchone()
    post = conn.execute('SELECT p.*,u.closed FROM posts p JOIN users u ON u.forum_user_id=p.author_id '
                        'WHERE p.topic_id=? AND p.post_number=?', (topic_id, post_number)).fetchone()
    if topic is None or post is None:
        raise ApiError(404, 'not_found', '讨论或回复当前不可审核。')
    if topic['reply_locked_at'] is not None:
        raise ApiError(409, 'topic_locked', '主题已锁定，请先核对后再审核回复。')
    if post['closed'] or post['state'] != 'pending' or post['version'] != expected or not post['source_markdown'].strip():
        raise ApiError(409, 'state_conflict', '回复或作者状态已变化，请刷新后核对。')
    if post['quote_topic_id'] or post['quote_post_number']:
        quote = conn.execute('SELECT source_markdown,state,version,author_id FROM posts WHERE topic_id=? AND post_number=?',
                             (post['quote_topic_id'], post['quote_post_number'])).fetchone()
        author = conn.execute('SELECT * FROM users WHERE forum_user_id=? AND closed=0', (post['author_id'],)).fetchone()
        if (_public_topic(conn, post['quote_topic_id']) is None or quote is None or quote['state'] != 'published'
                or quote['version'] != post['quote_source_version'] or author is None):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
        reveal = visibility_policy(conn, author, post['quote_topic_id'], quote['author_id'])
        if post['quote_excerpt'] and not any(post['quote_excerpt'] in part for part in visible_quote_segments(
                conn, quote['source_markdown'], reveal, post['quote_topic_id'], post['quote_post_number'])):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
    versions = conn.execute('SELECT source_markdown FROM post_versions WHERE post_id=? AND version=?',
                            (post['id'], post['version'])).fetchall()
    if any(row['source_markdown'] != post['source_markdown'] for row in versions):
        raise ApiError(409, 'version_conflict', '楼层历史版本与当前源码不一致，请先核对。')
    if not versions:
        conn.execute('INSERT INTO post_versions (post_id,source_markdown,version,created_at) VALUES (?,?,?,?)',
                     (post['id'], post['source_markdown'], post['version'], _now()))
    changed = conn.execute("UPDATE posts SET state='returned',version=version+1 WHERE id=? AND state='pending' AND version=?",
                           (post['id'], expected)).rowcount
    if changed != 1:
        raise ApiError(409, 'state_conflict', '回复状态已变化，请刷新后核对。')
    _notify(conn, post['author_id'], REPLY_RETURN_LEGACY_BODY, topic_id, post_number,
            kind='review', event_key=f"review-reply-return:{post['id']}:{expected + 1}")
    stamp = _activity_stamp(conn)
    existing = conn.execute('SELECT id FROM reply_review_actions WHERE post_id=?', (post['id'],)).fetchone()
    if existing:
        conn.execute('UPDATE reply_review_actions SET action=?,reason=?,post_version_before=?,post_version_after=?,'
                     'actor_id=?,subject_user_id=?,intent_id=?,created_at=? WHERE post_id=?',
                     ('return', reason.strip(), expected, expected + 1, actor, post['author_id'], payload['intentId'], stamp, post['id']))
    else:
        conn.execute('INSERT INTO reply_review_actions '
                     '(topic_id,post_number,post_id,actor_id,subject_user_id,reason,action,post_version_before,post_version_after,intent_id,created_at) '
                     'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                     (topic_id, post_number, post['id'], actor, post['author_id'], reason.strip(), 'return', expected, expected + 1, payload['intentId'], stamp))
    result = {'topicId': topic_id, 'postNumber': post_number, 'postId': post['id'], 'state': 'returned', 'version': expected + 1}
    _remember(conn, actor, 'return-reply', payload, result)
    return result


def _resubmit_reply(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    stored = _replay(conn, user['forum_user_id'], 'resubmit-reply', payload, target=('topicId', topic_id))
    if stored:
        if stored.get('postNumber') != post_number:
            raise ApiError(409, 'intent_conflict', '同一请求标识对应了不同目标。')
        return stored
    _require_verified(user)
    _require_posting_allowed(conn, user)
    markdown = payload.get('sourceMarkdown')
    if not isinstance(markdown, str) or not markdown.strip():
        raise ApiError(422, 'invalid_field', '请填写有效的回复正文。')
    try:
        markdown.encode('utf-8')
    except UnicodeEncodeError:
        raise ApiError(422, 'invalid_field', '正文包含无效字符。')
    expected = _integer_field(payload.get('expectedPostVersion'))
    if not 1 <= topic_id <= 2**63 - 1 or not 2 <= post_number <= 2**63 - 1:
        raise ApiError(422, 'invalid_field', '请选择有效的回复。')
    topic = _public_topic(conn, topic_id)
    post = conn.execute('SELECT * FROM posts WHERE topic_id=? AND post_number=?', (topic_id, post_number)).fetchone()
    if topic is None or post is None or post['author_id'] != user['forum_user_id']:
        raise ApiError(404, 'not_found', '没有可以重新提交的回复。')
    if topic['reply_locked_at'] is not None:
        raise ApiError(409, 'topic_locked', '该主题已锁定，暂不能回复。')
    if post['state'] != 'returned' or post['version'] != expected:
        raise ApiError(409, 'state_conflict', '回复状态已变化，请刷新后核对。')
    if post['quote_topic_id'] or post['quote_post_number']:
        quote = conn.execute('SELECT source_markdown,state,version,author_id FROM posts WHERE topic_id=? AND post_number=?',
                             (post['quote_topic_id'], post['quote_post_number'])).fetchone()
        author = conn.execute('SELECT * FROM users WHERE forum_user_id=? AND closed=0', (post['author_id'],)).fetchone()
        if (_public_topic(conn, post['quote_topic_id']) is None or quote is None or quote['state'] != 'published'
                or quote['version'] != post['quote_source_version'] or author is None):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
        reveal = visibility_policy(conn, author, post['quote_topic_id'], quote['author_id'])
        if post['quote_excerpt'] and not any(post['quote_excerpt'] in part for part in visible_quote_segments(
                conn, quote['source_markdown'], reveal, post['quote_topic_id'], post['quote_post_number'])):
            raise ApiError(409, 'quote_changed', '引用来源已变化，请先核对。')
    changed = conn.execute("UPDATE posts SET source_markdown=?,state='pending',version=version+1 WHERE id=? AND state='returned' AND version=?",
                           (markdown, post['id'], expected)).rowcount
    if changed != 1:
        raise ApiError(409, 'state_conflict', '回复状态已变化，请刷新后核对。')
    result = {'topicId': topic_id, 'postNumber': post_number, 'postId': post['id'], 'state': 'pending', 'version': expected + 1}
    _remember(conn, user['forum_user_id'], 'resubmit-reply', payload, result)
    return result


def _moderate_floor_action(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    _require_current_staff(conn, user)
    actor = user['forum_user_id']
    stored = _replay(conn, actor, 'floor-moderation', payload, target=('topicId', topic_id))
    if stored:
        if stored.get('postNumber') != post_number:
            raise ApiError(409, 'intent_conflict', '同一请求标识对应了不同目标。')
        return stored
    action, reason = payload.get('action'), payload.get('reason')
    if (not isinstance(action, str) or action not in {'withdraw', 'restore'} or not isinstance(reason, str)
            or not reason.strip() or len(reason.strip()) > 500):
        raise ApiError(422, 'invalid_field', '请选择撤下或恢复并填写不超过 500 字的理由。')
    if not 1 <= topic_id <= 2**63 - 1 or not 2 <= post_number <= 2**63 - 1:
        raise ApiError(422, 'invalid_field', '请操作有效的回复楼层；首楼请使用主题管理。')
    expected = _integer_field(payload.get('expectedVersion'))
    expected_post = _integer_field(payload.get('expectedPostVersion'))
    topic = conn.execute('SELECT t.version,t.reply_count,t.like_count,t.last_public_activity_at,t.published_at '
                         'FROM topics t JOIN communities c ON c.id=t.community_id '
                         "WHERE t.id=? AND t.state='published' AND t.visibility='public' AND c.visibility='public'", (topic_id,)).fetchone()
    post = conn.execute('SELECT p.id,p.author_id,p.state,p.version,p.created_at,p.source_markdown FROM posts p '
                        'JOIN users u ON u.forum_user_id=p.author_id WHERE p.topic_id=? AND p.post_number=?',
                        (topic_id, post_number)).fetchone()
    if topic is None or post is None:
        raise ApiError(404, 'not_found', '这个讨论或楼层不可用。')
    if topic['version'] != expected or post['version'] != expected_post:
        raise ApiError(409, 'version_conflict', '主题或楼层已发生变化，请刷新后重试。')
    if action == 'withdraw' and post['state'] != 'published':
        raise ApiError(409, 'state_conflict', '这个楼层不是当前公开状态。')
    content_snapshot = _moderation_content_snapshot(conn, topic_id, post_number)
    if action == 'restore':
        last = conn.execute('SELECT action,post_version_after,subject_user_id,content_snapshot FROM floor_moderation_actions '
                            'WHERE topic_id=? AND post_number=? ORDER BY id DESC LIMIT 1', (topic_id, post_number)).fetchone()
        if (post['state'] != 'withdrawn' or last is None or last['action'] != 'withdraw'
                or last['post_version_after'] != post['version'] or last['subject_user_id'] != post['author_id']
                or last['content_snapshot'] is None or last['content_snapshot'] != content_snapshot):
            raise ApiError(409, 'state_conflict', '无法核对此前撤下记录，请先检查楼层。')
    affected = _archive_source_states(conn, topic_id, post_number)
    before_count = conn.execute("SELECT COUNT(*) FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
                                "WHERE p.topic_id=? AND p.post_number>1 AND p.state='published'", (topic_id,)).fetchone()[0]
    before_likes = conn.execute("SELECT COUNT(*) FROM likes l JOIN posts p ON p.topic_id=l.topic_id AND p.post_number=l.post_number "
                                "JOIN users u ON u.forum_user_id=p.author_id WHERE p.topic_id=? AND p.state='published'", (topic_id,)).fetchone()[0]
    floor_likes = conn.execute('SELECT COUNT(*) FROM likes WHERE topic_id=? AND post_number=?', (topic_id, post_number)).fetchone()[0]
    previous_versions = conn.execute('SELECT source_markdown FROM post_versions WHERE post_id=? AND version=?',
                                     (post['id'], post['version'])).fetchall()
    if any(row['source_markdown'] != post['source_markdown'] for row in previous_versions):
        raise ApiError(409, 'version_conflict', '楼层历史版本与当前源码不一致，请先核对。')
    if not previous_versions:
        conn.execute('INSERT INTO post_versions (post_id,source_markdown,version,created_at) VALUES (?,?,?,?)',
                     (post['id'], post['source_markdown'], post['version'], _now()))
    state = 'withdrawn' if action == 'withdraw' else 'published'
    conn.execute('UPDATE posts SET state=?,version=version+1 WHERE topic_id=? AND post_number=?',
                 (state, topic_id, post_number))
    count = (before_count + (-1 if action == 'withdraw' else 1)
             if topic['reply_count'] is not None and topic['reply_count'] == before_count else None)
    activity = topic['last_public_activity_at']
    review = conn.execute('SELECT created_at FROM reply_review_actions WHERE post_id=? AND topic_id=? AND post_number=?',
                          (post['id'], topic_id, post_number)).fetchone()
    post_activity = review['created_at'] if review else post['created_at']
    if activity and action == 'withdraw' and activity == post_activity:
        activity = (conn.execute(
            "SELECT MAX(stamp) FROM (SELECT ? AS stamp UNION ALL "
            "SELECT CASE WHEN p.post_number=1 THEN ? ELSE COALESCE(r.created_at,p.created_at) END "
            "FROM posts p JOIN users u ON u.forum_user_id=p.author_id "
            "LEFT JOIN reply_review_actions r ON r.post_id=p.id AND r.topic_id=p.topic_id AND r.post_number=p.post_number "
            "WHERE p.topic_id=? AND p.state='published')",
            (topic['published_at'], topic['published_at'], topic_id)).fetchone()[0]
                    if topic['reply_count'] is not None and topic['reply_count'] == before_count else None)
    elif activity and action == 'restore' and post_activity and post_activity > activity:
        activity = post_activity
    topic_likes = topic['like_count']
    if floor_likes:
        topic_likes = (before_likes + (-floor_likes if action == 'withdraw' else floor_likes)
                       if topic_likes is not None and topic_likes == before_likes else None)
    conn.execute('UPDATE topics SET reply_count=?,like_count=?,last_public_activity_at=?,version=version+1 WHERE id=?',
                 (count, topic_likes, activity, topic_id))
    _notify_archive_source_states(conn, affected)
    conn.execute('INSERT INTO floor_moderation_actions '
                 '(topic_id,post_number,actor_id,action,reason,topic_version_before,topic_version_after,'
                 'post_version_before,post_version_after,intent_id,created_at,subject_user_id,content_snapshot) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                 (topic_id, post_number, actor, action, reason.strip(), expected, expected + 1,
                  expected_post, expected_post + 1, payload['intentId'], _activity_stamp(conn), post['author_id'], content_snapshot))
    _notify_content_author(conn, post['author_id'], actor)
    result = {'topicId': topic_id, 'postNumber': post_number, 'state': state,
              'version': expected + 1, 'postVersion': expected_post + 1}
    _remember(conn, actor, 'floor-moderation', payload, result)
    return result


def _notify_content_author(conn, author_id: str, actor_id: str) -> None:
    recipient = conn.execute('SELECT closed FROM users WHERE forum_user_id=?', (author_id,)).fetchone()
    if recipient is not None and not recipient['closed'] and author_id != actor_id:
        _notify(conn, author_id, '你的主题或回复有处理结果，请到“我的处理记录”查看。', None, None)


def _archive_source_states(conn, topic_id: int, post_number: int | None = None) -> dict[str, str]:
    affected = set()
    for event in conn.execute("SELECT e.problem_uid,e.source_href FROM events e JOIN problems p ON p.problem_uid=e.problem_uid "
                              "WHERE e.is_public=1 AND e.source_href LIKE ?", (f'/discussions/{topic_id}%',)):
        floor = _discussion_source_identity(event['source_href'])
        if floor and floor[0] == topic_id and (post_number is None or floor[1] == post_number):
            affected.add(event['problem_uid'])
    return {uid: derived_overall(conn, uid) for uid in affected}


def _notify_archive_source_states(conn, previous: dict[str, str]) -> None:
    for uid, prior in previous.items():
        if derived_overall(conn, uid) != prior:
            _notify_archive_change(conn, uid)
        else:
            for recipient in conn.execute('SELECT forum_user_id,roles FROM users WHERE closed=0'):
                if 'archive_editor' in set(json.loads(recipient['roles'])):
                    _notify(conn, recipient['forum_user_id'], f'问题 {uid} 的证据来源状态发生变化，请核对档案。', None, None)


def _my_content_moderation(conn, author_id: str) -> list[dict]:
    topic_rows = conn.execute("SELECT 'topic' AS kind,a.id,a.topic_id,NULL AS post_number,a.action,a.reason,a.created_at "
                              "FROM topic_moderation_actions a "
                              "WHERE a.subject_user_id=? AND a.action IN ('withdraw_topic','restore_topic')", (author_id,)).fetchall()
    floor_rows = conn.execute("SELECT 'floor' AS kind,a.id,a.topic_id,a.post_number,a.action,a.reason,a.created_at "
                              'FROM floor_moderation_actions a WHERE a.subject_user_id=?', (author_id,)).fetchall()
    rows = sorted((dict(row) for row in (*topic_rows, *floor_rows)),
                  key=lambda row: (row['created_at'], row['id'], row['kind']), reverse=True)
    return [{'kind': row['kind'], 'topicId': row['topic_id'], 'postNumber': row['post_number'],
             'action': row['action'], 'reason': row['reason'], 'createdAt': row['created_at']} for row in rows]


def _review_topic(conn, user, topic_id: int, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "review-topic", payload, target=("topicId", topic_id))
    if stored:
        return stored
    action = payload.get("action")
    reason = str(payload.get("reason", "")).strip()
    expected = payload.get("expectedVersion")
    if action not in {"approve", "return"} or (action == "return" and not reason):
        raise ApiError(422, "invalid_field", "请选择通过或退回，退回要写理由。", {"action": "动作无效。"})
    opening = conn.execute(
        "SELECT p.source_markdown FROM topics t JOIN posts p ON p.topic_id = t.id "
        "AND p.post_number = 1 AND p.state = 'pending' AND p.author_id = t.author_id "
        "WHERE t.id = ?",
        (topic_id,),
    ).fetchone()
    if opening is None or not opening['source_markdown'].strip():
        raise ApiError(409, "review_content_unavailable", "待审正文不可用，请先核对数据。")
    if action == "approve":
        changed = conn.execute(
            """
            UPDATE topics
            SET state = 'published',
                published_at = COALESCE(published_at, ?),
                last_public_activity_at = ?,
                review_reason = NULL,
                version = version + 1
            WHERE id = ? AND state = 'pending' AND version = ?
            """,
            (_activity_stamp(conn), _activity_stamp(conn), topic_id, expected),
        ).rowcount
        if changed == 1:
            published = conn.execute(
                "UPDATE posts SET state = 'published' WHERE topic_id = ? AND post_number = 1 AND state = 'pending'",
                (topic_id,),
            ).rowcount
            if published != 1:
                raise ApiError(409, "review_content_unavailable", "待审正文不可用，请先核对数据。")
            reindex_topic(conn, topic_id)
            post_id = conn.execute('SELECT id FROM posts WHERE topic_id=? AND post_number=1', (topic_id,)).fetchone()['id']
            from site_app.publication_notifications import emit_post_publication_notifications
            emit_post_publication_notifications(conn, post_id)
    else:
        changed = conn.execute(
            """
            UPDATE topics SET state = 'needs_revision', review_reason = ?, version = version + 1
            WHERE id = ? AND state = 'pending' AND version = ?
            """,
            (reason, topic_id, expected),
        ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "这份审核已经有了结果，请刷新。")
    topic = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
    _notify(conn, topic["author_id"], "主题审核有了结果。", topic_id, 1, kind='review')
    body = {"topicId": topic_id, "state": topic["state"], "version": topic["version"]}
    _remember(conn, user["forum_user_id"], "review-topic", payload, body)
    audit_store.record(conn, user["forum_user_id"], 'review', action, topic_id, version=topic['version'])
    return body


def _like(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    _require_verified(user)
    if not (1 <= topic_id <= 2**63 - 1 and 1 <= post_number <= 2**63 - 1) or not _public_floor(conn, topic_id, post_number):
        raise ApiError(404, "not_found", "这个楼层不能赞同。")
    desired = payload.get('desired', True)
    if not isinstance(desired, bool):
        raise ApiError(422, 'invalid_field', '请选择赞同或取消赞同。')
    if desired:
        conn.execute(
            "INSERT OR IGNORE INTO likes (user_id, topic_id, post_number) VALUES (?, ?, ?)",
            (user["forum_user_id"], topic_id, post_number),
        )
    else:
        conn.execute(
            "DELETE FROM likes WHERE user_id = ? AND topic_id = ? AND post_number = ?",
            (user["forum_user_id"], topic_id, post_number),
        )
    count = conn.execute(
        "SELECT COUNT(*) FROM likes WHERE topic_id = ? AND post_number = ?",
        (topic_id, post_number),
    ).fetchone()[0]
    return {"liked": desired, "likeCount": count}


def _negative_feedback_available(request: Request) -> None:
    if request.app.state.settings.demo_fixtures and request.headers.get('x-demo-forum', 'ok') == 'down':
        raise ApiError(503, 'forum_unavailable', '讨论暂时不能核对，请稍后再试。')


def _negative_feedback(conn, user, topic_id: int, post_number: int, payload: dict) -> dict:
    _require_verified(user)
    if not (1 <= topic_id <= 2**63 - 1 and 1 <= post_number <= 2**63 - 1) or not _public_floor(conn, topic_id, post_number):
        raise ApiError(404, 'not_found', '这个楼层不可用。')
    desired = payload.get('desired')
    if not isinstance(desired, bool):
        raise ApiError(422, 'invalid_field', '请选择负反馈或撤回负反馈。')
    if desired:
        conn.execute(
            'INSERT INTO post_negative_feedback (user_id,topic_id,post_number,created_at) VALUES (?,?,?,?) '
            'ON CONFLICT(user_id,topic_id,post_number) DO NOTHING',
            (user['forum_user_id'], topic_id, post_number, _now()),
        )
    else:
        conn.execute('DELETE FROM post_negative_feedback WHERE user_id=? AND topic_id=? AND post_number=?',
                     (user['forum_user_id'], topic_id, post_number))
    count = conn.execute('SELECT COUNT(*) FROM post_negative_feedback WHERE topic_id=? AND post_number=?',
                         (topic_id, post_number)).fetchone()[0]
    return {'negativeFeedbackByViewer': desired, 'negativeFeedbackCount': count}


def _my_report_receipts(conn, user) -> list[dict]:
    rows = conn.execute(
        "SELECT id, topic_id, post_number, state FROM reports WHERE reporter_id = ? ORDER BY created_at DESC, id DESC",
        (user["forum_user_id"],),
    ).fetchall()
    states = {"open": "processing", "upheld": "processed", "closed": "processed"}
    return [{"reportId": row["id"], "topicId": row["topic_id"], "postNumber": row["post_number"],
             "status": states.get(row["state"], "unknown")} for row in rows]


def _report(conn, user, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "report", payload)
    if stored:
        return stored
    _require_verified(user)
    topic_id = payload.get("topicId")
    post_number = payload.get("postNumber")
    rule = str(payload.get("ruleCode", "")).strip()
    note = str(payload.get("note", "")).strip()
    post = conn.execute(
        """
        SELECT p.author_id FROM posts p
        JOIN topics t ON t.id = p.topic_id
        JOIN communities c ON c.id = t.community_id
        WHERE p.topic_id = ? AND p.post_number = ? AND p.state = 'published'
          AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
        """,
        (topic_id, post_number),
    ).fetchone()
    if post is None or rule not in {"abuse", "spam", "unverified-batch"} or not note:
        raise ApiError(422, "invalid_field", "请选择公开楼层和举报理由。", {"form": "举报内容不完整。"})
    report_id = "rep-" + secrets.token_hex(4)
    conn.execute(
        """
        INSERT INTO reports (
          id, reporter_id, topic_id, post_number, rule_code, note, state, version, intent_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'open', 1, ?, ?)
        """,
        (report_id, user["forum_user_id"], topic_id, post_number, rule, note, payload["intentId"], _now()),
    )
    body = {"reportId": report_id, "state": "open", "pointsChanged": False}
    _remember(conn, user["forum_user_id"], "report", payload, body)
    return body


def _decide(conn, user, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "decision", payload)
    if stored:
        return stored
    report_id = payload.get("reportId")
    action = payload.get("action")
    reason = str(payload.get("reason", "")).strip()
    report = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    if report is None or action not in {"uphold", "close"} or not reason:
        raise ApiError(422, "invalid_field", "处理决定不完整。", {"form": "请填写决定和理由。"})
    if int(payload.get("expectedVersion", -1)) != report["version"] or report["state"] != "open":
        raise ApiError(409, "version_conflict", "这份举报已经处理过。")
    points = 0 if action == "close" else int(payload.get("pointsDelta", -3))
    if action == "uphold" and points >= 0:
        raise ApiError(422, "invalid_field", "确认成立时分值应为负数。", {"pointsDelta": "请填写扣分。"})
    restriction = payload.get("restrictionKind")
    expiry = payload.get("expiresAt")
    if restriction is not None and restriction != "posting":
        raise ApiError(422, "invalid_field", "不支持该限制类型。")
    if (restriction is not None and action != "uphold") or (expiry is not None and restriction is None):
        raise ApiError(422, "invalid_field", "只有确认成立后才能设置发表限制和期限。")
    if expiry is not None:
        if not isinstance(expiry, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", expiry):
            raise ApiError(422, "invalid_field", "限制期限须使用 UTC 格式，例如 2026-12-01T00:00:00Z。")
        try:
            datetime.strptime(expiry, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise ApiError(422, "invalid_field", "限制期限不是有效时间。")
        if expiry <= _now():
            raise ApiError(422, "invalid_field", "限制期限必须晚于现在。")
    author = conn.execute(
        "SELECT author_id FROM posts WHERE topic_id = ? AND post_number = ?",
        (report["topic_id"], report["post_number"]),
    ).fetchone()
    decision_id = "dec-" + secrets.token_hex(4)
    changed = conn.execute(
        "UPDATE reports SET state = ?, version = version + 1 WHERE id = ? AND state = 'open' AND version = ?",
        ("upheld" if action == "uphold" else "closed", report_id, report["version"]),
    ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "这份举报已经处理过。")
    conn.execute(
        """
        INSERT INTO decisions (
          id, report_id, subject_user_id, actor_id, rule_code, reason, points_delta, action,
          version, appeal_state, restriction_kind, restriction_enabled, expires_at, created_at, intent_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 'none', ?, ?, ?, ?, ?)
        """,
        (
            decision_id,
            report_id,
            author["author_id"],
            user["forum_user_id"],
            report["rule_code"],
            reason,
            points,
            action,
            restriction,
            int(restriction == "posting"),
            expiry,
            _now(),
            payload["intentId"],
        ),
    )
    if points:
        conn.execute(
            "INSERT INTO ledger (id, decision_id, user_id, delta, kind, created_at) VALUES (?, ?, ?, ?, 'decision', ?)",
            (f"led-{decision_id}", decision_id, author["author_id"], points, _now()),
        )
    _notify(conn, author["author_id"], "有一条与你相关的处理结果。", report["topic_id"], report["post_number"])
    reporter_active = conn.execute(
        "SELECT 1 FROM users WHERE forum_user_id = ? AND closed = 0", (report["reporter_id"],)
    ).fetchone()
    if reporter_active:
        _notify(conn, report["reporter_id"], f"你的举报 {report_id} 已处理，请在我的举报中查看。", None, None)
    body = {"decisionId": decision_id, "action": action, "pointsDelta": points, "version": 1}
    _remember(conn, user["forum_user_id"], "decision", payload, body)
    return body


def _appeal(conn, user, payload: dict) -> dict:
    decision_id = str(payload.get("decisionId", ""))
    reason = str(payload.get("reason", "")).strip()
    decision = conn.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
    if decision is None or decision["subject_user_id"] != user["forum_user_id"] or not reason:
        raise ApiError(404, "not_found", "没有可以申诉的决定。")
    existing = conn.execute("SELECT * FROM appeals WHERE decision_id = ?", (decision_id,)).fetchone()
    if existing:
        return {"appealId": existing["id"], "state": existing["state"], "version": existing["version"], "duplicate": True}
    appeal_id = "apl-" + decision_id
    conn.execute(
        """
        INSERT INTO appeals (id, decision_id, appellant_id, reason, state, version, created_at)
        VALUES (?, ?, ?, ?, 'open', 1, ?)
        """,
        (appeal_id, decision_id, user["forum_user_id"], reason, _now()),
    )
    conn.execute("UPDATE decisions SET appeal_state = 'open' WHERE id = ?", (decision_id,))
    return {"appealId": appeal_id, "state": "open", "version": 1, "duplicate": False}


def _review_appeal(conn, user, appeal_id: str, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "review-appeal", payload, target=("appealId", appeal_id))
    if stored:
        return stored
    appeal = conn.execute("SELECT * FROM appeals WHERE id = ?", (appeal_id,)).fetchone()
    decision = None if appeal is None else conn.execute(
        "SELECT * FROM decisions WHERE id = ?",
        (appeal["decision_id"],),
    ).fetchone()
    outcome = payload.get("outcome")
    reason = str(payload.get("reason", "")).strip()
    if appeal is None or decision is None or outcome not in {"uphold", "reverse", "adjust"} or not reason:
        raise ApiError(422, "invalid_field", "复核内容不完整。", {"outcome": "请选择维持、撤销或调整扣分。"})
    if decision["actor_id"] == user["forum_user_id"]:
        raise ApiError(403, "forbidden", "原处理人不能复核这件申诉。")
    expected_version = _form_integer(payload.get("expectedVersion"), "版本")
    if appeal["state"] != "open" or expected_version != appeal["version"]:
        raise ApiError(409, "version_conflict", "这件申诉已经有了结果。")
    adjusted = payload.get("adjustedPointsDelta")
    if outcome == "adjust" and (decision["action"] != "uphold" or decision["points_delta"] >= 0 or
            type(adjusted) is not int or not -2147483648 <= adjusted < 0 or adjusted == decision["points_delta"]):
        raise ApiError(422, "invalid_field", "调整后分值须为不同于原扣分的负整数；完全撤销请选择撤销。")
    changed = conn.execute(
        """
        UPDATE appeals SET state = 'closed', outcome = ?, reviewer_id = ?, review_reason = ?, reviewed_at = ?, version = version + 1
        WHERE id = ? AND state = 'open' AND version = ?
        """,
        (outcome, user["forum_user_id"], reason, _now(), appeal_id, appeal["version"]),
    ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "这件申诉已经有了结果。")
    if outcome == "reverse" and decision["points_delta"]:
        conn.execute(
            """
            INSERT INTO ledger (id, decision_id, user_id, delta, kind, created_at)
            VALUES (?, ?, ?, ?, 'reversal', ?)
            """,
            (
                f"rev-{decision['id']}",
                decision["id"],
                decision["subject_user_id"],
                -decision["points_delta"],
                _now(),
            ),
        )
    if outcome == "adjust":
        conn.execute(
            "INSERT INTO ledger (id, decision_id, user_id, delta, kind, created_at) VALUES (?, ?, ?, ?, 'adjustment', ?)",
            (f"adj-{decision['id']}", decision["id"], decision["subject_user_id"], adjusted - decision["points_delta"], _now()),
        )
    conn.execute(
        "UPDATE decisions SET appeal_state = ? WHERE id = ?",
        ({"reverse": "reversed", "adjust": "adjusted", "uphold": "upheld"}[outcome], decision["id"]),
    )
    _notify(conn, appeal["appellant_id"], "申诉复核有了结果。", None, None)
    body = {"appealId": appeal_id, "outcome": outcome, "version": appeal["version"] + 1}
    if outcome == "adjust":
        body["adjustedPointsDelta"] = adjusted
    _remember(conn, user["forum_user_id"], "review-appeal", payload, body)
    return body


def _fingerprint(payload: dict) -> str:
    raw = str(payload.get("sourceUrl") or payload.get("externalId") or "").strip()
    if not raw:
        raise ApiError(422, "invalid_field", "线索需要来源地址。", {"sourceUrl": "请填写来源地址。"})
    return hashlib.sha256(raw.encode()).hexdigest()


def _lead(conn, payload: dict) -> dict | None:
    row = conn.execute(
        """
        SELECT n.id, n.slug, n.state, n.version
        FROM news n JOIN news_leads l ON l.news_id = n.id
        WHERE l.fingerprint = ?
        """,
        (_fingerprint(payload),),
    ).fetchone()
    if row is None:
        return None
    return {"newsId": row["id"], "slug": row["slug"], "state": row["state"], "version": row["version"]}


def _bind_lead(conn, payload: dict, news_id: str, origin: str) -> None:
    conn.execute(
        "INSERT INTO news_leads (fingerprint, news_id, origin) VALUES (?, ?, ?)",
        (_fingerprint(payload), news_id, origin),
    )


def _submit_news(conn, user, payload: dict, *, allow_problem_refs: bool = True) -> dict:
    if not allow_problem_refs and (payload.get('problemUid') or payload.get('problemUids')):
        raise ApiError(422, 'invalid_field', '没有这个公开问题。', {'problemUid': '问题编号不存在。'})
    stored = _replay(conn, user["forum_user_id"], "submit-news", payload)
    if stored:
        return stored
    existing = _lead(conn, payload)
    if existing:
        body = {**existing, "duplicate": True, "origin": "member"}
    else:
        saved = _save_news(conn, user, payload, None)
        _bind_lead(conn, payload, saved["newsId"], "member")
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_watches'").fetchone():
            from site_app.news_threads import watch
            watch(conn, saved['newsId'], user['forum_user_id'], True)
        body = {**saved, "duplicate": False, "origin": "member"}
    receipt = body
    if not body['duplicate']:
        from site_app.account_export import news_draft_digest
        original = conn.execute("SELECT id AS news_id,slug,title,summary,body,source_name,source_url,"
                                "source_published_on,edition_on,version FROM news WHERE id=?", (body['newsId'],)).fetchone()
        receipt = {**body, '_original_news_sha256': news_draft_digest(original)}
    _remember(conn, user["forum_user_id"], "submit-news", payload, receipt)
    return body


def _ingest_news(conn, user, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "ingest-news", payload)
    if stored:
        return stored
    if payload.get("upstream") == "timeout":
        raise ApiError(503, "upstream_timeout", "新闻来源暂时不能读取，已有稿件仍在。")
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ApiError(422, "invalid_field", "没有可导入的线索。", {"items": "请提供来稿列表。"})
    created = 0
    reused = 0
    ids = []
    for item in items:
        if not isinstance(item, dict):
            raise ApiError(422, "invalid_field", "线索格式无效。", {"items": "每一条都要是稿件。"})
        existing = _lead(conn, item)
        if existing:
            reused += 1
            ids.append(existing["newsId"])
            continue
        saved = _save_news(conn, user, item, None)
        _bind_lead(conn, item, saved["newsId"], "feed")
        created += 1
        ids.append(saved["newsId"])
    body = {"created": created, "reused": reused, "newsIds": ids, "published": 0}
    _remember(conn, user["forum_user_id"], "ingest-news", payload, body)
    return body


def _news_links(conn, payload: dict, current=None):
    if "problemUid" in payload or "problemUids" in payload:
        raw = payload.get("problemUids")
        if raw is None:
            single = str(payload.get("problemUid") or "").strip()
            raw = [single] if single else []
        if isinstance(raw, str):
            raw = [part.strip() for part in raw.split(",") if part.strip()]
        if not isinstance(raw, list):
            raise ApiError(422, "invalid_field", "问题编号格式无效。", {"problemUid": "请填写问题编号。"})
        uids = []
        for uid in raw:
            uid = str(uid).strip()
            if not uid:
                continue
            found = conn.execute("SELECT 1 FROM problems WHERE problem_uid = ?", (uid,)).fetchone()
            if found is None:
                raise ApiError(422, "invalid_field", "没有这个公开问题。", {"problemUid": "问题编号不存在。"})
            uids.append(uid)
        problem_json = json.dumps(uids, ensure_ascii=False)
    else:
        problem_json = current["problem_uids"] if current is not None else "[]"
    if "topicId" in payload or "postNumber" in payload:
        topic_raw = str(payload.get("topicId") or "").strip()
        post_raw = str(payload.get("postNumber") or "").strip()
        if not topic_raw and not post_raw:
            return problem_json, None, None
        if not re.fullmatch(r"[0-9]{1,18}", topic_raw) or not re.fullmatch(r"[0-9]{1,18}", post_raw):
            raise ApiError(422, "invalid_field", "讨论楼层编号无效。", {"topicId": "请填写主题和楼层。"})
        topic_id = int(topic_raw)
        post_number = int(post_raw)
        topic = _public_topic(conn, topic_id)
        post = conn.execute(
            "SELECT 1 FROM posts WHERE topic_id = ? AND post_number = ? AND state = 'published'",
            (topic_id, post_number),
        ).fetchone()
        if topic is None or post is None:
            raise ApiError(422, "invalid_field", "这个楼层还不能关联。", {"postNumber": "请选择公开楼层。"})
        return problem_json, topic_id, post_number
    if current is not None:
        return problem_json, current["topic_id"], current["post_number"]
    return problem_json, None, None


def _news_editor_state(state) -> str:
    return state if isinstance(state, str) and state in NEWS_STATES else "draft"


def _news_editor_redirect(state: str, *, edit: str, notice: str) -> RedirectResponse:
    query = urlencode({"state": state, "edit": edit, "notice": notice})
    return RedirectResponse(f"/staff/news?{query}", status_code=303)


def _staff_news_screen(request: Request, state: str, *, edit: str = "", draft: dict | None = None,
                       preview: bool = False, notice: str = "", message: str = "", status: int = 200,
                       page: int = 1, query: str = ""):
    state = _news_editor_state(state)
    query = query.strip()[:200]
    page_size = 30
    with _db(request) as conn:
        user = _optional_user(conn, request)
        if user is None or "news_editor" not in json.loads(user["roles"]):
            return RedirectResponse("/login?next=/staff/news", status_code=303)
        restriction = news_filter(conn, request)
        total = conn.execute(
            "SELECT COUNT(*) FROM news n WHERE n.state = ? AND instr(lower(n.title), lower(?)) > 0" + restriction,
            (state, query),
        ).fetchone()[0]
        last_page = max(1, (total + page_size - 1) // page_size)
        page = min(max(1, page), last_page)
        items = conn.execute(
            """
            SELECT n.id, n.slug, n.title, n.version, n.source_name,
                   COALESCE(n.updated_at, n.published_at) AS changed_at,
                   COALESCE(n.edition_on, n.source_published_on, date(n.published_at, '+8 hours')) AS archive_on
            FROM news n WHERE n.state = ? AND instr(lower(n.title), lower(?)) > 0
            """ + restriction + """
            ORDER BY archive_on DESC, (n.id LIKE 'arxiv-%'), COALESCE(n.updated_at, n.published_at) DESC, n.id
            LIMIT ? OFFSET ?
            """,
            (state, query, page_size, (page - 1) * page_size),
        ).fetchall()
        edit_id = edit or str((draft or {}).get("newsId") or "")
        check_news_access(conn, request, news_id=edit_id)
        item = conn.execute("SELECT * FROM news WHERE id=?", (edit_id,)).fetchone() if edit_id else None
        if edit_id and item is None and not message:
            message = "没有这篇稿件。"
            status = 404
        if draft is None and item is not None:
            draft = {
                "newsId": item["id"], "expectedVersion": item["version"],
                "title": item["title"], "summary": item["summary"], "body": item["body"],
                "sourceName": item["source_name"], "sourceUrl": item["source_url"],
                "sourcePublishedOn": item["source_published_on"],
                "editionOn": item["edition_on"],
                "problemUids": ", ".join(json.loads(item["problem_uids"])),
                "topicId": item["topic_id"], "postNumber": item["post_number"],
            }
        csrf = user["csrf"]
    draft = draft or {}
    response = _html(request, "staff_news.html", {
        "items": items, "state": state, "states": NEWS_STATES,
        "news_query": query, "news_page": page, "last_news_page": last_page, "news_total": total,
        "draft": draft, "editing_state": item["state"] if item else None,
        "csrf": csrf, "message": message, "preview": preview,
        "preview_source": news_source_href(draft.get("sourceUrl")) if preview else None,
        "notice": {"saved": "稿件已保存。", "published": "新闻已发布。", "withdrawn": "新闻已撤下。"}.get(notice),
    }, status=status)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _news_version_matches(payload: dict, current) -> bool:
    supplied = payload.get("expectedVersion")
    return (isinstance(supplied, str) or type(supplied) is int) and str(supplied) == str(current["version"])


def _save_news(conn, user, payload: dict, news_id: str | None) -> dict:
    title = str(payload.get("title", "")).strip()
    summary = str(payload.get("summary", "")).strip()
    body = str(payload.get("body", "")).strip()
    if not title or not summary or not body:
        raise ApiError(422, "invalid_field", "标题、摘要和正文都要填写。", {"form": "稿件不完整。"})
    if len(title) > 200 or len(summary) > 1000 or len(body) > 50000:
        raise ApiError(422, "invalid_field", "标题、摘要或正文太长，请缩短后保存。")
    if "sourceUrl" in payload:
        value = payload["sourceUrl"]
        if value is not None and (not isinstance(value, str) or (value.strip() and not news_source_href(value.strip()))):
            raise ApiError(422, "invalid_field", "请填写有效的原始来源链接。", {"sourceUrl": "使用 HTTP、HTTPS 或本站来源档案链接。"})
        payload["sourceUrl"] = value.strip() if value else None
    if "sourceName" in payload:
        payload["sourceName"] = str(payload["sourceName"] or "").strip()
    for field, label in (("sourcePublishedOn", "原文发布日期"), ("editionOn", "归档日期")):
        if field in payload:
            value = payload[field]
            try:
                payload[field] = date.fromisoformat(str(value)).isoformat() if value else None
            except ValueError:
                raise ApiError(422, "invalid_field", f"请选择有效的{label}。") from None
    if news_id is None:
        news_id = "news-" + secrets.token_hex(3)
        slug = str(payload.get("slug") or news_id)
        conn.execute(
            """
            INSERT INTO news (
              id, slug, title, summary, body, source_name, source_url, source_published_on, edition_on, byline, published_at,
              state, image_url, problem_uids, topic_id, post_number, version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, 'draft', NULL, ?, ?, ?, 1)
            """,
            (
                news_id,
                slug,
                title,
                summary,
                body,
                payload.get("sourceName"),
                payload.get("sourceUrl"),
                payload.get("sourcePublishedOn"),
                payload.get("editionOn"),
                user["nickname"],
                * _news_links(conn, payload),
            ),
        )
        return {"newsId": news_id, "slug": slug, "state": "draft", "version": 1}
    current = conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
    if current is None:
        raise ApiError(404, "not_found", "没有这篇稿件。")
    if not _news_version_matches(payload, current):
        raise ApiError(409, "version_conflict", "稿件已有新版本，请刷新后核对。")
    loses_source = current["state"] == "published" and (
        not payload.get("sourceName", current["source_name"]) or not payload.get("sourceUrl", current["source_url"])
    )
    previously_verified = _verified_archive_problems(conn) if loses_source else set()
    changed = conn.execute(
        """
        UPDATE news
        SET title = ?, summary = ?, body = ?, source_name = ?, source_url = ?, source_published_on = ?, edition_on = ?, updated_at = ?,
            problem_uids = ?, topic_id = ?, post_number = ?, version = version + 1
        WHERE id = ? AND version = ?
        """,
        (
            title,
            summary,
            body,
            payload.get("sourceName", current["source_name"]),
            payload.get("sourceUrl", current["source_url"]),
            payload.get("sourcePublishedOn", current["source_published_on"]),
            payload.get("editionOn", current["edition_on"]),
            _now(),
            *_news_links(conn, payload, current),
            news_id,
            current["version"],
        ),
    ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "稿件已有新版本，请刷新后核对。")
    from site_app.news_threads import sync
    sync(conn, news_id)
    _notify_changed_archive_problems(conn, previously_verified)
    reindex(conn)
    return {"newsId": news_id, "state": current["state"], "version": current["version"] + 1}


def _publish_news(conn, news_id: str, payload: dict, *, withdraw: bool) -> dict:
    current = conn.execute("SELECT * FROM news WHERE id = ?", (news_id,)).fetchone()
    if current is None:
        raise ApiError(404, "not_found", "没有这篇稿件。")
    if not _news_version_matches(payload, current):
        raise ApiError(409, "version_conflict", "稿件已有新版本，请刷新后核对。")
    if not withdraw and (not current["source_name"] or not news_source_href(current["source_url"])):
        raise ApiError(422, "invalid_field", "发布前请补全来源名称和有效链接。", {"sourceName": "请填写来源。"})
    previously_verified = _verified_archive_problems(conn) if withdraw and current["state"] == "published" else set()
    state = "withdrawn" if withdraw else "published"
    stamp = current["published_at"] or _now()
    changed = conn.execute(
        "UPDATE news SET state = ?, published_at = ?, version = version + 1 WHERE id = ? AND version = ?",
        (state, None if withdraw else stamp, news_id, current["version"]),
    ).rowcount
    if changed != 1:
        raise ApiError(409, "version_conflict", "稿件已有新版本，请刷新后核对。")
    from site_app.news_threads import sync
    sync(conn, news_id, notify_ids=(news_id,) if current['state'] == 'draft' and not withdraw else ())
    _notify_changed_archive_problems(conn, previously_verified)
    reindex(conn)
    return {"newsId": news_id, "state": state, "version": current["version"] + 1}


def _link_problem_discussion(conn, user, uid: str, payload: dict) -> dict:
    if conn.execute("SELECT 1 FROM problems WHERE problem_uid = ?", (uid,)).fetchone() is None:
        raise ApiError(404, "not_found", "没有这个公开问题。")
    values = []
    for field in ("topicId", "postNumber"):
        raw = payload.get(field)
        if isinstance(raw, bool) or not isinstance(raw, (str, int)) or not re.fullmatch(r"[0-9]{1,15}", str(raw)):
            raise ApiError(422, "invalid_field", "请填写有效的讨论和楼层编号。", {field: "请填写正整数。"})
        value = int(raw)
        if value < 1:
            raise ApiError(422, "invalid_field", "请填写有效的讨论和楼层编号。", {field: "请填写正整数。"})
        values.append(value)
    topic_id, post_number = values
    if not _public_floor(conn, topic_id, post_number):
        raise ApiError(404, "not_found", "这个公开讨论楼层不可用。")
    previous = conn.execute(
        "SELECT post_number FROM topic_problems WHERE problem_uid = ? AND topic_id = ?", (uid, topic_id)
    ).fetchone()
    if previous is not None:
        state = conn.execute("SELECT state FROM archive_topic_link_state WHERE problem_uid = ? AND topic_id = ?",
                             (uid, topic_id)).fetchone()
        if state is not None and state["state"] == "withdrawn":
            raise ApiError(409, "link_withdrawn", "该关联已撤回，请查看处理记录后恢复或更正。")
        if previous["post_number"] != post_number:
            raise ApiError(409, "link_conflict", "该讨论已有原关联楼层，请先人工核对。")
        return {"problemUid": uid, "topicId": topic_id, "postNumber": post_number, "created": False}
    conn.execute("INSERT INTO topic_problems (problem_uid, topic_id, post_number) VALUES (?, ?, ?)",
                 (uid, topic_id, post_number))
    conn.execute("INSERT INTO archive_editor_topic_links (problem_uid, topic_id, post_number, actor_id, created_at) "
                 "VALUES (?, ?, ?, ?, ?)", (uid, topic_id, post_number, user["forum_user_id"], _now()))
    return {"problemUid": uid, "topicId": topic_id, "postNumber": post_number, "created": True}


def _archive_link_context(conn, uid: str) -> dict:
    rows = conn.execute(
        "SELECT tp.topic_id, tp.post_number, t.title AS topic_title, COALESCE(st.state, 'visible') AS state, "
        "COALESCE(st.version, 1) AS version FROM topic_problems tp "
        "LEFT JOIN topics t ON t.id=tp.topic_id "
        "LEFT JOIN archive_topic_link_state st ON st.problem_uid=tp.problem_uid AND st.topic_id=tp.topic_id "
        "WHERE tp.problem_uid = ? ORDER BY tp.topic_id", (uid,)
    ).fetchall()
    history = conn.execute(
        "SELECT topic_id, action, old_post_number, new_post_number, actor_id, reason, version, created_at "
        "FROM archive_topic_link_changes WHERE problem_uid = ? ORDER BY id DESC LIMIT 50", (uid,)
    ).fetchall()
    return {"linkRows": [{**dict(row), "intent": _new_intent()} for row in rows],
            "linkHistory": [dict(row) for row in history]}


def _change_problem_discussion(conn, user, uid: str, topic_id: int, payload: dict) -> dict:
    if topic_id < 1 or topic_id > 999999999999999:
        raise ApiError(422, "invalid_field", "讨论编号无效。")
    stored = _replay(conn, user["forum_user_id"], "archive-link-action", payload, target=("problemUid", uid))
    if stored:
        if stored.get("topicId") != topic_id:
            raise ApiError(409, "intent_conflict", "同一请求标识对应了不同目标。")
        return {**stored, "replayed": True}
    if conn.execute("SELECT 1 FROM problems WHERE problem_uid = ?", (uid,)).fetchone() is None:
        raise ApiError(404, "not_found", "没有这个公开问题。")
    action = payload.get("action")
    reason = payload.get("reason")
    raw_version = payload.get("expectedVersion")
    if not isinstance(action, str) or action not in {"withdraw", "restore", "correct"} or not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
        raise ApiError(422, "invalid_field", "请选择处理方式并填写不超过 500 字的原因。")
    if isinstance(raw_version, bool) or not isinstance(raw_version, (str, int)) or not re.fullmatch(r"[0-9]{1,15}", str(raw_version)) or int(raw_version) < 1:
        raise ApiError(422, "invalid_field", "关联版本无效，请刷新后重试。")
    link = conn.execute("SELECT post_number FROM topic_problems WHERE problem_uid = ? AND topic_id = ?",
                        (uid, topic_id)).fetchone()
    if link is None:
        raise ApiError(404, "not_found", "没有这个讨论关联。")
    status = conn.execute("SELECT state, version FROM archive_topic_link_state WHERE problem_uid = ? AND topic_id = ?",
                          (uid, topic_id)).fetchone()
    state, version = (status["state"], status["version"]) if status else ("visible", 1)
    if int(raw_version) != version or (action == "withdraw" and state != "visible") or (action != "withdraw" and state != "withdrawn"):
        raise ApiError(409, "version_conflict", "关联状态已变化，请刷新后核对。")
    old_number = link["post_number"]
    new_number = old_number
    if action == "correct":
        raw_number = payload.get("postNumber")
        if isinstance(raw_number, bool) or not isinstance(raw_number, (str, int)) or not re.fullmatch(r"[0-9]{1,15}", str(raw_number)) or int(raw_number) < 1:
            raise ApiError(422, "invalid_field", "请填写有效的新楼层编号。")
        new_number = int(raw_number)
        if new_number == old_number:
            raise ApiError(422, "invalid_field", "新楼层与原楼层相同，请使用恢复关联。")
    if action != "withdraw" and not _public_floor(conn, topic_id, new_number):
        raise ApiError(404, "not_found", "这个公开讨论楼层不可用。")
    new_state = "withdrawn" if action == "withdraw" else "visible"
    if action == "correct":
        conn.execute("UPDATE topic_problems SET post_number = ? WHERE problem_uid = ? AND topic_id = ?",
                     (new_number, uid, topic_id))
    conn.execute("INSERT INTO archive_topic_link_state (problem_uid, topic_id, state, version) VALUES (?, ?, ?, ?) "
                 "ON CONFLICT(problem_uid, topic_id) DO UPDATE SET state=excluded.state, version=excluded.version",
                 (uid, topic_id, new_state, version + 1))
    conn.execute("INSERT INTO archive_topic_link_changes (problem_uid, topic_id, action, old_post_number, new_post_number, "
                 "actor_id, reason, version, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (uid, topic_id, action, old_number, new_number, user["forum_user_id"], reason.strip(), version + 1, _now()))
    result = {"problemUid": uid, "topicId": topic_id, "postNumber": new_number,
              "state": new_state, "version": version + 1, "replayed": False}
    _remember(conn, user["forum_user_id"], "archive-link-action", payload, result)
    return result


def _add_event(conn, user, uid: str, payload: dict) -> dict:
    stored = _replay(conn, user["forum_user_id"], "add-event", payload, target=("problemUid", uid))
    if stored:
        return stored
    roles = set(json.loads(user["roles"]))
    if "archive_editor" not in roles and "overall_verifier" not in roles:
        raise ApiError(403, "forbidden", "没有档案编辑权限。")
    problem = conn.execute("SELECT * FROM problems WHERE problem_uid = ?", (uid,)).fetchone()
    if problem is None:
        raise ApiError(404, "not_found", "没有这个公开问题。")
    event_type = str(payload.get("eventType", ""))
    precision = str(payload.get("datePrecision", ""))
    occurred = str(payload.get("occurredOn", ""))
    scope = str(payload.get("scope", ""))
    statement_ref = str(payload.get("statementRef", "")).strip()
    source_title = str(payload.get("sourceTitle", "")).strip()
    if payload.get("sourceHref") is not None and not isinstance(payload["sourceHref"], str):
        raise ApiError(422, "invalid_field", "来源地址必须是文字。")
    affects_input = payload.get("affectsOverall")
    if affects_input not in (None, False, True, 0, 1, "", "0", "1"):
        raise ApiError(422, "invalid_field", "总体结论选项无效。")
    affects = 1 if affects_input in (True, 1, "1") else 0
    if event_type not in {"author_claim", "formal_verification", "independent_review", "paper_acceptance", "overall_verification", "retraction"}:
        raise ApiError(422, "invalid_field", "事件类型无效。", {"eventType": "不支持这个类型。"})
    verification = payload.get("verificationStatus") or "submitted"
    if verification not in ("submitted", "accepted"):
        raise ApiError(422, "invalid_field", "核验状态无效。")
    basis_input = payload.get("basisEventIds") or []
    if isinstance(basis_input, str):
        basis_input = [part.strip() for part in basis_input.replace("，", ",").split(",") if part.strip()]
    if not isinstance(basis_input, list) or len(basis_input) > 32 or not all(isinstance(part, str) and part.strip() == part and part for part in basis_input):
        raise ApiError(422, "invalid_field", "依据事件编号无效。")
    if len(set(basis_input)) != len(basis_input) or (basis_input and event_type != "overall_verification"):
        raise ApiError(422, "invalid_field", "只有总体核验可关联不重复的依据事件。")
    if event_type == "overall_verification" and verification == "accepted" and not basis_input:
        raise ApiError(422, "invalid_field", "已接纳的总体核验必须关联同题有效依据。")
    for basis_id in basis_input:
        evidence = conn.execute("""SELECT * FROM events WHERE id = ? AND problem_uid = ? AND is_public = 1
                               AND id NOT IN (SELECT supersedes_id FROM events WHERE problem_uid = ?
                                              AND is_public = 1 AND supersedes_id IS NOT NULL)""",
                                (basis_id, uid, uid)).fetchone()
        if (evidence is None or evidence["scope"] != "overall" or evidence["verification_status"] != "accepted"
                or evidence["event_type"] not in {"formal_verification", "independent_review", "paper_acceptance"}
                or not _basis_source_available(conn, evidence)):
            raise ApiError(422, "invalid_field", "总体核验的依据必须是同题、公开、有效且已接纳的总体证据。")
    if precision not in {"year", "month", "day"} or not source_title or not occurred:
        raise ApiError(422, "invalid_field", "日期、精度和来源都要填写。", {"sourceTitle": "请填写来源。"})
    formats = {"year": (r"\d{4}", "%Y"), "month": (r"\d{4}-\d{2}", "%Y-%m"), "day": (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d")}
    pattern, date_format = formats[precision]
    try:
        if not re.fullmatch(pattern, occurred):
            raise ValueError
        datetime.strptime(occurred, date_format)
    except ValueError:
        raise ApiError(422, "invalid_field", "日期必须有效并与所选精度一致。", {"occurredOn": "请核对日期和精度。"})
    if scope not in {"overall", "special_case"} or not statement_ref:
        raise ApiError(422, "invalid_field", "请填写适用命题并选择有效范围。")
    if affects and event_type not in {"overall_verification", "retraction"}:
        raise ApiError(422, "invalid_field", "作者声明或形式化记录不能自动成为总体核验决定。")
    if affects or event_type == "overall_verification":
        if "overall_verifier" not in roles or scope != "overall":
            raise ApiError(403, "forbidden", "总体结论需要单独的核验权限，并且范围必须是原题。")
        affects = 1
    supersedes = payload.get("supersedesId")
    if event_type == "retraction" and not supersedes:
        raise ApiError(422, "invalid_field", "撤回必须指向已有事件。", {"supersedesId": "请选择要撤回的事件。"})
    if supersedes:
        previous = conn.execute("SELECT problem_uid, event_type, affects_overall, is_public FROM events WHERE id = ?", (supersedes,)).fetchone()
        if previous is None or previous["problem_uid"] != uid or not previous["is_public"]:
            raise ApiError(422, "invalid_field", "更正必须指向同一问题的已有事件。", {"supersedesId": "不能跨题引用。"})
        if previous["affects_overall"] or previous["event_type"] == "overall_verification":
            if "overall_verifier" not in roles or scope != "overall":
                raise ApiError(403, "forbidden", "更正总体核验需要单独的核验权限，并且范围必须是原题。")
            if event_type not in {"overall_verification", "retraction"}:
                raise ApiError(422, "invalid_field", "总体核验只能由总体核验或撤回事件更正。")
            affects = 1
    previous_status = derived_overall(conn, uid)
    event_id = _next_event_id(conn)
    conn.execute(
        """
        INSERT INTO events (
          id, problem_uid, event_type, occurred_on, date_precision, scope, statement_ref,
          source_title, source_href, verification_status, supersedes_id, contributor_handle,
          affects_overall, is_public, basis_event_ids
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            event_id,
            uid,
            event_type,
            occurred,
            precision,
            scope,
            statement_ref,
            source_title,
            payload.get("sourceHref"),
            verification,
            supersedes,
            user["handle"],
            affects,
            json.dumps(basis_input, ensure_ascii=False),
        ),
    )
    conn.execute("INSERT INTO archive_editor_events SELECT * FROM events WHERE id = ?", (event_id,))
    href = payload.get("sourceHref")
    floor = _discussion_source_floor(conn, href) if href else None
    if floor:
        conn.execute("INSERT INTO archive_event_floor_sources (event_id, source_href, topic_id, post_number, post_version) VALUES (?, ?, ?, ?, ?)",
                     (event_id, href, *floor))
    current_status = derived_overall(conn, uid)
    if previous_status == "verified" and current_status != "verified":
        _notify_archive_change(conn, uid)
    status = derived_overall(conn, problem["parent_uid"] or uid)
    if problem["parent_uid"]:
        parent_status = derived_overall(conn, problem["parent_uid"])
    else:
        parent_status = derived_overall(conn, uid)
    body = {
        "eventId": event_id,
        "problemUid": uid,
        "overallStatus": current_status,
        "parentOverallStatus": parent_status if problem["parent_uid"] else status,
    }
    _remember(conn, user["forum_user_id"], "add-event", payload, body)
    audit_store.record(conn, user["forum_user_id"], 'event', 'add', uid, related=event_id,
                       role='overall_verifier' if affects or 'archive_editor' not in roles else 'archive_editor')
    return body


def _block(conn, user, handle: str, enabled: bool) -> dict:
    target = _user_by_handle(conn, handle)
    if target["forum_user_id"] == user["forum_user_id"]:
        raise ApiError(422, "invalid_field", "不能屏蔽自己。", {"handle": "请选择其他用户。"})
    if enabled:
        conn.execute(
            "INSERT OR IGNORE INTO blocks (blocker_id, blocked_id) VALUES (?, ?)",
            (user["forum_user_id"], target["forum_user_id"]),
        )
    else:
        conn.execute(
            "DELETE FROM blocks WHERE blocker_id = ? AND blocked_id = ?",
            (user["forum_user_id"], target["forum_user_id"]),
        )
    return {"handle": handle, "blocked": enabled}


def _close_account(conn, payload: dict, actor) -> dict:
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    confirmation = str(payload.get("confirmation", "")).strip()
    intent = str(payload.get("intentId", ""))
    if not INTENT.match(intent):
        raise ApiError(422, "invalid_field", "请提供稳定的请求标识。", {"intentId": "请求标识无效。"})
    if confirmation != CLOSURE_CONFIRMATION:
        raise ApiError(422, "invalid_field", CLOSURE_EFFECT, {"confirmation": "请填写“注销社区账号”以确认。"})
    user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not _password_ok(password, user["password_hash"]):
        raise ApiError(401, "unauthenticated", "邮箱或密码不正确。")
    if actor is not None and actor["forum_user_id"] != user["forum_user_id"]:
        raise ApiError(403, "forbidden", "只能注销当前登录的账号。")
    existing = conn.execute(
        "SELECT * FROM account_closures WHERE forum_user_id = ?",
        (user["forum_user_id"],),
    ).fetchone()
    actor_id = user['forum_user_id']
    conn.execute("UPDATE user_avatars SET content=NULL, version=CASE WHEN version < 9223372036854775807 "
                 "THEN version+1 ELSE version END WHERE user_id=? AND content IS NOT NULL",
                 (actor_id,))
    # Remove only this account's private choices, never other users' incoming relationships.
    for table, column in (('problem_favorites', 'user_id'), ('problem_notes', 'user_id'),
                          ('paper_favorites', 'user_id'),
                          ('topic_bookmarks', 'user_id'), ('bookmark_groups', 'user_id'),
                          ('community_follows', 'user_id'), ('user_follows', 'user_id'),
                          ('likes', 'user_id'), ('post_negative_feedback', 'user_id'),
                          ('notifications', 'user_id'), ('blocks', 'blocker_id'),
                          ('attachment_uploads', 'actor_id'), ('email_tokens', 'forum_user_id'),
                          ('sessions', 'forum_user_id')):
        conn.execute(f'DELETE FROM {table} WHERE {column} = ?', (actor_id,))
    # 注销后清空本人发出的私信正文并把本人从会话列表隐去；举报快照仍留给站务处理。
    conn.execute('DELETE FROM dm_messages WHERE sender_id = ?', (actor_id,))
    conn.execute("UPDATE dm_participants SET state = 'hidden', last_read_message_id = 0 WHERE user_id = ?", (actor_id,))
    conn.execute('DELETE FROM dm_preferences WHERE user_id = ?', (actor_id,))
    conn.execute('DELETE FROM contact_cases WHERE user_id = ?', (actor_id,))
    from site_app.academic_identity import erase as erase_identity
    erase_identity(conn, actor_id)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='news_subscriptions'").fetchone():
        conn.execute('DELETE FROM news_subscriptions WHERE user_id=?', (actor_id,))
        conn.execute('DELETE FROM news_delivery WHERE user_id=?', (actor_id,))
        conn.execute('DELETE FROM news_mail_tests WHERE user_id=?', (actor_id,))
        conn.execute('DELETE FROM news_mail_log WHERE user_id=?', (actor_id,))
        conn.execute('DELETE FROM news_outbox WHERE user_id=?', (actor_id,))
    from site_app.trial_editions import installed as trial_editions_installed
    if trial_editions_installed(conn):
        conn.execute('DELETE FROM trial_correction_intents WHERE actor=?', (actor_id,))
        conn.execute("""UPDATE reading_corrections SET user_id=NULL,location='',body='',source='',reply='',
            state='withdrawn',revision=revision+1 WHERE user_id=?""", (actor_id,))
        conn.execute("""UPDATE trial_corrections SET user_id=NULL,location='',body='',source='',reply='',
            contact_id=NULL,state='withdrawn',revision=revision+1 WHERE user_id=?""", (actor_id,))
    conn.execute("UPDATE users SET closed=1,bio='',research_areas='[]',roles='[]', "
                 "campus_badge_visible=0,campus_eligible=0,email_verified=0 WHERE forum_user_id=?", (actor_id,))
    if existing:
        return _closure_body(existing, duplicate=True)
    closure_id = "cls-" + secrets.token_hex(8)
    conn.execute(
        "INSERT INTO account_closures (id, forum_user_id, intent_id, created_at) VALUES (?, ?, ?, ?)",
        (closure_id, user["forum_user_id"], intent, _now()),
    )
    row = conn.execute("SELECT * FROM account_closures WHERE id = ?", (closure_id,)).fetchone()
    return _closure_body(row, duplicate=False)


def _closure_body(row, *, duplicate: bool | None = None) -> dict:
    body = {
        "closureId": row["id"],
        "scope": "community-account",
        "wechatUnbindOnly": False,
        "sessionsRevoked": True,
        "effect": CLOSURE_EFFECT,
        "supportEmail": SUPPORT_EMAIL,
    }
    if duplicate is not None:
        body["duplicate"] = duplicate
    return body


def _topic_label(state: str, visibility: str) -> str:
    if state == "published" and visibility == "public":
        return "已公开"
    if state == "published":
        return "未公开"
    return STATE_LABELS.get(state, state)


def _my_posts(conn, user) -> dict:
    topics = conn.execute(
        """
        SELECT t.id, t.title, t.state, t.visibility, t.version, t.review_reason, t.topic_kind, rc.kind AS research_contribution_kind,
               c.visibility AS community_visibility,
               p.source_markdown
        FROM topics t
        JOIN communities c ON c.id = t.community_id
        LEFT JOIN topic_research_contributions rc ON rc.topic_id = t.id
        LEFT JOIN posts p ON p.topic_id = t.id AND p.post_number = 1 AND p.author_id = t.author_id
        WHERE t.author_id = ? ORDER BY t.id
        """,
        (user["forum_user_id"],),
    ).fetchall()
    replies = conn.execute(
        """
        SELECT p.topic_id, p.post_number, p.state, p.source_markdown, p.version,
               t.title AS topic_title, t.state AS topic_state, t.visibility AS topic_visibility,
               c.visibility AS community_visibility, r.reason AS review_reason
        FROM posts p JOIN topics t ON t.id = p.topic_id
        JOIN communities c ON c.id = t.community_id
        LEFT JOIN reply_review_actions r ON r.post_id=p.id AND r.action='return'
        WHERE p.author_id = ? AND p.post_number > 1 ORDER BY p.id
        """,
        (user["forum_user_id"],),
    ).fetchall()
    return {
        "topics": [
            {
                "topicId": row["id"],
                "title": row["title"],
                "topicKind": row["topic_kind"],
                **({'researchContributionKind': row['research_contribution_kind']} if row['research_contribution_kind'] else {}),
                "state": row["state"],
                "visibility": row["visibility"],
                "publiclyListed": row["state"] == "published" and row["visibility"] == "public" and row["community_visibility"] == "public",
                "version": row["version"],
                "reviewReason": row["review_reason"],
                "sourceMarkdown": row["source_markdown"] if row["state"] == "needs_revision" else None,
            }
            for row in topics
        ],
        "replies": [
            {
                "topicId": row["topic_id"],
                "postNumber": row["post_number"],
                "state": row["state"],
                "sourceMarkdown": row["source_markdown"],
                "version": row["version"],
                "topicTitle": row["topic_title"] if row["topic_state"] == "published" and row["topic_visibility"] == "public" and row["community_visibility"] == "public" else "原讨论不可见",
                "publiclyListed": row['state'] == 'published' and row['topic_state'] == 'published' and row['topic_visibility'] == 'public' and row['community_visibility'] == 'public',
                "reviewReason": row["review_reason"] if row["state"] == "returned" else None,
            }
            for row in replies
        ],
    }


def _submission_status(conn, user, kind: str, intent_id: str) -> dict:
    actions = {"topic": "create-topic", "reply": "reply", "revision": "revise", "correction": "correct-post", "report": "report", "news": "submit-news"}
    action = actions.get(kind)
    if action is None:
        raise ApiError(422, "invalid_field", "提交类型无效。", {"kind": "请选择主题、回复、修订、举报或新闻投稿。"})
    if not INTENT.fullmatch(intent_id):
        raise ApiError(422, "invalid_field", "请求标识无效。", {"intentId": "请求标识无效。"})

    intent = conn.execute(
        "SELECT response_json FROM intents WHERE actor_id = ? AND action = ? AND intent_id = ?",
        (user["forum_user_id"], action, intent_id),
    ).fetchone()
    if intent is None:
        return {"found": False}

    original = json.loads(intent["response_json"])
    if kind == 'correction':
        result = {'found': True, 'kind': 'correction', 'correctionId': original['correctionId'],
                  'topicId': original['topicId'], 'postNumber': original['postNumber']}
        current = conn.execute("SELECT c.state,p.version FROM post_corrections c JOIN posts p ON p.id=c.post_id "
                               "WHERE c.id=? AND c.author_id=? AND p.author_id=c.author_id AND p.topic_id=? AND p.post_number=?",
                               (original['correctionId'], user['forum_user_id'], original['topicId'], original['postNumber'])).fetchone()
        if current is None:
            return {**result, 'state': 'unavailable'}
        return {**result, 'state': current['state'], 'version': current['version']}
    if kind == "report":
        return {"found": True, "kind": "report", "reportId": original["reportId"]}
    if kind == "news":
        result = {"found": True, "kind": "news", "newsId": original["newsId"]}
        if isinstance(original.get("duplicate"), bool):
            result["duplicate"] = original["duplicate"]
        return result
    topic_id = int(original["topicId"])
    post_number = int(original.get("postNumber", 1))
    if kind in {"topic", "revision"}:
        current = conn.execute(
            "SELECT t.state, t.version, t.topic_kind, rc.kind AS research_contribution_kind FROM topics t "
            "LEFT JOIN topic_research_contributions rc ON rc.topic_id = t.id WHERE t.id = ? AND t.author_id = ?",
            (topic_id, user["forum_user_id"]),
        ).fetchone()
        if current is None:
            return {"found": False}
        result = {
            "found": True,
            "kind": kind,
            "topicId": topic_id,
            "postNumber": 1,
            "state": current["state"],
            "version": current["version"],
            "submissionId": f"topic-{topic_id}",
        }
        if kind == "topic" and current["topic_kind"] is not None:
            result["topicKind"] = current["topic_kind"]
        if current['research_contribution_kind'] is not None:
            result['researchContributionKind'] = current['research_contribution_kind']
        return result

    current = conn.execute(
        "SELECT id, state, version FROM posts WHERE topic_id = ? AND post_number = ? AND author_id = ?",
        (topic_id, post_number, user["forum_user_id"]),
    ).fetchone()
    if current is None:
        return {"found": False}
    return {
        "found": True,
        "kind": kind,
        "topicId": topic_id,
        "postNumber": post_number,
        "state": current["state"],
        "version": current["version"],
        "submissionId": f"post-{current['id']}",
    }


def _public_profile(conn, handle: str, *, include_contributions: bool = True) -> dict:
    user = _user_by_handle(conn, handle)
    works = conn.execute(
        """
        SELECT t.id, t.title FROM topics t
        JOIN communities c ON c.id = t.community_id
        JOIN posts p ON p.topic_id=t.id AND p.post_number=1
        WHERE t.author_id = ? AND p.anonymous=0 AND t.state = 'published' AND t.visibility = 'public' AND c.visibility = 'public'
        ORDER BY t.id
        """,
        (user["forum_user_id"],),
    ).fetchall() if include_contributions else []
    return {
        "handle": user["handle"],
        "nickname": user["nickname"],
        "bio": user["bio"],
        "researchAreas": json.loads(user["research_areas"]),
        "campusBadge": bool(user["campus_badge_visible"] and user["campus_eligible"]),
        "publicTrustLevel": _level(_net(conn, user["forum_user_id"])),
        "contributions": [{"topicId": row["id"], "title": row["title"]} for row in works],
    }


def _reputation(conn, user, *, include_private: bool) -> dict:
    net = _net(conn, user["forum_user_id"])
    body = {
        "handle": user["handle"],
        "publicTrustLevel": _level(net),
        "netPoints": net,
    }
    if not include_private:
        return body
    rows = conn.execute(
        """
        SELECT d.id, d.reason, d.points_delta, d.appeal_state, d.restriction_kind, d.restriction_enabled, d.expires_at, d.action, d.created_at,
               d.points_delta + COALESCE((SELECT SUM(l.delta) FROM ledger l WHERE l.decision_id = d.id
                   AND l.kind IN ('adjustment', 'reversal')), 0) AS effective_points_delta,
               r.topic_id, r.post_number, a.review_reason, a.reviewed_at
        FROM decisions d
        LEFT JOIN reports r ON r.id = d.report_id
        LEFT JOIN appeals a ON a.decision_id = d.id
        WHERE d.subject_user_id = ?
        ORDER BY d.created_at, d.id
        """,
        (user["forum_user_id"],),
    ).fetchall()
    now = _now()
    body["entries"] = [
        {
            "decisionId": row["id"],
            "reason": row["reason"],
            "pointsDelta": row["points_delta"],
            "effectivePointsDelta": row["effective_points_delta"],
            "appealState": row["appeal_state"],
            "restrictionKind": row["restriction_kind"],
            "restrictionEnforced": bool(row["restriction_enabled"]),
            "expiresAt": row["expires_at"],
            "restrictionActive": _posting_restriction_active(row, now),
            "createdAt": row["created_at"],
            "topicId": row["topic_id"],
            "postNumber": row["post_number"],
            "reviewReason": row["review_reason"],
            "reviewedAt": row["reviewed_at"],
        }
        for row in rows
    ]
    return body


def _visible_notification(conn, user, notification_id: str):
    from site_app.publication_notifications import LEGACY_QUOTE_BODY, VISIBLE_NOTIFICATION_SQL
    visible = conn.execute('SELECT n.* FROM notifications n WHERE n.id=? AND n.user_id=? AND ' + VISIBLE_NOTIFICATION_SQL,
                           (notification_id, user['forum_user_id'], LEGACY_QUOTE_BODY)).fetchone()
    if visible is None:
        raise ApiError(404, "not_found", "没有这条通知。")
    return visible


def _is_reply_review_notification(row):
    event_key = row['event_key']
    return bool(event_key and re.fullmatch(
        r'(?:review:reply:[1-9][0-9]*|review-reply-return:[1-9][0-9]*:[1-9][0-9]*)', event_key)) or (
        event_key is None and row['body'] in (REPLY_REVIEW_LEGACY_BODY, REPLY_RETURN_LEGACY_BODY))


def _review_notification_target(row):
    event_key = row['event_key']
    is_correction = bool(event_key and re.fullmatch(r'review:correction:[1-9][0-9]*', event_key))
    if is_correction or (event_key is None and row['body'] == CORRECTION_REVIEW_LEGACY_BODY):
        return '/account/corrections', '查看我的楼层更正'
    if _is_reply_review_notification(row):
        return '/account/posts#my-replies', '查看我的回复'
    return '/account/posts', '查看我的投稿'


def _mark_read(conn, user, notification_id: str) -> dict:
    _visible_notification(conn, user, notification_id)
    changed = conn.execute(
        "UPDATE notifications SET read_at = COALESCE(read_at, ?) WHERE id = ? AND user_id = ?",
        (_now(), notification_id, user["forum_user_id"]),
    ).rowcount
    if changed != 1:
        raise ApiError(404, "not_found", "没有这条通知。")
    return {"id": notification_id, "read": True}


def _notify(conn, user_id: str, body: str, topic_id, post_number, *, kind: str = 'legacy', event_key: str | None = None) -> None:
    conn.execute(
        """
        INSERT INTO notifications (id, user_id, body, topic_id, post_number, created_at, kind, event_key)
        SELECT ?, ?, ?, ?, ?, ?, ?, ? WHERE EXISTS (
            SELECT 1 FROM users WHERE forum_user_id=? AND closed=0
        )
        """,
        ("ntf-" + secrets.token_hex(4), user_id, body, topic_id, post_number, _now(), kind, event_key, user_id),
    )


def _notify_archive_change(conn, uid: str) -> None:
    for recipient in conn.execute("SELECT forum_user_id, roles FROM users WHERE closed = 0"):
        if "archive_editor" in set(json.loads(recipient["roles"])):
            _notify(conn, recipient["forum_user_id"], f"问题 {uid} 的总体核验依据发生变化，请核对档案。", None, None)


def _verified_archive_problems(conn) -> set[str]:
    rows = conn.execute("""SELECT DISTINCT e.problem_uid FROM events e JOIN problems p ON p.problem_uid = e.problem_uid
        WHERE e.is_public = 1 AND e.event_type = 'overall_verification' AND e.verification_status = 'accepted'""")
    return {row["problem_uid"] for row in rows if derived_overall(conn, row["problem_uid"]) == "verified"}


def _notify_changed_archive_problems(conn, previously_verified: set[str]) -> None:
    for uid in previously_verified:
        if derived_overall(conn, uid) != "verified":
            _notify_archive_change(conn, uid)


def _issue_token(conn, user_id: str, purpose: str) -> None:
    expires = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        "INSERT INTO email_tokens (token, forum_user_id, purpose, expires_at, consumed) VALUES (?, ?, ?, ?, 0)",
        (secrets.token_urlsafe(24), user_id, purpose, expires),
    )


def _replay(conn, actor_id: str, action: str, payload: dict, *, target: tuple[str, object] | None = None):
    intent = str(payload.get("intentId", ""))
    if not INTENT.match(intent):
        raise ApiError(422, "invalid_field", "请提供稳定的请求标识。", {"intentId": "请求标识无效。"})
    digest = _digest(payload)
    row = conn.execute(
        "SELECT body_hash, response_json FROM intents WHERE actor_id = ? AND action = ? AND intent_id = ?",
        (actor_id, action, intent),
    ).fetchone()
    if row is None:
        return None
    if row["body_hash"] != digest:
        raise ApiError(409, "intent_conflict", "同一请求标识对应了不同内容。")
    response = json.loads(row["response_json"])
    if action == 'submit-news':
        response.pop('_original_news_sha256', None)
    if target is not None and response.get(target[0]) != target[1]:
        raise ApiError(409, "intent_conflict", "同一请求标识对应了不同目标。")
    return response


def _remember(conn, actor_id: str, action: str, payload: dict, body: dict) -> None:
    conn.execute(
        """
        INSERT INTO intents (actor_id, action, intent_id, body_hash, response_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (actor_id, action, payload["intentId"], _digest(payload), json.dumps(body, ensure_ascii=False)),
    )


def _digest(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _next_event_id(conn) -> str:
    numbers = []
    for row in conn.execute("SELECT id FROM events UNION SELECT id FROM archive_editor_events"):
        suffix = row["id"][1:]
        if row["id"].startswith("E") and suffix.isdigit():
            numbers.append(int(suffix))
    for row in conn.execute("SELECT body_json FROM archive_snapshot WHERE kind = 'problem' AND withdrawn = 0"):
        document = json.loads(row["body_json"])
        for event in document.get("events") or []:
            event_id = event.get("id") or ""
            if isinstance(event_id, str) and event_id.startswith("E") and event_id[1:].isdigit():
                numbers.append(int(event_id[1:]))
    return f"E{max(numbers, default=0) + 1}"


def _net(conn, user_id: str) -> int:
    base = conn.execute("SELECT trust_base FROM users WHERE forum_user_id = ?", (user_id,)).fetchone()[0]
    extra = conn.execute(
        "SELECT COALESCE(SUM(delta), 0) FROM ledger WHERE user_id = ?",
        (user_id,),
    ).fetchone()[0]
    return int(base) + int(extra)


def _level(net: int) -> str:
    if net >= 10:
        return "普通"
    if net >= 7:
        return "观察"
    return "受限"


def _public_self(user) -> dict:
    return {
        "forumUserId": user["forum_user_id"],
        "handle": user["handle"],
        "nickname": user["nickname"],
        "bio": user["bio"],
        "researchAreas": json.loads(user["research_areas"]),
        "emailVerified": bool(user["email_verified"]),
        "campusEligible": bool(user["campus_eligible"]),
        "campusBadgeVisible": bool(user["campus_badge_visible"]),
        "roles": json.loads(user["roles"]),
    }


def _notification(row) -> dict:
    return {
        "id": row["id"],
        "body": row["body"],
        "topicId": row["topic_id"],
        "postNumber": row["post_number"],
        "read": row["read_at"] is not None,
    }


def _user_by_handle(conn, handle: str):
    row = conn.execute("SELECT * FROM users WHERE handle = ?", (handle,)).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "没有这个用户。")
    return row


def viewer_context(conn, request: Request):
    user = _optional_user(conn, request)
    if user is None:
        return None
    roles = json.loads(user["roles"])
    from site_app.notification_inbox import unread_count
    from site_app.messages import unread_count as unread_messages
    viewer = {
        "nickname": user["nickname"],
        "handle": user["handle"],
        "forumUserId": user["forum_user_id"],
        "roles": roles,
        "emailVerified": bool(user["email_verified"]),
        "moderationUI": "staff" in roles,
        "unreadNotifications": unread_count(conn, user['forum_user_id']),
        "unreadMessages": unread_messages(conn, user['forum_user_id']),
    }
    if getattr(request.app.state, 'trial_release_selection', None):
        from site_app.campus_navigation import navigation
        viewer['campusNav'] = navigation(conn, request, user['forum_user_id'], roles)
    return viewer


def _campus_reply_context(conn, user, context):
    topic_id, number = context['topicId'], context['postNumber']
    topic = _public_topic(conn, topic_id)
    context['topicTitle'] = topic['title'] if topic else ''
    context['replyClosed'] = not topic or topic['reply_locked_at'] is not None
    if not number:
        return
    post = conn.execute("""
        SELECT source_markdown, author_id FROM posts
        WHERE topic_id=? AND post_number=? AND state='published'
    """, (topic_id, number)).fetchone()
    if not topic or not post or not context.get('quoteMeta'):
        context.update(quoteMeta=None, excerpt='', replyClosed=True)
        return
    # An error response can contain a previously valid excerpt. Only redisplay text still visible.
    if context.get('excerpt'):
        reveal = visibility_policy(conn, user, topic_id, post['author_id'])
        parts = visible_quote_segments(conn, post['source_markdown'], reveal, topic_id, number)
        if not any(context['excerpt'] in part for part in parts):
            context.update(excerpt='', quoteChanged=True)
    count, mine = conn.execute("""
        SELECT count(*), max(user_id=?) FROM likes WHERE topic_id=? AND post_number=?
    """, (user['forum_user_id'], topic_id, number)).fetchone()
    context.update(quoteLikes=count, quoteLiked=bool(mine))


def _html(request: Request, name: str, context: dict, status: int = 200):
    context.setdefault("query", "")
    context.setdefault("scope", "all")
    context.setdefault("message", "")
    context.setdefault("supportEmail", SUPPORT_EMAIL)
    context.setdefault("closureEffect", CLOSURE_EFFECT)
    context.setdefault("campusTrial", request.app.state.settings.env == "staging")
    context.setdefault("allowAnyEmail", request.app.state.settings.allow_any_email)
    context.setdefault("demoFixtures", request.app.state.settings.demo_fixtures)
    if name == "login.html":
        context.setdefault("recoveryAvailable", _recovery_available(request.app.state.settings))
    if getattr(request.app.state, 'trial_release_selection', None) and name in {'login.html', 'register.html', 'verify.html'}:
        # Previously printed campus codes point to /register. Direct form links skip the hero.
        context['screen'] = name.removesuffix('.html')
        context['landing'] = (name == 'register.html' and request.method == 'GET'
                              and request.query_params.get('form') != '1')
        name = 'campus_entry.html'
    context.setdefault('followNavSupported', getattr(request.app.state, 'following_enabled', False))
    if name == 'compose.html':
        kinds = getattr(request.app.state, 'research_contributions', {})
        context.setdefault('researchContributionKinds', kinds)
        selected = context.get('researchContributionKind', request.query_params.get('researchContributionKind', ''))
        context['researchContributionKind'] = selected if selected in kinds else ''
    with _db(request) as conn:
        context["viewer"] = viewer_context(conn, request)
        if (name in {'staff.html', 'staff_corrections.html', 'moderation.html'}
                and request.method == 'GET' and status == 200 and getattr(request.app.state, 'trial_release_selection', None)):
            if not context['viewer'] or 'staff' not in context['viewer']['roles']:
                raise ApiError(403, 'forbidden', '没有审核权限。')
            from site_app.campus_review import prepare
            prepare(conn, request, context)
        if getattr(request.app.state, 'trial_release_selection', None) and request.url.path.startswith('/account'):
            from site_app.campus_account import prepare_account
            name = prepare_account(conn, request, name, context)
        if name in {"compose.html", "reply.html"}:
            user = _optional_user(conn, request)
            if user is not None:
                context["writeCsrf"] = user["csrf"]
                if user["email_verified"]:
                    context["imageCsrf"] = user["csrf"]
                if getattr(request.app.state, 'trial_release_selection', None):
                    context['campusEditor'] = True
                    context['composing'] = name == 'compose.html'
                    if not context['composing']:
                        _campus_reply_context(conn, user, context)
    template = 'campus_editor.html' if context.get('campusEditor') else name
    response = _pages.TemplateResponse(request, template, context, status_code=status)
    if context.get('viewer'):
        response.headers['Cache-Control'] = 'private, no-store'
    if name in {"compose.html", "reply.html"}:
        response.headers["Cache-Control"] = "private, no-store" if context.get("writeCsrf") else "no-store"
    return response


def _safe_next(value: str) -> str:
    decoded = value
    for _ in range(8):
        if (not decoded.startswith('/') or decoded.startswith('//') or '\\' in decoded
                or any(ord(char) < 32 or ord(char) == 127 for char in decoded)):
            return '/account'
        next_value = unquote(decoded)
        if next_value == decoded:
            return value
        decoded = next_value
    return '/account'


def _auth_form_fields(payload: dict) -> dict:
    return {key: str(payload.get(key, '')).strip()[:320] for key in ('email', 'handle', 'nickname')}


def _new_intent() -> str:
    return "form-" + secrets.token_hex(8)


def _public_community(conn, slug: str) -> dict:
    row = conn.execute(
        "SELECT id, slug, name FROM communities WHERE slug = ? AND visibility = 'public'",
        (slug,),
    ).fetchone()
    if row is None:
        raise ApiError(404, "not_found", "这个专题不存在或尚未公开。")
    return dict(row)


def _optional_user(conn, request: Request):
    token = _token(request)
    if not token:
        return None
    return conn.execute(
        """
        SELECT u.*, s.token, s.csrf FROM sessions s
        JOIN users u ON u.forum_user_id = s.forum_user_id
        WHERE s.token = ? AND s.expires_at > ?
        """,
        (token, _now()),
    ).fetchone()


def _require_user(conn, request: Request):
    user = _optional_user(conn, request)
    if user is None:
        raise ApiError(401, "unauthenticated", "请先登录。")
    return user


def _require_verified(user) -> None:
    if not user["email_verified"]:
        raise ApiError(403, "email_unverified", "验证邮箱后才能发表。")


def _posting_restriction_active(row, now: str) -> bool:
    return (row["action"] == "uphold" and row["restriction_kind"] == "posting" and bool(row["restriction_enabled"])
            and row["appeal_state"] != "reversed" and (not row["expires_at"] or row["expires_at"] > now))


def _require_posting_allowed(conn, user) -> None:
    rows = conn.execute("SELECT action, restriction_kind, restriction_enabled, appeal_state, expires_at FROM decisions WHERE subject_user_id = ?",
                        (user["forum_user_id"],)).fetchall()
    now = _now()
    if any(_posting_restriction_active(row, now) for row in rows):
        raise ApiError(403, "posting_restricted", "当前账号被限制发表讨论，请在风评页面查看处理结果或提出申诉。")


def _require_role(user, role: str) -> None:
    if role not in set(json.loads(user["roles"])):
        raise ApiError(403, "forbidden", "没有这个操作的权限。")


def _password_ok(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):
        return pilot_mail.password_matches(password, stored)
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        # Malformed stored format (e.g. HX synthetic sentinel) must fail closed.
        return False
    import hmac

    return hmac.compare_digest(hash_password(password, salt).split("$", 1)[1], digest)


def _token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header.split(" ", 1)[1].strip()
    return request.cookies.get("session", "")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _activity_stamp(conn: sqlite3.Connection) -> str:
    return _now()


async def _body(request: Request) -> dict:
    content = request.headers.get("content-type", "")
    if "application/json" in content:
        data = await request.json()
        if not isinstance(data, dict):
            raise ApiError(422, "invalid_field", "请求格式无效。")
        return data
    form = await request.form()
    return dict(form)


@contextmanager
def _db(request: Request):
    from site_app.db import connect

    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
