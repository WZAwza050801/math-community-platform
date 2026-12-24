"""P49 本人研究笔记网页；写操作复用持久领域层和既有会话保护。"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from site_app.errors import ApiError
from site_app.problem_workspace import (
    RevisionConflict, create_note, delete_note, get_note, list_notes,
    rebase_note, update_note,
)
from site_app.writes import _body, _check_staff_csrf, _db, _html, _optional_user, _require_user, _run


def _revision(payload: dict) -> int:
    try:
        value = int(str(payload.get('expectedRevision', '')))
    except (TypeError, ValueError) as exc:
        raise ApiError(422, 'invalid_field', '笔记修订号无效，请刷新后重试。') from exc
    if value < 1:
        raise ApiError(422, 'invalid_field', '笔记修订号无效，请刷新后重试。')
    return value


def _with_titles(conn, notes: list[dict]) -> list[dict]:
    for note in notes:
        if note['sourceAvailable']:
            problem = conn.execute(
                'SELECT title FROM problems WHERE problem_uid=?', (note['problemUid'],),
            ).fetchone()
            note['title'] = problem['title'] if problem is not None else note['problemUid']
    return notes


def _private(response):
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def install_problem_notes(app: FastAPI) -> None:
    def page(request: Request, *, message='', status=200, create_uid='', create_body='',
             draft_note='', draft_body='', conflict=None):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return _private(RedirectResponse('/login?next=/account/notes', status_code=303))
            notes = _run(conn, lambda: _with_titles(conn, list_notes(conn, user['forum_user_id'])))
            csrf = user['csrf']
        response = _html(request, 'notes.html', {
            'notes': notes, 'csrf': csrf, 'message': message,
            'createUid': create_uid, 'createBody': create_body,
            'draftNote': draft_note, 'draftBody': draft_body, 'conflict': conflict,
        }, status=status)
        return _private(response)

    @app.get('/account/notes')
    def notes_page(request: Request, uid: str = ''):
        return page(request, create_uid=uid[:80])

    @app.post('/account/notes')
    async def note_create_form(request: Request):
        payload = await _body(request)
        verified = False
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                verified = True
                _run(conn, lambda: create_note(
                    conn, user['forum_user_id'], str(payload.get('problemUid', '')), payload.get('body'),
                ))
        except ApiError as exc:
            return page(
                request, message=exc.message, status=exc.status,
                create_uid=str(payload.get('problemUid', ''))[:80] if verified else '',
                create_body=str(payload.get('body', '')) if verified else '',
            )
        return _private(RedirectResponse('/account/notes', status_code=303))

    @app.post('/account/notes/{note_id}')
    async def note_change_form(note_id: str, request: Request):
        payload = await _body(request)
        verified = False
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                verified = True
                actor = user['forum_user_id']
                action = payload.get('action')
                expected = _revision(payload)
                if action == 'update':
                    _run(conn, lambda: update_note(conn, actor, note_id, expected, payload.get('body')))
                elif action == 'rebase':
                    _run(conn, lambda: rebase_note(conn, actor, note_id, expected))
                elif action == 'delete':
                    def remove():
                        get_note(conn, actor, note_id)
                        return delete_note(conn, actor, note_id)
                    _run(conn, remove)
                else:
                    raise ApiError(422, 'invalid_field', '笔记操作无效。')
        except RevisionConflict as exc:
            return page(
                request, status=409,
                message='笔记已在另一处更新。当前输入尚未保存，请核对最新修订后再提交。',
                draft_note=note_id, draft_body=exc.draft['body'], conflict=exc.note,
            )
        except ApiError as exc:
            return page(
                request, message=exc.message, status=exc.status,
                draft_note=note_id if verified else '',
                draft_body=str(payload.get('body', '')) if verified else '',
            )
        return _private(RedirectResponse('/account/notes', status_code=303))
