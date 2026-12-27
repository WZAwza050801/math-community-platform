"""Default-deny candidate boundary for the isolated campus research site.

The role protects the current candidate set, not a per-object publication policy.
Disabling the role guard closes candidate reads instead of making them public.
"""
from __future__ import annotations

import json


def enabled(request) -> bool:
    state = request.app.state
    return bool(getattr(state, 'internal_archive', False)
                and getattr(state, 'research_access_mode', None) == 'campus')


def may_review_candidates(conn, request) -> bool:
    if not enabled(request):
        return True
    if not getattr(request.app.state, 'research_role_guard', True):
        return False
    from site_app.writes import _optional_user
    user = _optional_user(conn, request)
    release_mode = getattr(request.app.state, 'trial_release_selection', None)
    if user is None or user['closed'] or not user['email_verified'] or (not release_mode and not user['campus_eligible']):
        return False
    try:
        roles = json.loads(user['roles'])
    except (ValueError, TypeError):
        return False
    return isinstance(roles, list) and 'archive_editor' in roles


def may_read_candidates(conn, request) -> bool:
    if not enabled(request):
        return True
    if not getattr(request.app.state, 'research_role_guard', True):
        return False
    if getattr(request.app.state, 'campus_trial_members', False):
        from site_app.writes import _optional_user
        user = _optional_user(conn, request)
        if (not user or user['closed'] or not user['email_verified']
                or (not request.app.state.settings.allow_any_email and not user['campus_eligible'])):
            return False
        selected = request.app.state.campus_trial_uids
        if getattr(request.app.state, 'trial_release_selection', None):
            released = frozenset(row[0] for row in conn.execute('SELECT uid FROM trial_releases'))
            if released != selected:
                from site_app.expert_store import extensions
                state = request.app.state
                if not getattr(state, 'expert_index', None):
                    return False
                selected = selected | extensions(conn, selected, state.expert_index, state.expert_snapshot)
                if released != selected:
                    return False
        return (frozenset(row[0] for row in conn.execute('SELECT problem_uid FROM problems')) == selected
                and frozenset(row[0] for row in conn.execute('SELECT uid FROM research_meta')) == selected)
    return may_review_candidates(conn, request)


def check_news_access(conn, request, payload=None, *, news_id=None) -> None:
    """Deny unapproved problem references without revealing whether IDs exist."""
    if may_read_candidates(conn, request):
        return
    from site_app.errors import ApiError
    if news_id:
        row = conn.execute('SELECT problem_uids FROM news WHERE id=?', (news_id,)).fetchone()
        if row is not None:
            try:
                refs = json.loads(row['problem_uids'])
            except (ValueError, TypeError):
                refs = None
            if not isinstance(refs, list) or refs:
                raise ApiError(404, 'not_found', '没有这篇稿件。')
    if not isinstance(payload, dict):
        return
    items = payload.get('items')
    candidates = [payload] + (items if isinstance(items, list) else [])
    if any(isinstance(item, dict) and (item.get('problemUid') or item.get('problemUids')) for item in candidates):
        raise ApiError(422, 'invalid_field', '没有这个公开问题。', {'problemUid': '问题编号不存在。'})


def news_filter(conn, request) -> str:
    """SQL fragment for an existing fixed alias `n`, hiding linked or invalid drafts."""
    if may_read_candidates(conn, request):
        return ''
    return (" AND CASE WHEN json_valid(n.problem_uids) THEN CASE "
            "WHEN json_type(n.problem_uids)='array' THEN json_array_length(n.problem_uids)=0 "
            "ELSE 0 END ELSE 0 END")
