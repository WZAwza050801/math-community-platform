"""Meeting follow-up uses versioned minutes and the same tasks as the room."""
from contextlib import closing

from site_app import space_schedule
from site_app.db import connect
from test_campus_social import post, visit
from test_campus_spaces import create_space
from test_space_collaboration import pair
from test_space_schedule import submit
from test_space_tasks import create, open_notice
from test_trial_corrections import editions


def meeting(c,room,title='组会'):
    return submit(c,room+'/schedule',title=title).headers['location']


def save(c,path,body,revision=0,actor='member',csrf=None):
    c.cookies.set('session',actor)
    return c.post(path,data=dict(csrf=csrf or actor,body=body,revision=revision),follow_redirects=False)


def test_minutes_versions_preview_and_export(editions):
    c,_ = editions
    room = pair(c)
    event = meeting(c,room)
    minutes = event+'/minutes'
    assert minutes in visit(c,'peer',event).text
    assert '撰写第一版' in visit(c,'peer',minutes).text
    assert 'data-record-editor' in visit(c,'member',minutes+'?edit=1').text
    assert visit(c,'member',minutes+'/export').status_code==404
    for bad in ('   ','x'*16001):
        assert save(c,minutes,bad).status_code==422
    assert save(c,minutes,'one',csrf='wrong').status_code==403
    raw='## 讨论分析\n\n$x^2$ <script>alert(1)</script>'
    assert save(c,minutes,raw).headers['location']==minutes
    assert save(c,minutes,'overwritten',actor='peer').status_code==409
    assert save(c,minutes,raw,1).status_code==303
    assert save(c,minutes,'第二稿',1,'peer').status_code==303
    page = visit(c,'peer',minutes+'?version=1')
    assert 'formula-src' in page.text and '<script>alert' not in page.text
    assert 'no-store' in page.headers['cache-control'] and '查看最新版' in page.text
    assert '第二稿' in visit(c,'member',minutes).text
    export = visit(c,'peer',minutes+'/export?version=1')
    assert export.content==raw.encode() and 'no-store' in export.headers['cache-control']
    assert 'v1.md' in export.headers['content-disposition']
    assert visit(c,'peer',minutes+'/export').content=='第二稿'.encode()
    for suffix in ('?version=1&edit=1','?version=3','/export?version=-1'):
        assert visit(c,'peer',minutes+suffix).status_code==404
    assert visit(c,'member',event+'/check?panel=minutes').json()['minutes']==2


def test_todos_share_task_state_and_notices(editions):
    c,out = editions
    room = pair(c)
    tasks = room+'/tasks'
    event = meeting(c,room)
    todos = event+'/todos'
    other = meeting(c,room,'另一次')+'/todos'
    assert '暂无会议待办' in visit(c,'peer',todos).text
    first = create(c,todos,'查证文献','peer')
    path = tasks+'/'+first
    create(c,tasks,'独立任务')
    assert post(c,'member','create',path=todos,body='查证文献').status_code==409
    assert post(c,'member','create',path=todos,body='未知用户',assignee='absent').status_code==422
    assert path in visit(c,'peer',todos+'?scope=mine').text
    assert path in visit(c,'peer',tasks+'?scope=mine').text
    assert '独立任务' not in visit(c,'peer',todos).text
    assert '查证文献' not in visit(c,'peer',other).text
    assert todos in visit(c,'peer',path).text
    open_notice(c,'peer',path)
    assert post(c,'peer','status',path=other,item=first,state='done',version=1).status_code==404
    assert post(c,'peer','status',path=todos,item=first,state='doing',version=1).status_code==303
    assert path in visit(c,'member',tasks+'?scope=doing').text
    assert post(c,'peer','status',path=path,item=first,state='done',version=2).status_code==303
    assert path in visit(c,'member',todos+'?scope=done').text
    assert post(c,'member','status',path=todos,item=first,state='todo',version=2).status_code==409
    second = create(c,todos,'核对等号')
    assert post(c,'peer','status',path=todos,item=second,state='done',version=1).status_code==403
    assert post(c,'peer','claim',path=todos,item=second,version=1).status_code==303
    assert post(c,'member','claim',path=todos,item=second,version=1).status_code==409
    assert post(c,'member','remove',path=room).status_code==303
    assert '核对等号' in visit(c,'member',todos+'?scope=open').text
    with closing(connect(out/'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM room_work').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM meeting_tasks').fetchone()[0]==2


def test_removed_unrelated_and_dissolved(editions):
    c,out = editions
    room = pair(c)
    event = meeting(c,room)
    minutes,todos = event+'/minutes',event+'/todos'
    assert save(c,minutes,'only here').status_code==303
    item = create(c,todos,'组会分工')
    other = create_space(c)
    for path in [minutes,minutes+'?edit=1',minutes+'/export',todos]:
        assert visit(c,'staff',path).status_code==404
        assert visit(c,'member',path.replace(room,other)).status_code==404
    assert post(c,'member','remove',path=room).status_code==303
    for path in [minutes,minutes+'/export',todos,event+'/check?panel=minutes']:
        assert visit(c,'peer',path).status_code==404
    assert save(c,minutes,'bad',1,'peer').status_code==404
    assert post(c,'peer','claim',path=todos,item=item,version=1).status_code==404
    assert post(c,'member','dissolve',path=room).status_code==303
    with closing(connect(out/'index.sqlite')) as db:
        for table in ('meeting_minutes','meeting_tasks','room_work'):
            assert not db.execute('SELECT 1 FROM '+table).fetchone()
        assert not db.execute('pragma foreign_key_check').fetchone()


def test_cancelled_and_ended(editions,monkeypatch):
    c,_ = editions
    room = pair(c)
    event = meeting(c,room)
    cancelled = meeting(c,room,'提前取消')
    item = create(c,cancelled+'/todos','已创建事项')
    assert save(c,cancelled+'/minutes','保留').status_code==303
    assert submit(c,cancelled,action='cancel',confirm='yes').status_code==303
    assert '保留' in visit(c,'member',cancelled+'/minutes').text
    assert save(c,cancelled+'/minutes','修改',1).status_code==409
    assert post(c,'member','create',path=cancelled+'/todos',body='new').status_code==409
    assert post(c,'peer','claim',path=cancelled+'/todos',item=item,version=1).status_code==303
    monkeypatch.setattr(space_schedule,'now',lambda:'2097-01-01T00:01')
    assert '已结束' in visit(c,'member',event).text
    assert save(c,event+'/minutes','会后').status_code==303
    assert create(c,event+'/todos','会后分工')
