"""Released problem browsing with the campus shell, no real accounts or mail."""

from contextlib import closing
from html import unescape
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

from test_trial_catalog_reading import reading


def test_catalog_tabs_sizes_and_pagination_preserve_query(reading):
    client, _ = reading
    params = {'size': 10, 'q': 'Title', 'offset': 10, 'status': 'pending'}
    result = client.get('/problems', params=params)
    assert result.status_code == 200 and 'campus-problems.css' in result.text
    assert '找到 2 道题' in result.text and '这一页没有符合条件的题目。' in result.text
    previous = unescape(re.search('href="([^"]+)" rel="prev"', result.text)[1])
    assert parse_qs(urlsplit(previous).query) == {'q': ['Title'], 'size': ['10'], 'status': ['pending']}
    first = client.get(previous)
    assert first.text.count('class="problem-list-id"') == 2
    assert 'value="10" selected' in first.text
    tab = unescape(re.search('<a href="([^"]+)">人工已审</a>', first.text)[1])
    assert '找到 0 道题' in client.get(tab).text
    for bad in ({'size': 0}, {'size': 31}, {'size': 50000}, {'status': 'solved'}):
        assert client.get('/problems', params=bad).status_code == 422


def test_visible_floor_required_for_counts_filter_and_detail(reading):
    client, out = reading
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO topics(id,community_id,title,author_id,state,visibility,views_known,version,
                      last_public_activity_at) SELECT 91,id,'A & B','reader','published','public',0,1,
                      '2026-12-22T18:30:00Z' FROM communities WHERE visibility='public' LIMIT 1""")
        db.execute("""INSERT INTO posts(id,topic_id,post_number,author_id,source_markdown,state,created_at,version)
                      VALUES(91,91,2,'reader','test','published','2026-12-22',1)""")
        db.execute("INSERT INTO topic_problems VALUES('a',91,2)")
    listing = client.get('/problems?status=discussed').text
    assert '找到 1 道题' in listing and '关联讨论 </span>1</span>' in listing
    assert 'href="/problems/a"' in listing and 'href="/problems/b"' not in listing
    detail = client.get('/problems/a').text
    assert 'op-hero' in detail and '编目信息' in detail and 'data-problem-statement-source' in detail
    assert 'href="/discussions/91?postNumber=2#post-2">A &amp; B' in detail and '2026-12-23' in detail
    for update in (
        "UPDATE posts SET state='pending' WHERE id=91",
        "UPDATE posts SET state='published' WHERE id=91; UPDATE topics SET visibility='private' WHERE id=91",
        "UPDATE topics SET visibility='public', state='pending' WHERE id=91",
        "UPDATE topics SET state='published' WHERE id=91; INSERT INTO archive_topic_link_state VALUES('a',91,'withdrawn',2)",
    ):
        with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
            db.executescript(update)
        assert '找到 0 道题' in client.get('/problems?status=discussed').text
        assert '关联讨论 </span>1</span>' not in client.get('/problems').text
        assert 'A &amp; B' not in client.get('/problems/a').text
        assert client.get('/api/v1/problems/a').json()['discussions'] == []


def test_related_questions_check_current_edition(reading):
    client, out = reading
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.executemany("INSERT INTO trial_catalog_directions(uid,code) VALUES(?,'54d45')", [('a',), ('b',)])
    detail = client.get('/problems/a')
    assert 'href="/problems?direction=54D45"' in detail.text
    assert 'class="op-related" href="/problems/b"' in detail.text
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE problems SET statement='unmatched' WHERE problem_uid='b'")
    assert 'href="/problems/b"' not in client.get('/problems/a').text
    assert client.get('/problems/b').status_code == 404
