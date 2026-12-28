"""Private notebook on a disposable campus trial."""
from contextlib import closing

from site_app.db import connect
from test_trial_corrections import editions


BASE = '/account/notes'


def create(c, body='## 先看双泡\n\n$$x^2$$\n\n> 核对边界。'):
    c.cookies.set('session', 'member')
    response = c.post(BASE, data={'csrf': 'member', 'problemUid': 'a', 'subject': '边界计数', 'body': body},
                      follow_redirects=False)
    assert response.status_code == 303
    return response.headers['location'].split('#')[0]


def test_private_notebook_routes_and_export(editions):
    c, _ = editions
    assert c.get(BASE, follow_redirects=False).status_code == 303
    c.cookies.set('session', 'member')
    page = c.get(BASE)
    assert '暂无研究笔记' in page.text and 'data-note-create' in page.text
    assert 'value="a" selected' in c.get(BASE + '?uid=a').text
    assert 'value="b"' not in c.get(BASE + '/new').text
    path = create(c)
    assert path.startswith(BASE + '/note-')
    for url in [BASE, path]:
        page = c.get(url)
        assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
        assert '边界计数' in page.text and 'href="/problems/a"' in page.text
        assert 'class="formula-src">x^2' in page.text and '<blockquote>' in page.text
        assert 'href="' + path + '#notebook"' in page.text
    export = c.get(path + '/export')
    assert 'attachment;' in export.headers['content-disposition'] and 'no-store' in export.headers['cache-control']
    assert export.text.startswith('# 边界计数\n## 先看双泡')
    assert 'data-note-create' in c.get(BASE + '/new').text
    for actor in ['peer', 'staff']:
        c.cookies.set('session', actor)
        assert '边界计数' not in c.get(BASE).text
        for url in [path, path + '/export']:
            response = c.get(url)
            assert response.status_code == 404 and '边界计数' not in response.text
        for key, code in [(actor, 404), ('member', 403)]:
            response = c.post(path, data=dict(action='update', body='越权', expectedRevision=1, csrf=key, autosave=1))
            assert response.status_code == code and '边界计数' not in response.text


def test_autosave_conflict_and_revision_bound_removal(editions):
    c, _ = editions
    path = create(c)
    data = dict(csrf='member', expectedRevision=1, body='新版本', action='update', autosave=1)
    ok = c.post(path, data=data)
    assert ok.json()['revision'] == 2 and 'no-store' in ok.headers['cache-control']
    conflict = c.post(path, data={**data, 'body': '旧页面'})
    assert conflict.status_code == 409 and conflict.json() == {'revision': 2, 'body': '新版本'}
    data.pop('autosave')
    conflict = c.post(path, data={**data, 'body': '手工草稿'})
    assert conflict.status_code == 409 and '手工草稿' in conflict.text and '新版本' in conflict.text
    data['action'] = 'delete'
    assert c.post(path, data=data).status_code == 409
    assert c.get(path + '/export').text == '新版本'
    assert c.post(path, data={**data, 'expectedRevision': 2}, follow_redirects=False).status_code == 303
    assert c.get(path).status_code == 404


def test_escaped_markup_and_withdrawal(editions):
    c, out = editions
    path = create(c, '<script>alert(1)</script>\n\n![图](https://example.invalid/remote.png)')
    page = c.get(path)
    assert '<script>alert(1)</script>' not in page.text and 'src="https://example.invalid/remote.png"' not in page.text
    assert '查看图片' in page.text
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert '题目当前不可读' in c.get(path).text and 'href="/problems/a"' not in c.get(path).text
    assert c.post(path, data=dict(csrf='member', action='update', expectedRevision=1, body='撤回后编辑')).status_code == 200
    assert c.get(path + '/export').text == '撤回后编辑'
    assert c.post(BASE, data=dict(csrf='member', problemUid='a', body='不可读')).status_code == 404
