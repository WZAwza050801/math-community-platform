"""W8-12 二级标签：一层父标签 + 一层子标签，父子关系由服务端校验。

规则（先定再开放）：
- 标签树最多两层：根标签无 parent，子标签必须指向一个根标签；不允许孙层。
- 话题只能挂「一个根 + 它的一个直接子标签」，或只挂一个根；不能跨根混挂。
- 旧话题不挂标签时渲染与原来完全一致，`topic_kind` / `highlight` 等旧字段不变，不迁移、不改写。
- 已停用的标签（retired）不再接受新挂载，但历史挂载照旧显示，避免旧内容突然「丢标签」。
- 只有站务能改标签树和话题挂载；普通用户看到的是只读结果。
- 标签全站共用一份，slug 只允许小写字母、数字与连字符，长度 1–40。
"""

import re

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse

from site_app import audit_store
from site_app.errors import ApiError
from site_app.writes import _body, _check_staff_csrf, _db, _html, _optional_user, _require_user, _now

TAXONOMY_SCHEMA = """
CREATE TABLE IF NOT EXISTS taxonomy_terms (
  slug TEXT PRIMARY KEY,
  parent_slug TEXT REFERENCES taxonomy_terms(slug),
  name TEXT NOT NULL,
  sort_order INTEGER NOT NULL DEFAULT 0,
  retired INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS topic_taxonomy (
  topic_id INTEGER NOT NULL REFERENCES topics(id),
  slug TEXT NOT NULL REFERENCES taxonomy_terms(slug),
  PRIMARY KEY (topic_id, slug)
);
"""

SLUG = re.compile(r'^[a-z0-9-]{1,40}$')
MAX_NAME = 40
MAX_DEPTH = 2


def _require_staff(user) -> None:
    roles = set()
    try:
        import json
        roles = set(json.loads(user['roles']))
    except (TypeError, ValueError):
        roles = set()
    if 'staff' not in roles:
        raise ApiError(403, 'forbidden', '只有站务可以维护标签。')


def terms(conn) -> list[dict]:
    """返回完整标签树（两层），按 sort_order、slug 排序。"""
    rows = conn.execute(
        'SELECT slug,parent_slug,name,sort_order,retired FROM taxonomy_terms ORDER BY sort_order,slug'
    ).fetchall()
    by_slug = {row['slug']: {'slug': row['slug'], 'parent': row['parent_slug'], 'name': row['name'],
                             'sortOrder': row['sort_order'], 'retired': bool(row['retired']),
                             'children': []} for row in rows}
    roots = []
    for item in by_slug.values():
        parent = by_slug.get(item['parent']) if item['parent'] else None
        if item['parent'] and parent is None:
            # 父标签被删后遗留的孤儿标签按根处理，避免整棵树消失。
            item['parent'] = None
            roots.append(item)
        elif parent is not None:
            parent['children'].append(item)
        else:
            roots.append(item)
    return roots


def create_term(conn, *, slug: str, name: str, parent: str, sort_order: int = 0) -> dict:
    """建标签。父必须是已存在的根标签；不存在的父、三层嵌套一律拒绝。"""
    if not SLUG.fullmatch(slug or ''):
        raise ApiError(422, 'invalid_field', '标签标识只能用小写字母、数字和连字符，最多 40 个字符。')
    if not (name or '').strip():
        raise ApiError(422, 'invalid_field', '标签名称不能为空。')
    if len(name.strip()) > MAX_NAME:
        raise ApiError(422, 'invalid_field', f'标签名称最多 {MAX_NAME} 个字符。')
    if conn.execute('SELECT 1 FROM taxonomy_terms WHERE slug=?', (slug,)).fetchone():
        raise ApiError(409, 'conflict', '这个标签标识已存在。')
    if parent:
        if not SLUG.fullmatch(parent):
            raise ApiError(422, 'invalid_field', '父标签标识无效。')
        row = conn.execute('SELECT parent_slug FROM taxonomy_terms WHERE slug=?', (parent,)).fetchone()
        if row is None:
            raise ApiError(422, 'invalid_field', '父标签不存在，请先创建父标签。')
        if row['parent_slug']:
            raise ApiError(422, 'invalid_field', f'标签最多 {MAX_DEPTH} 层，不能挂在子标签下。')
    else:
        parent = ''
    conn.execute(
        'INSERT INTO taxonomy_terms (slug,parent_slug,name,sort_order,retired,created_at) VALUES (?,?,?,?,0,?)',
        (slug, parent or None, name.strip(), int(sort_order), _now()),
    )
    return {'slug': slug, 'parent': parent or None, 'name': name.strip()}


def set_retired(conn, slug: str, retired: bool) -> None:
    if conn.execute('SELECT 1 FROM taxonomy_terms WHERE slug=?', (slug,)).fetchone() is None:
        raise ApiError(404, 'not_found', '没有这个标签。')
    conn.execute('UPDATE taxonomy_terms SET retired=? WHERE slug=?', (1 if retired else 0, slug))


