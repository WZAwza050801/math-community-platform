"""Meeting privacy, Beijing calendar boundaries and stale form handling."""
from contextlib import closing

from site_app import space_schedule as schedule
from site_app.db import connect
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_trial_corrections import editions


def submit(c, path, who='member', action='create', revision=1, **values):
    c.cookies.set('session',who)
    fields = dict(title='研讨会',starts='2096-02-29T23:00',ends='2096-03-01T01:00',place='一号楼',
                  agenda='讨论 $x$ <script>ignored</script>',csrf=who,action=action,revision=revision)
    return c.post(path,data=fields | values,follow_redirects=False)


def test_private_space_meeting(editions):
    c,out = editions
    room = pair(c)
    folder = room+'/schedule'
    assert folder in visit(c,'member',room).text
    assert '还没有安排会议' in visit(c,'peer',folder).text
    assert submit(c,folder,'staff').status_code==404
    assert submit(c,folder,csrf='bad').status_code==403
    created = submit(c,folder,link='https://example.invalid/room?a=1&n=2')
    assert created.status_code==303
    path = created.headers['location']
    assert submit(c,folder).status_code==409
    page = visit(c,'peer',path)
    assert 'no-store' in page.headers['cache-control']
    assert 'data-private-owner="peer"' in page.text and '修改会议' not in page.text
    assert 'href="https://example.invalid/room?a=1&amp;n=2"' in page.text
    assert '<script>ignored' not in page.text and '&lt;script&gt;' in page.text
    assert '修改会议' in visit(c,'member',path).text
    assert visit(c,'peer',path+'/check').json()['handle']=='peer'
    other = create_space(c)
    for suffix in ('','/check'):
        assert visit(c,'member',path.replace(room,other)+suffix).status_code==404
    assert submit(c,path.replace(room,other),action='cancel',confirm='yes').status_code==404
    assert submit(c,path,'peer','reply',answer='yes').status_code==303
    assert post(c,'member','remove',path=room).status_code==303
    for dest in (folder,path,path+'/check'):
        assert visit(c,'peer',dest).status_code==404
    assert submit(c,path,'peer','reply',answer='yes').status_code==404
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute('SELECT 1 FROM room_rsvps').fetchone()
    assert post(c,'member','dissolve',path=room).status_code==303
    with closing(connect(out/'index.sqlite')) as db:
        assert not db.execute('SELECT 1 FROM room_meetings').fetchone()


def test_calendar_and_rollover(editions,monkeypatch):
    c,_ = editions
    folder = pair(c)+'/schedule'
    monkeypatch.setattr(schedule,'now',lambda:'2096-02-29T22:00')
    path = submit(c,folder).headers['location']
    assert path in visit(c,'peer',folder+'?month=2096-02&day=29').text
    assert path in visit(c,'peer',folder+'?month=2096-03&day=1').text
    assert path not in visit(c,'peer',folder+'?month=2096-03&day=2').text
    other = submit(c,folder,title='到零点',ends='2096-03-01T00:00').headers['location']
    assert other not in visit(c,'member',folder+'?scope=month&month=2096-03').text
    monkeypatch.setattr(schedule,'PAGE',1)
    assert '下一页' in visit(c,'member',folder).text
    assert '上一页' in visit(c,'member',folder+'?page=2').text
    monkeypatch.setattr(schedule,'now',lambda:'2096-03-01T00:30')
    assert '进行中' in visit(c,'member',path).text
    assert '已结束' in visit(c,'member',other).text
    assert submit(c,other,'peer','reply',answer='no').status_code==409
    assert other in visit(c,'member',folder+'?scope=past').text
    for query in ('?day=32','?month=2100-01','?scope=invalid','?page=0','?month=2025-02&day=29'):
        assert visit(c,'member',folder+query).status_code==422


def test_revision_and_participation(editions):
    c,_ = editions
    folder = pair(c)+'/schedule'
    path = submit(c,folder).headers['location']
    assert submit(c,path,'peer','cancel',confirm='yes').status_code==403
    assert submit(c,path,'peer','edit').status_code==403
    assert submit(c,path,'peer','reply',answer='oops').status_code==422
    for answer in ('maybe','yes','yes'):
        assert submit(c,path,'peer','reply',answer=answer).status_code==303
    assert '1 人参加' in visit(c,'member',path).text
    assert submit(c,path,action='edit',agenda='议程调整').status_code==303
    assert '1 人参加' in visit(c,'member',path).text
    assert submit(c,path,action='edit').status_code==409
    assert submit(c,path,action='edit',revision=2,place='线上',link='https://example.invalid').status_code==303
    assert '0 人参加' in visit(c,'member',path).text
    assert submit(c,path,'peer','reply',revision=2,answer='yes').status_code==409
    assert submit(c,path,action='cancel',revision=3).status_code==422
    assert submit(c,path,action='cancel',revision=3,confirm='yes').status_code==303
    assert '进入线上会议' not in visit(c,'peer',path).text
    assert path in visit(c,'peer',folder+'?scope=cancelled').text
    assert path not in visit(c,'peer',folder).text
    assert submit(c,path,'peer','reply',revision=4,answer='yes').status_code==409
    other = submit(c,folder,'peer').headers['location']
    assert submit(c,other,action='cancel',confirm='yes').status_code==303


def test_invalid_and_untrusted_fields(editions):
    c,_ = editions
    folder = pair(c)+'/schedule'
    for params in [dict(title=' '),dict(place=''),dict(title='x'*101),dict(starts='1999-01-01T01:00'),
                   dict(starts='2096-02-29T23:00+08:00'),dict(ends='2096-02-29T22:59'),
                   dict(ends='2096-02-31T23:00'),dict(agenda='x'*4001),dict(link='javascript:alert(1)'),
                   dict(link='https://a@b'),dict(link='https://['),dict(link='https://foo:bad')]:
        assert submit(c,folder,**params).status_code==422,params
    assert submit(c,folder,place='',link='https://example.invalid/meeting').status_code==303
