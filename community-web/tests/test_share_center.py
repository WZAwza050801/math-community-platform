"""Sharing authorization boundaries. Uses disposable members and a fake catalog."""
from contextlib import closing
import re
from urllib.parse import urlparse, parse_qs

from site_app.db import connect
from site_app.problem_workspace import create_note
from test_campus_social import befriend, post, visit
from test_campus_spaces import create_space
from test_campus_news import seed_news
from test_expert_review import desk
from test_trial_catalog_reading import reading
from test_trial_corrections import editions

ROOT='/account/share/'
P=ROOT+'problem/a'
H='/account/shares'


def issue(c,path=P,scope='campus',**extra):
    r=post(c,'member','create',path=path,scope=scope,ttl='24',**extra)
    assert r.status_code==303,(r.status_code,r.text[:150])
    link=r.headers['location']
    code=parse_qs(urlparse(link).query)['link'][0]
    assert re.fullmatch('[a-f0-9]{32}',code)
    r=visit(c,'member',link)
    assert r.status_code==200 and 'https://trial.example.invalid/s/'+code in r.text
    return '/s/'+code


def test_share_every_kind_of_draft_and_candidate(desk):
    c,folder=desk
    for uid in ['added-id','candidate-a','a']:
        page=visit(c,'reader',ROOT+'problem/'+uid)
        assert page.status_code==200 and '下载题卡' in page.text
        source=visit(c,'reader','/audit-problems/'+uid)
        assert ROOT+'audit/'+uid in source.text
        draft=visit(c,'reader',ROOT+'audit/'+uid)
        assert 'AI 初审' in draft.text and '/audit-problems/'+uid in draft.text
        assert '<img src=x>' not in draft.text and '<script>测试' not in page.text
    assert visit(c,'reader',ROOT+'problem/missing').status_code==404


def test_link_guest_privacy_and_owner_management(editions):
    c,out=editions
    r=visit(c,'member',P)
    assert '微信' in r.text and 'QQ' in r.text and 'data-native' in r.text
    url=issue(c)
    c.cookies.clear()
    guest=c.get(url,follow_redirects=False)
    assert guest.status_code==200 and 'og:image' in guest.text and 'itemprop="description"' in guest.text
    assert '数学内容' not in guest.text and 'member' not in guest.text and '/login?next=' in guest.text
    assert 'no-store' in guest.headers['cache-control']
    assert 'href="/problems/a"' in visit(c,'peer',url).text
    assert url in visit(c,'member',H).text and url not in visit(c,'peer',H).text
    assert post(c,'peer','revoke',path=H,code=url[3:]).status_code==404
    assert post(c,'member','revoke',path=H,code=url[3:],csrf='bad').status_code==403
    assert post(c,'member','revoke',path=H,code=url[3:]).status_code==303
    assert visit(c,'peer',url).status_code==404
    assert '已撤销' in visit(c,'member',H).text
    assert post(c,'member','delete',path=H,code=url[3:]).status_code==303
    assert url[3:] not in visit(c,'member',H).text


def test_friend_scope_expiry_and_invalid_values(editions):
    c,out=editions
    assert post(c,'member','create',path=P,scope='friend',ttl='24').status_code==403
    assert post(c,'member','create',path=P,scope='web',ttl='24').status_code==422
    assert post(c,'member','create',path=P,scope='campus',ttl='never').status_code==422
    befriend(c)
    url=issue(c,scope='friend')
    assert visit(c,'staff',url).status_code==404
    assert visit(c,'peer',url).status_code==200
    assert post(c,'member','remove').status_code==303
    assert visit(c,'peer',url).status_code==404
    befriend(c)
    assert visit(c,'peer',url).status_code==404
    link=issue(c)
    with closing(connect(out/'index.sqlite')) as db,db:
        db.execute('UPDATE campus_share_links SET expires=0 WHERE code=?',(link[3:],))
    assert visit(c,'peer',link).status_code==404
    assert '已过期' in visit(c,'member',H).text


def test_space_scoped_document_rechecks_both_members(editions):
    c,out=editions
    room=create_space(c)
    rid=room.split('/')[-1]
    path=ROOT+'document/'+rid
    assert path in visit(c,'member',room+'/document').text
    assert visit(c,'peer',path).status_code==404
    assert post(c,'member','create',path=path,scope='campus',ttl='24').status_code==403
    befriend(c)
    assert post(c,'member','invite',path=room).status_code==303
    assert post(c,'peer','join',path=room).status_code==303
    doc=issue(c,path,'space',dest=rid)
    paper=issue(c,P,'space',dest=rid)
    assert '/document/read' in visit(c,'peer',doc).text
    assert visit(c,'peer',paper).status_code==200
    assert visit(c,'staff',doc).status_code==404
    assert post(c,'member','remove',path=room).status_code==303
    for url in (doc,paper):
        assert visit(c,'peer',url).status_code==404


