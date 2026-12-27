"""Campus shared notebook reader and dedicated collaborative Markdown editor."""
from contextlib import closing

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def test_published_notebook_and_private_preview(editions):
    c, _ = editions
    room = pair(c)
    note = room + '/note'
    edit = note + '/edit'
    assert note in visit(c, 'member', room).text
    assert edit in visit(c, 'peer', note).text
    assert visit(c, 'member', note + '/export').status_code == 404
    body = '## 边界条件\n\n$$x^2$$\n\n> 核对边界。\n\n<script>alert(1)</script>\n\n![图](https://example.invalid/x)'
    preview = post(c, 'peer', 'preview', path=note + '/preview', body=body)
    assert preview.status_code == 200 and 'no-store' in preview.headers['cache-control']
    html = preview.json()['html']
    assert 'formula-src' in html and '<blockquote>' in html
    assert '<script>' not in html and '<img' not in html
    assert visit(c, 'peer', room + '/check').json()['revision'] == 0
    assert '边界条件' not in visit(c, 'peer', edit).text
    saved = post(c, 'peer', 'note', path=edit, body=body, revision=0)
    assert saved.status_code == 303 and saved.headers['location'] == note
    published = visit(c, 'member', note)
    assert html in published.text and '/history?version=1' in published.text
    assert 'no-store' in published.headers['cache-control']
    assert 'data-note-editor' not in published.text
    export = visit(c, 'member', note + '/export')
    assert export.text == body and 'no-store' in export.headers['cache-control']
    assert 'attachment' in export.headers['content-disposition']
    assert post(c, 'member', 'preview', path=note + '/preview', body='x'*16001).status_code == 422
    assert post(c, 'member', 'preview', path=note + '/preview', body='x', csrf='peer').status_code == 403
    assert post(c, 'member', 'note', path=edit, body='x', revision=1, csrf='peer').status_code == 403
    assert post(c, 'member', 'dissolve', path=edit).status_code == 422
    assert visit(c, 'member', note).status_code == 200


def test_edit_keeps_personal_draft_and_stale_text_separate(editions):
    c, _ = editions
    room = pair(c)
    note = room + '/note'
    edit = note + '/edit'
    key = post(c, 'peer', 'draft', path=room + '/draft', body='私人草稿', base=0).json()['key']
    assert post(c, 'member', 'note', path=edit, body='已经发布', revision=0).status_code == 303
    for path in (note, note + '/export', room + '/history'):
        assert '私人草稿' not in visit(c, 'peer', path).text
    assert '私人草稿' not in visit(c, 'member', edit).text
    mine = visit(c, 'peer', edit)
    assert 'no-store' in mine.headers['cache-control']
    assert '私人草稿' in mine.text and '已经发布' in mine.text and 'data-merge-check' in mine.text
    for supplied in ('other', key):
        stale = post(c, 'peer', 'note', path=edit, revision=0, body='另一份提交', draftKey=supplied)
        assert stale.status_code == 409 and 'no-store' in stale.headers['cache-control']
        assert '另一份提交' in stale.text and '已经发布' in stale.text
        if supplied != key:
            assert '私人草稿' in stale.text
    assert visit(c, 'peer', note + '/export').text == '已经发布'
    assert post(c, 'peer', 'note', path=edit, body='合并版', draftKey=key, revision=1).status_code == 303
    assert '私人草稿' not in visit(c, 'peer', edit).text
    assert '合并版' in visit(c, 'member', note).text
    assert '已经发布' in visit(c, 'member', room + '/history?version=1').text


def test_notebook_access_tracks_membership_and_release(editions):
    c, out = editions
    assert c.get('/account/spaces/example/note', follow_redirects=False).status_code == 303
    room = create_space(c)
    note = room + '/note'
    befriend(c)
    post(c, 'member', 'note', path=room, revision=0, body='研究内容')
    post(c, 'member', 'invite', path=room)

    def denied(actor):
        for path in (note, note + '/edit', note + '/export'):
            r = visit(c, actor, path)
            assert r.status_code == 404 and '研究内容' not in r.text
        assert post(c, actor, 'preview', path=note + '/preview', body='x').status_code == 404
        assert post(c, actor, 'note', path=note + '/edit', body='x', revision=1).status_code == 404

    denied('staff')
    denied('peer')
    post(c, 'peer', 'join', path=room)
    assert visit(c, 'peer', note).status_code == 200
    post(c, 'member', 'remove', path=room)
    denied('peer')
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    denied('member')
