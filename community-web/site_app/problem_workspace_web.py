"""P49 本人研究笔记网页；写操作复用持久领域层和既有会话保护。"""
from __future__ import annotations

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from site_app.campus_notes import markdown, notebook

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


def _campus(request):
    return bool(getattr(request.app.state, 'trial_release_selection', None))


def install_problem_notes(app: FastAPI) -> None:
    def page(request: Request, *, message='', status=200, create_uid='', create_body='',
             draft_note='', draft_body='', conflict=None, selected_id='', creating=False):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return _private(RedirectResponse('/login?next=/account/notes', status_code=303))
            csrf = user['csrf']
            if _campus(request):
                conn.execute('BEGIN')
                context = notebook(conn, user['forum_user_id'], selected_id=selected_id or draft_note,
                                   creating=creating or bool(create_uid), uid=create_uid,
                                   draft=draft_body if draft_note else create_body if creating else None)
                context.update(csrf=csrf, conflict=conflict, message=message, editing=bool(draft_note))
                return _private(_html(request, 'campus_notes.html', context, status=status))
            notes = _run(conn, lambda: _with_titles(conn, list_notes(conn, user['forum_user_id'])))
        response = _html(request, 'notes.html', {
            'notes': notes, 'csrf': csrf, 'message': message,
            'createUid': create_uid, 'createBody': create_body,
            'draftNote': draft_note, 'draftBody': draft_body, 'conflict': conflict,
        }, status=status)
        return _private(response)

    @app.get('/account/notes')
    def notes_page(request: Request, uid: str = ''):
        return page(request, create_uid=uid[:80])

    @app.get('/account/notes/{note_id}')
    def note_detail(request: Request, note_id: str):
        if not _campus(request):
            raise ApiError(404, 'not_found', '页面不存在。')
        if note_id == 'new':
            return page(request, creating=True)
        return page(request, selected_id=note_id)

    @app.get('/account/notes/{note_id}/export')
    def note_export(request: Request, note_id: str):
        if not _campus(request):
            raise ApiError(404, 'not_found', '页面不存在。')
        with _db(request) as conn:
            actor = _require_user(conn, request)['forum_user_id']
            note = get_note(conn, actor, note_id)
        return _private(Response(note['body'], media_type='text/markdown', headers={
            'Content-Disposition': 'attachment; filename="mathesis-note.md"',
            'X-Content-Type-Options': 'nosniff',
        }))

    @app.post('/account/notes')
    async def note_create_form(request: Request):
        payload = await _body(request)
        verified = False
        try:
            with _db(request) as conn:
                user = _require_user(conn, request)
                _check_staff_csrf(user, payload)
                verified = True
                if _campus(request):
                    payload['body'] = markdown(payload)
                created = _run(conn, lambda: create_note(
                    conn, user['forum_user_id'], str(payload.get('problemUid', '')), payload.get('body'),
                ))
        except ApiError as exc:
            return page(
                request, message=exc.message, status=exc.status,
                creating=True, create_uid=str(payload.get('problemUid', ''))[:80] if verified else '',
                create_body=str(payload.get('body', '')) if verified else '',
            )
        target = '/account/notes'
        if _campus(request):
            target += '/' + created['noteId'] + '#notebook'
        return _private(RedirectResponse(target, status_code=303))

    @app.post('/account/notes/{note_id}')
    async def note_change_form(note_id: str, request: Request):
        payload = await _body(request)
        automatic = _campus(request) and payload.get('action') == 'update' and payload.get('autosave') == '1'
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
                    if _campus(request):
                        payload['body'] = markdown(payload)
                    saved = _run(conn, lambda: update_note(conn, actor, note_id, expected, payload.get('body')))
                    if automatic:
                        return _private(JSONResponse({'revision': saved['revision'], 'updatedAt': saved['updatedAt']}))
                elif action == 'rebase':
                    _run(conn, lambda: rebase_note(conn, actor, note_id, expected))
                elif action == 'delete':
                    def remove():
                        saved = get_note(conn, actor, note_id)
                        if saved['revision'] != expected:
                            raise RevisionConflict(saved, {'body': saved['body']})
                        return delete_note(conn, actor, note_id)
                    _run(conn, remove)
                else:
                    raise ApiError(422, 'invalid_field', '笔记操作无效。')
        except RevisionConflict as exc:
            if automatic:
                return _private(JSONResponse({'revision': exc.note['revision'], 'body': exc.note['body']}, status_code=409))
            return page(
                request, status=409,
                message='笔记已在另一处更新。当前输入尚未保存，请核对最新修订后再提交。',
                draft_note=note_id, draft_body=exc.draft['body'], conflict=exc.note,
            )
        except ApiError as exc:
            if automatic:
                return _private(JSONResponse({'message': exc.message}, status_code=exc.status))
            return page(
                request, message=exc.message, status=exc.status,
                draft_note=note_id if verified and exc.status != 404 else '',
                draft_body=str(payload.get('body', '')) if verified else '',
            )
        target = '/account/notes'
        if _campus(request) and action != 'delete':
            target += '/' + note_id + '#notebook'
        return _private(RedirectResponse(target, status_code=303))