def assign(conn, topic_id: int, parent: str, child: str) -> dict:
    """给话题挂一层标签。parent/child 都为空表示清空。返回里同时带 slug 与显示名。"""
    if conn.execute('SELECT 1 FROM topics WHERE id=?', (topic_id,)).fetchone() is None:
        raise ApiError(404, 'not_found', '没有这个话题。')
    parent, child = (parent or '').strip(), (child or '').strip()
    if not parent and not child:
        conn.execute('DELETE FROM topic_taxonomy WHERE topic_id=?', (topic_id,))
        return {'parent': None, 'child': None}
    for slug in (parent, child):
        if slug and not SLUG.fullmatch(slug):
            raise ApiError(422, 'invalid_field', '标签标识无效。')
    if child and not parent:
        raise ApiError(422, 'invalid_field', '选择子标签时必须同时给出父标签。')
    root = conn.execute('SELECT parent_slug,retired,name FROM taxonomy_terms WHERE slug=?', (parent,)).fetchone()
    if root is None:
        raise ApiError(422, 'invalid_field', '父标签不存在。')
    if root['parent_slug']:
        raise ApiError(422, 'invalid_field', '父标签必须是根标签。')
    if root['retired']:
        raise ApiError(422, 'invalid_field', '这个父标签已停用，不能再挂新话题。')
    child_name = None
    if child:
        if child == parent:
            raise ApiError(422, 'invalid_field', '子标签不能与父标签相同。')
        row = conn.execute('SELECT parent_slug,retired,name FROM taxonomy_terms WHERE slug=?', (child,)).fetchone()
        if row is None:
            raise ApiError(422, 'invalid_field', '子标签不存在。')
        if row['parent_slug'] != parent:
            raise ApiError(422, 'invalid_field', '子标签不属于所选的父标签。')
        if row['retired']:
            raise ApiError(422, 'invalid_field', '这个子标签已停用，不能再挂新话题。')
        child_name = row['name']
    conn.execute('DELETE FROM topic_taxonomy WHERE topic_id=?', (topic_id,))
    conn.execute('INSERT INTO topic_taxonomy (topic_id,slug) VALUES (?,?)', (topic_id, parent))
    if child:
        conn.execute('INSERT INTO topic_taxonomy (topic_id,slug) VALUES (?,?)', (topic_id, child))
    return {'parent': parent, 'parentName': root['name'],
            'child': child or None, 'childName': child_name}


def topic_tags(conn, topic_id: int) -> dict | None:
    """读某话题的标签：{parent: {slug,name}, child: {...}|None}；没挂标签返回 None。"""
    rows = conn.execute(
        'SELECT t.slug,t.name,t.parent_slug FROM topic_taxonomy tt '
        'JOIN taxonomy_terms t ON t.slug=tt.slug WHERE tt.topic_id=? ORDER BY t.sort_order,t.slug',
        (topic_id,),
    ).fetchall()
    if not rows:
        return None
    parent = next((row for row in rows if not row['parent_slug']), None)
    if parent is None:
        child = next((row for row in rows if row['parent_slug']), None)
        if child is None:
            return None
        # 历史数据只剩子标签：向上补出父标签，显示仍完整。
        root = conn.execute('SELECT slug,name FROM taxonomy_terms WHERE slug=?', (child['parent_slug'],)).fetchone()
        if root is None:
            return None
        return {'parent': {'slug': root['slug'], 'name': root['name']}, 'child': {'slug': child['slug'], 'name': child['name']}}
    child = next((row for row in rows if row['parent_slug'] == parent['slug']), None)
    return {
        'parent': {'slug': parent['slug'], 'name': parent['name']},
        'child': {'slug': child['slug'], 'name': child['name']} if child else None,
    }


def tags_for_topics(conn, topic_ids: list[int]) -> dict[int, dict]:
    """批量读，避免列表页 N+1。"""
    wanted = list(dict.fromkeys(int(i) for i in topic_ids))
    if not wanted:
        return {}
    marks = ','.join('?' * len(wanted))
    rows = conn.execute(
        f'SELECT tt.topic_id,t.slug,t.name,t.parent_slug FROM topic_taxonomy tt '
        f'JOIN taxonomy_terms t ON t.slug=tt.slug WHERE tt.topic_id IN ({marks}) ORDER BY t.sort_order,t.slug',
        wanted,
    ).fetchall()
    grouped: dict[int, list] = {}
    for row in rows:
        grouped.setdefault(row['topic_id'], []).append(row)
    result = {}
    for topic_id, items in grouped.items():
        parent = next((row for row in items if not row['parent_slug']), None)
        child = next((row for row in items if row['parent_slug']), None)
        if parent is None and child is not None:
            root = conn.execute('SELECT slug,name FROM taxonomy_terms WHERE slug=?', (child['parent_slug'],)).fetchone()
            if root is None:
                continue
            result[topic_id] = {'parent': {'slug': root['slug'], 'name': root['name']},
                                'child': {'slug': child['slug'], 'name': child['name']}}
        elif parent is not None:
            result[topic_id] = {'parent': {'slug': parent['slug'], 'name': parent['name']},
                                'child': {'slug': child['slug'], 'name': child['name']} if child else None}
    return result


