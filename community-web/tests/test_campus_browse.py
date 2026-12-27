"""Campus discovery, publication and cross-page access, with disposable fixtures."""
from contextlib import closing
from datetime import date
from html import unescape
import re

import pytest

from scripts.campus_edition import Edition, setup
from site_app.db import connect
from site_app.news_feed import fill_editions
from test_trial_catalog_reading import reading
from test_expert_review import desk, visit
from test_trial_corrections import editions
from test_campus_discussions import board


def test_subject_directory_and_compound_search(desk):
    client, out = desk
    with closing(connect(out/'index.sqlite')) as db, db:
        assert len(setup(db)) == 9
        assert setup(db) == []
        assert db.execute("SELECT count(*) FROM communities").fetchone()[0] == 10
    assert '几何与拓扑' in visit(client,'reader','/communities')
    assert '从一道题开始' in visit(client,'reader','/communities/geometry')
    assert '几何与拓扑专题' in visit(client,'reader','/audit-problems/added-id')
    path='/problems?field=geometry&subfield=msc-53&group=added'
    for term in ('新问题','MSC:53','MSC:53D42','几何 新问题','微分几何'):
        assert '找到 1 道题' in visit(client,'reader',path+'&q='+term)
    assert '找到 0 道题' in visit(client,'reader',path+'&q=MSC:60')
    assert '找到 0 道题' in visit(client,'reader','/problems?field=probability&group=added')
    assert 'added-id' in visit(client,'reader','/search?scope=problem&field=geometry&q=MSC:53')
    assert 'added-id' not in visit(client,'reader','/search?scope=problem&field=probability&q=MSC:53')
    assert 'field=geometry' in unescape(visit(client,'reader',path)).split('aria-label="题库分组"')[1].split('</nav>')[0]
    visit(client,'reader','/search?scope=news&field=geometry&q=MSC:53',422)
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE communities SET visibility='private' WHERE slug='geometry'")
    assert '几何与拓扑专题' not in visit(client,'reader','/audit-problems/added-id')
    visit(client,'reader','/communities/geometry',404)


def test_filtered_threads_use_public_floors_and_bind_cursor(board):
    client, out=board
    page=client.get('/discussions?channel=unanswered&size=10')
    assert page.status_code==200 and '/discussions/601?window' not in page.text
    assert '/discussions/602?window' in page.text
    next_href=unescape(re.search(r'href="([^"]+)" aria-label="下一页"',page.text)[1])
    assert 'channel=unanswered' in next_href
    assert client.get(next_href.replace('unanswered','proof_attempt')).status_code==409
    assert client.get('/discussions?channel=proof_attempt').text.count('class="ct-title"')==10
    assert 'class="ct-title"' not in client.get('/discussions?channel=new_question').text
    assert client.get('/discussions?channel=private').status_code==422
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE topics SET reply_locked_at='2026-01-01' WHERE id=602")
    assert '/discussions/602?window' not in client.get('/discussions?channel=unanswered').text


def test_news_import_and_visibility(desk):
    client, out=desk
    day=date(2026,12,25)
    raw=b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:os="http://a9.com/-/spec/opensearch/1.1/"
    xmlns:arxiv="http://arxiv.org/schemas/atom"><os:totalResults>1</os:totalResults>
    <entry><id>https://arxiv.org/abs/2612.00001v1</id><title>Geodesics in graphs</title>
    <published>2026-12-24T19:00:00Z</published><author><name>Example</name></author>
    <arxiv:primary_category term="math.CO"/></entry></feed>"""
    source=Edition(raw,day)
    for n in (1,0):
        assert fill_editions(out/'index.sqlite',source,day,day,12)['added']==n
    assert 'Geodesics' in visit(client,'reader','/news?kind=papers')
    assert 'Geodesics' in visit(client,'reader','/search?scope=news&q=geodesics')
    assert 'https://arxiv.org/abs/2612.00001' in visit(client,'reader','/news/arxiv-2612.00001')
    with closing(connect(out/'index.sqlite')) as db, db:
        db.execute("UPDATE news SET state='withdrawn'")
    assert fill_editions(out/'index.sqlite',source,day,day,12)['added']==0
    assert 'Geodesics' not in visit(client,'reader','/news')
    for invalid in (raw.replace(b'math.CO',b'cs.CY'),raw.replace(b'arxiv.org/',b'example.invalid/'),b'<!DOCTYPE feed>'):
        with pytest.raises(ValueError):
            Edition(invalid,day)
    with pytest.raises(ValueError):
        Edition(raw,date(2027,2,1))