def test_private_note_requires_explicit_current_saved_revision(editions):
    c,out=editions
    with closing(connect(out/'index.sqlite')) as db,db:
        note=create_note(db,'member','a','# 个人想法\n私密算式 $a+b$ <script>bad()</script>')
    path=ROOT+'note/'+note['noteId']
    assert path in visit(c,'member','/account/notes/'+note['noteId']).text
    assert visit(c,'peer',path).status_code==404
    befriend(c)
    assert post(c,'member','create',path=path,scope='campus',ttl='24',revision=1,consent='yes').status_code==403
    assert post(c,'member','friend',path=path).status_code==422
    assert post(c,'member','create',path=path,scope='friend',ttl='24',revision=2,consent='yes').status_code==409
    url=issue(c,path,'friend',revision=1,consent='yes')
    r=visit(c,'peer',url)
    assert '私密算式' in r.text and '<script>bad' not in r.text
    assert '私密算式' not in visit(c,'staff',url).text
    with closing(connect(out/'index.sqlite')) as db,db:
        db.execute("UPDATE problem_notes SET revision=revision+1,body='另一稿' WHERE id=?",(note['noteId'],))
    assert visit(c,'peer',url).status_code==404
    assert '另一稿' not in visit(c,'peer',url).text


def test_academic_card_and_news_permissions(editions):
    c,out=editions
    seed_news(out)
    path=ROOT+'profile/member'
    assert path in visit(c,'member','/users/member').text
    assert post(c,'member','save',path='/account/identity',revision=0,school='私有大学',major='数学系',
                show_major='yes').status_code==303
    p=visit(c,'member',path)
    assert '学术名片' in p.text and '数学系' in p.text and '私有大学' not in p.text
    assert 'member@example.invalid' not in p.text and 'data-qr=' in p.text
    url=issue(c,path)
    assert visit(c,'peer',url).status_code==200
    assert ROOT+'news/synthetic-news' in visit(c,'member','/news/synthetic-news').text
    assert visit(c,'member',ROOT+'news/synthetic-news').status_code==200
    with closing(connect(out/'index.sqlite')) as db,db:
        db.execute("INSERT INTO blocks(blocker_id,blocked_id) VALUES('peer','member')")
    assert visit(c,'peer',url).status_code==404
    assert visit(c,'peer',path).status_code==404


def test_forwarded_links_become_unusable_and_record_direct_actions(editions):
    c,out=editions
    befriend(c)
    r=post(c,'member','friend',path=P,ttl='24',note='一起看看')
    assert r.status_code==303
    dm=visit(c,'peer',r.headers['location']).text
    href=re.search(r'data-shared-link href="(/s/[0-9a-f]{32})"',dm)[1]
    assert visit(c,'peer',href).status_code==200
    assert post(c,'member','revoke',path=H,code=href[3:]).status_code==303
    assert visit(c,'peer',href).status_code==404
    assert post(c,'member','record',path=P,channel='copy').status_code==204
    assert '复制原链接' in visit(c,'member',H).text
    assert post(c,'member','record',path=P,channel='bad').status_code==422


def test_cards_extract_the_curated_intro_without_splitting_math():
    from site_app.campus_sharing import excerpt
    doc='## 标题\n\n### 01 问题标题与基本信息\n\n元数据\n\n### 02 一句话介绍\n\n是否有 $x^2=y$？\n\n### 03 直观理解\n\n后文'
    assert excerpt(doc)=='是否有 $x^2=y$？'
    assert excerpt('## 古典问题\n\n介绍 $1+1$')=='介绍 $1+1$'


def test_guest_keeps_the_selected_original_edition(editions):
    c,_=editions
    c.cookies.clear()
    r=c.get('/problems/a?edition=original&other=discard',follow_redirects=False)
    assert r.status_code==303
    assert parse_qs(urlparse(r.headers['location']).query)['next']==['/problems/a?edition=original']


def test_closing_owner_clears_their_history(editions):
    c,out=editions
    link=issue(c)
    assert post(c,'member','record',path=P,channel='card').status_code==204
    with closing(connect(out/'index.sqlite')) as db,db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='member'")
        assert db.execute("SELECT COUNT(*) FROM campus_share_links WHERE owner='member'").fetchone()[0]==0
    assert visit(c,'peer',link).status_code==404
