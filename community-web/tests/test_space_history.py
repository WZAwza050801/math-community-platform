"""Private space notebook history and comparison across published revisions."""
import re
from contextlib import closing

from site_app.db import connect
from site_app.space_collaboration import differences, display_diff
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def test_compare_published_snapshots(editions):
    c, _ = editions
    room = pair(c)
    path = room + '/compare'
    assert '至少需要两个' in visit(c, 'peer', path).text
    first = '边界计两次\n\n$$\nx^2\n$$\n\n<script>alert(0)</script>'
    second = first.replace('两', '一')
    assert post(c, 'member', 'note', path=room, revision=0, body=first).status_code == 303
    assert '至少需要两个' in visit(c, 'member', path).text
    assert post(c, 'peer', 'note', path=room, revision=1, body=second).status_code == 303
    assert post(c, 'member', 'draft', path=room+'/draft', base=2, body='未公开的推导').status_code == 200
    page = visit(c, 'member', path)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert '版本对比' in page.text and '共同公式' in page.text and 'class="formula-src">x^2' in page.text
    assert '$' not in page.text and page.text.count('href="#sh-formula-1"') == 2
    assert '<del>两</del>' in page.text and '<ins>一</ins>' in page.text
    assert '&lt;script&gt;' in page.text and '<script>alert' not in page.text
    assert '未公开的推导' not in page.text and '未公开的推导' not in visit(c, 'peer', path).text
    assert path in visit(c, 'member', room+'/note').text
    assert path + '?left=1&amp;right=2' in visit(c, 'peer', room+'/history?version=1').text
    assert post(c, 'peer', 'note', path=room, revision=2, body='新一轮讨论').status_code == 303
    earlier = visit(c, 'member', path+'?left=2&right=1')
    assert '<del>一</del>' in earlier.text and '<ins>两</ins>' in earlier.text
    assert '新一轮讨论' not in earlier.text
    assert '同一版' in visit(c, 'peer', path+'?left=2&right=2').text
    assert post(c, 'member', 'restore', path=room, revision=2, version=1).status_code == 409
    assert post(c, 'member', 'restore', path=room, revision=3, version=1).status_code == 303
    assert '两个版本的内容相同' in visit(c, 'peer', path+'?left=1&right=4').text
    assert '未公开的推导' in visit(c, 'member', room+'/note/edit').text


def test_access_and_missing_revisions(editions):
    c, out = editions
    room = create_space(c)
    path = room+'/compare'
    for i in range(2):
        assert post(c, 'member', 'note', path=room, body=f'内部文档 {i}', revision=i).status_code == 303
    befriend(c)
    assert post(c, 'member', 'invite', path=room).status_code == 303
    assert visit(c, 'peer', path).status_code == 404
    assert visit(c, 'staff', path).status_code == 404
    assert visit(c, 'member', create_space(c)+'/compare?left=1&right=2').status_code == 404
    for args in ('?left=0', '?right=-1', '?left=3', '?right=9223372036854775808'):
        assert visit(c, 'member', path+args).status_code == 404
    assert post(c, 'peer', 'join', path=room).status_code == 303
    assert visit(c, 'peer', path).status_code == 200
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', path).status_code == 404
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("DELETE FROM trial_releases WHERE uid='a'")
    assert visit(c, 'member', path).status_code == 404


def test_comparison_across_pages_and_legacy_upgrade(editions):
    c, out = editions
    room = create_space(c)
    rid = room.rsplit('/', 1)[1]
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE research_rooms SET note='旧站笔记', revision=9 WHERE id=?", (rid,))
    assert '至少需要两个' in visit(c, 'member', room+'/compare').text
    assert post(c, 'member', 'note', path=room, revision=9, body='新笔记').status_code == 303
    with closing(connect(out/'index.sqlite')) as db, db:
        db.executemany('INSERT INTO room_note_versions(room,revision,body) VALUES(?,?,?)',
                       [(rid, i, f'修订记录 {i}') for i in range(11, 35)])
        db.execute("UPDATE research_rooms SET note='修订记录 34', revision=34 WHERE id=?", (rid,))
    page = visit(c, 'member', room+'/compare?left=9&right=11')
    text = re.sub(r'</?(?:ins|del)>', '', page.text)
    assert '升级前保留' in text and '旧站笔记' in text and '修订记录 11' in text
    assert visit(c, 'member', room+'/compare?left=8').status_code == 404
    assert '回到最新版本' in visit(c, 'member', room+'/history?version=9').text


def test_diff_preserves_source_and_bounds_long_replacements():
    for a, b in [('a\n\nb\n', 'a\nb'), ('', 'a'), ('ab'*7999+'甲', 'ab'*7999+'乙'), ('重复', '重复')]:
        result = differences(a, b)
        for field, body in [('old', a), ('new', b)]:
            assert ''.join(text for _, text in result[field]) == body
        assert result['removed'] - result['added'] == len(a) - len(b)
        if len(a) > 1024:
            assert result['removed'] == result['added'] == 1


def test_only_unchanged_math_is_folded():
    a = '$$x$$\n\n$$y$$'
    result = display_diff(a, a.replace('y', 'z'))
    assert result['common'] == ['x']
    assert (True, 'y') in result['old'] and (True, 'z') in result['new']
    code = '```\n$$x$$\n```\n\n$$x$$'
    assert display_diff(code, code) == differences(code, code)
