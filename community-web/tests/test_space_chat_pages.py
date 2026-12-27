"""Campus group chat and history share read permissions but have separate read behavior."""
from contextlib import closing
from html import unescape
import re

from site_app.db import connect
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_workroom import draw
from test_trial_corrections import editions


def test_history_is_private_searchable_and_does_not_mark_read(editions):
    c, _ = editions
    room = pair(c)
    chat, history = room+'/chat', room+'/chat/history'
    assert history in visit(c, 'member', room).text
    live = visit(c, 'peer', chat).text
    assert 'data-mention="member"' in live and history in live and 'data-conversation' in live
    assert '还没有聊天记录' in visit(c, 'peer', history).text
    first = draw(c, 'member', chat+'/messages', key='1'*32, body='Literal %_ <script>alert(1)</script> $L$').json()['id']
    draw(c, 'peer', chat+'/messages', key='2'*32, body='几何估计', reply=first)
    page = visit(c, 'peer', history)
    assert 'no-store' in page.headers['cache-control'] and 'data-chat>' not in page.text
    assert '几何估计' in page.text and chat+'#message-'+str(first) in page.text
    assert '&lt;script&gt;' in page.text and '<script>alert(1)' not in page.text
    assert page.text.count('定位到群聊') == 2
    for q in ['q=%25_', 'q=LITERAL', 'q=@member', 'scope=mine', 'sender=peer', 'q=几何']:
        assert visit(c, 'peer', history+'?'+q).text.count('定位到群聊') == 1
    assert '没有找到匹配' in visit(c, 'peer', history+'?scope=images').text
    assert '群聊（1）' in visit(c, 'peer', room).text
    for q in ('scope=no', 'before=1&after=2', 'before=-1', 'after='+str(2**64), 'q='+'s'*101):
        assert visit(c, 'member', history+'?'+q).status_code == 422
    assert visit(c, 'staff', history).status_code == 404
    assert post(c, 'member', 'remove', path=room).status_code == 303
    assert visit(c, 'peer', history+'?q=几何').status_code == 404


def test_history_cursor_is_scoped_and_stable(editions):
    c, out = editions
    room = pair(c)
    other = create_space(c)
    history = room+'/chat/history'
    with closing(connect(out/'index.sqlite')) as db, db:
        db.executemany("""INSERT INTO room_chat(room,actor,body,created,client_key)
              VALUES(?,'member',?,'2026-12-27T01:30:00Z',?)""",
              [(room.split('/')[-1], f'构造 {i:02}', str(i)) for i in range(52)])
    draw(c, 'member', other+'/chat/messages', key='f'*32, body='构造 other')
    def follow(body, cursor):
        href = re.search(r'href="([^"]+&amp;'+cursor+r'=\d+#results)"', body)[1]
        return visit(c, 'member', unescape(href)).text
    first = visit(c, 'member', history+'?scope=mine&q=构造').text
    assert '构造 other' not in first and first.count('定位到群聊') == 25
    draw(c, 'member', room+'/chat/messages', key='e'*32, body='构造 新消息')
    second = follow(first, 'before')
    assert '构造 26' in second and '构造 27' not in second
    assert follow(second, 'before').count('定位到群聊') == 2
    again = follow(second, 'after')
    assert '构造 51' in again and '构造 新消息' not in again
    assert '构造 新消息' in follow(again, 'after')


def test_history_filters_images_hidden_senders_and_quoted_messages(editions):
    c, out = editions
    room = pair(c)
    path = room+'/chat/messages'
    history = room+'/chat/history'
    befriend(c, 'reviewer')
    post(c, 'member', 'invite', 'reviewer', path=room)
    assert visit(c, 'reviewer', history).status_code == 404
    post(c, 'reviewer', 'join', path=room)
    mid = draw(c, 'peer', path, key='3'*32, body='图例标记').json()['id']
    draw(c, 'member', path, key='4'*32, body='同意', reply=mid)
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE room_chat SET png=x'00' WHERE id=?", (mid,))
    image = path+'/'+str(mid)+'/image'
    assert image in visit(c, 'reviewer', history+'?scope=images').text
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','reviewer')")
    view = visit(c, 'reviewer', history).text
    assert '图例标记' not in view and '同意' in view and image not in view
    assert 'data-peer="peer"' not in view
    assert '定位到群聊' not in visit(c, 'reviewer', history+'?sender=peer').text
    assert visit(c, 'reviewer', image).status_code == 404