def install_taxonomy(app: FastAPI) -> None:
    @app.get('/staff/taxonomy')
    def taxonomy_page(request: Request, message: str = '', topic: str = ''):
        with _db(request) as conn:
            user = _optional_user(conn, request)
            if user is None:
                return RedirectResponse('/login?next=/staff/taxonomy', status_code=303)
            try:
                _require_staff(user)
            except ApiError as exc:
                # 非站务只看到一句拒绝，不渲染可编辑的表单（表单对他们本来也提交不了）。
                response = _html(request, 'error.html', {
                    'message': exc.message, 'error_status': exc.status,
                }, status=exc.status)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            tree = terms(conn)
            roots = [item for item in tree if not item['retired']]
            topic_rows = []
            if topic.strip():
                if re.fullmatch(r'[1-9][0-9]{0,18}', topic.strip()):
                    topic_rows = conn.execute(
                        'SELECT id,title,topic_kind FROM topics WHERE id=?', (int(topic.strip()),)
                    ).fetchall()
                else:
                    topic_rows = conn.execute(
                        'SELECT id,title,topic_kind FROM topics WHERE title LIKE ? ORDER BY id DESC LIMIT 20',
                        ('%' + topic.strip() + '%',),
                    ).fetchall()
            selected = topic_tags(conn, topic_rows[0]['id']) if len(topic_rows) == 1 else None
            context = {
                'tree': tree, 'roots': roots, 'csrf': user['csrf'], 'message': message,
                'topics': [dict(row) for row in topic_rows], 'topicQuery': topic,
                'selectedTopic': dict(topic_rows[0]) if len(topic_rows) == 1 else None,
                'selectedTags': selected,
            }
        response = _html(request, 'taxonomy_admin.html', context)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @app.post('/staff/taxonomy/terms')
    async def create_term_form(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_staff(user)
            _check_staff_csrf(user, payload)
            slug = str(payload.get('slug', '')).strip().lower()
            created = create_term(
                conn, slug=slug, name=str(payload.get('name', '')),
                parent=str(payload.get('parent', '')).strip().lower(),
                sort_order=_int_or_zero(payload.get('sortOrder')),
            )
            audit_store.record(conn, user['forum_user_id'], 'tag', 'create', slug)
        return RedirectResponse(
            '/staff/taxonomy?message=' + _quote(f'已创建标签「{created["name"]}」。'), status_code=303)

    @app.post('/staff/taxonomy/retire')
    async def retire_term_form(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_staff(user)
            _check_staff_csrf(user, payload)
            slug = str(payload.get('slug', '')).strip().lower()
            retired = str(payload.get('retired', '')).lower() in {'1', 'on', 'true'}
            set_retired(conn, slug, retired)
            audit_store.record(conn, user['forum_user_id'], 'tag', 'retire' if retired else 'restore', slug)
        return RedirectResponse(
            '/staff/taxonomy?message=' + _quote('已停用标签。' if retired else '已恢复标签。'), status_code=303)

    @app.post('/staff/taxonomy/assign')
    async def assign_form(request: Request):
        payload = await _body(request)
        with _db(request) as conn:
            user = _require_user(conn, request)
            _require_staff(user)
            _check_staff_csrf(user, payload)
            raw_topic = str(payload.get('topicId', '')).strip()
            if not re.fullmatch(r'[1-9][0-9]{0,18}', raw_topic):
                raise ApiError(422, 'invalid_field', '话题编号无效。')
            assigned = assign(
                conn, int(raw_topic),
                str(payload.get('parent', '')).strip().lower(),
                str(payload.get('child', '')).strip().lower(),
            )
            topic_id = int(raw_topic)
            audit_store.record(conn, user['forum_user_id'], 'tag_topic', 'assign' if assigned['parent'] else 'clear',
                               topic_id, related=assigned['child'] or assigned['parent'])
        label = '已清空话题标签。' if not assigned['parent'] else (
            f'已设为「{assigned["parentName"]}」' +
            (f' / 「{assigned["childName"]}」' if assigned['child'] else '') + '。')
        return RedirectResponse(
            f'/staff/taxonomy?topic={topic_id}&message=' + _quote(label), status_code=303)


def _int_or_zero(value) -> int:
    try:
        return max(0, min(9999, int(str(value).strip() or 0)))
    except (TypeError, ValueError):
        return 0


def _quote(text: str) -> str:
    from urllib.parse import quote
    return quote(text, safe='')
