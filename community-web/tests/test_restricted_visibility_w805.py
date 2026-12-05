"""W8-05: 三种受限范围在正文、API、索引、引用、附件、通知、缓存和旧客户端上一致授权。"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from site_app.main import create_app
from site_app.reply_visibility import (GENERIC_LABEL, PLACEHOLDER, can_reveal, parse_viewers,
                                       restricted_modes, restriction_spans, visible_post_source,
                                       visible_quote_segments, visible_source, visibility_policy)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SITE_ENV', 'test')
    monkeypatch.setenv('COMMUNITY_DB', str(tmp_path / 'restricted-w805.sqlite'))
    monkeypatch.setenv('DEMO_FIXTURES', '1')
    monkeypatch.setenv('SESSION_SECRET', 'w805-restricted-isolated-secret')
    monkeypatch.setenv('PUBLIC_ORIGIN', 'http://127.0.0.1:8000')
    with TestClient(create_app()) as instance:
        yield instance


def login(client, email):
    response = client.post('/api/v1/auth/login', json={'email': email, 'password': 'fixture-password'})
    assert response.status_code == 200
    client.cookies.clear()
    return {'Authorization': 'Bearer ' + response.json()['token']}


AUTHOR = 'lin.an@campus.example'
REPLIER = 'qiao.bei@outside.example'
VERIFIED_OTHER = 'e@campus.example'
STAFF = 's1@campus.example'


def set_floor(client, source, number=3):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET author_id='user-a',source_markdown=? WHERE topic_id=102 AND post_number=?",
                   (source, number))
        db.commit()


def find_post(client, headers=None, number=3):
    response = client.get('/api/v1/discussions/102', headers=headers or {})
    assert response.status_code == 200
    return next(post for post in response.json()['posts'] if post['postNumber'] == number)


# --- 解析与权限矩阵 -------------------------------------------------------

def test_parse_viewers_accepts_only_well_formed_handles():
    assert parse_viewers('Qiao-Bei, lin-an ,qiao-bei,, x, 中文, a b, wei-wei') == ('qiao-bei', 'lin-an', 'wei-wei')
    assert parse_viewers(None) == ()
    assert parse_viewers('   ') == ()


def test_restricted_modes_and_spans_cover_all_three(client):
    source = ('[replyview]a[/replyview][posteronly]b[/posteronly]'
              '[allowviewers=qiao-bei,lin-an]c[/allowviewers]')
    assert restricted_modes(source) == {'replyview', 'posteronly', 'allowviewers'}
    spans = restriction_spans(source)
    assert [(span.mode, span.body) for span in spans] == [
        ('replyview', 'a'), ('posteronly', 'b'), ('allowviewers', 'c')]
    assert spans[2].viewers == ('qiao-bei', 'lin-an')


def test_unclosed_and_stray_tags_hide_everything(client):
    cases = {
        '公开 [posteronly]只有楼主': '公开 【仅楼主可见】',
        '公开 [/allowviewers=qiao-bei] 尾部': '【回复后可见】',
        '[replyview]a[/posteronly]': '【回复后可见】',
    }
    for source, expected in cases.items():
        set_floor(client, source)
        assert find_post(client)['sourceMarkdown'] == expected


# --- 三种范围的授权结果 ---------------------------------------------------

def test_posteronly_reveals_only_topic_author_post_author_and_staff(client):
    source = '公开前 [posteronly]POSTER-ONLY-SECRET[/posteronly] 公开后'
    set_floor(client, source)
    assert find_post(client, login(client, AUTHOR))['sourceMarkdown'] == source
    assert find_post(client, login(client, STAFF))['sourceMarkdown'] == source
    for email in (REPLIER, VERIFIED_OTHER):
        projected = find_post(client, login(client, email))['sourceMarkdown']
        assert 'POSTER-ONLY-SECRET' not in projected
        assert projected == '公开前 【仅楼主可见】 公开后'


def test_allowviewers_reveals_only_listed_handles(client):
    source = '前 [allowviewers=qiao-bei]ALLOWLIST-SECRET[/allowviewers] 后'
    set_floor(client, source)
    for email in (REPLIER, AUTHOR, STAFF):
        assert 'ALLOWLIST-SECRET' in find_post(client, login(client, email))['sourceMarkdown']
    assert 'ALLOWLIST-SECRET' not in str(find_post(client, login(client, VERIFIED_OTHER)))


def test_allowviewers_ignores_unknown_and_malformed_entries(client):
    source = '[allowviewers=no-such-user,X,中文]UNREACHABLE[/allowviewers]'
    set_floor(client, source)
    for email in (REPLIER, VERIFIED_OTHER):
        assert 'UNREACHABLE' not in str(find_post(client, login(client, email)))


def test_replyview_still_needs_a_current_published_reply(client):
    source = '[replyview]REPLYVIEW-SECRET[/replyview]'
    set_floor(client, source)
    reader = login(client, REPLIER)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        # 清空 qiao-bei 在 102 的公开回复，恢复到未解锁状态。
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND author_id='user-b' AND post_number>1")
        db.commit()
    assert 'REPLYVIEW-SECRET' not in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        number = db.execute('SELECT MAX(post_number)+1 FROM posts WHERE topic_id=102').fetchone()[0]
        db.execute('''INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version)
                      VALUES (102,?,'user-b','待确认回复','pending','2026-12-01',1)''', (number,))
        db.commit()
    assert 'REPLYVIEW-SECRET' not in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='published' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
    assert 'REPLYVIEW-SECRET' in str(find_post(client, reader))
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
    assert 'REPLYVIEW-SECRET' not in str(find_post(client, reader))


def test_nested_spans_follow_the_outer_mode(client):
    source = '[posteronly]outer [allowviewers=qiao-bei]inner[/allowviewers][/posteronly]'
    set_floor(client, source)
    reader = login(client, REPLIER)
    assert 'inner' not in str(find_post(client, reader))
    assert 'inner' in str(find_post(client, login(client, AUTHOR)))


# --- 正文 / API / 旧客户端 ------------------------------------------------

def test_html_page_and_reply_form_match_api_projection(client):
    source = '可见 [allowviewers=lin-an]PAGE-SECRET[/allowviewers] 结尾'
    set_floor(client, source)
    reader = login(client, VERIFIED_OTHER)
    html = client.get('/discussions/102', headers=reader).text
    assert 'PAGE-SECRET' not in html
    assert '可见' in html and '结尾' in html
    assert '仅指定用户可见' in html
    reply_form = client.get('/discussions/102/reply?postNumber=3', headers=reader).text
    assert 'PAGE-SECRET' not in reply_form


def test_api_keeps_public_text_and_hides_only_the_restricted_span(client):
    source = '前段 [replyview]BODY-SECRET[/replyview] 后段'
    set_floor(client, source)
    post = find_post(client, login(client, VERIFIED_OTHER))
    assert post['sourceMarkdown'] == '前段 【回复后可见】 后段'
    assert post['blocks'] and any('前段' in str(block) for block in post['blocks'])


# --- 索引 -----------------------------------------------------------------

def test_search_index_never_stores_any_restricted_mode(client):
    from site_app.db import reindex

    source = ('[replyview]IDX-REPLY[/replyview][posteronly]IDX-POSTER[/posteronly]'
              '[allowviewers=qiao-bei]IDX-ALLOW[/allowviewers]')
    set_floor(client, source)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        reindex(db)
        db.commit()
        body = db.execute("SELECT body FROM search_doc WHERE doc_key='discussion:102'").fetchone()[0]
    for secret in ('IDX-REPLY', 'IDX-POSTER', 'IDX-ALLOW'):
        assert secret not in body
    for secret in ('IDX-REPLY', 'IDX-POSTER', 'IDX-ALLOW'):
        response = client.get('/api/v1/search', params={'q': secret, 'scope': 'discussion'})
        assert response.status_code == 200
        assert all(item['id'] != '102' for item in response.json()['items'])


# --- 引用 -----------------------------------------------------------------

def test_quote_excerpt_redacts_posteronly_and_allowviewers(client):
    set_floor(client, '公开 [posteronly]QUOTE-POSTER[/posteronly] '
                      '[allowviewers=ruan-dang]QUOTE-ALLOW[/allowviewers] 尾部')
    author = login(client, AUTHOR)
    for excerpt, intent in (('QUOTE-POSTER', 'w805-quote-poster'), ('QUOTE-ALLOW', 'w805-quote-allow')):
        posted = client.post('/api/v1/discussions/101/replies', headers=author, json={
            'sourceMarkdown': '引用含三种范围的原楼', 'intentId': intent,
            'quoteRef': {'topicId': 102, 'postNumber': 3, 'excerpt': excerpt}})
        assert posted.status_code == 200
    author_text = client.get('/api/v1/discussions/101', headers=author).text
    assert 'QUOTE-POSTER' in author_text and 'QUOTE-ALLOW' in author_text
    for email in (REPLIER, VERIFIED_OTHER):
        text = client.get('/api/v1/discussions/101', headers=login(client, email)).text
        assert 'QUOTE-POSTER' not in text and 'QUOTE-ALLOW' not in text


def test_inline_floor_quote_reveals_per_reader_for_each_mode(client):
    set_floor(client, '[posteronly]INLINE-POSTER[/posteronly] '
                      '[allowviewers=jiang-he]INLINE-ALLOW[/allowviewers] 结束')
    author = login(client, AUTHOR)
    posted = client.post('/api/v1/discussions/101/replies', headers=author, json={
        'sourceMarkdown': '参见 :floor[102:3:1]:',
        'intentId': 'w805-inline-quote-modes'})
    assert posted.status_code == 200
    reader_text = client.get('/api/v1/discussions/101', headers=login(client, REPLIER)).text
    assert 'INLINE-POSTER' not in reader_text and 'INLINE-ALLOW' not in reader_text
    other_text = client.get('/api/v1/discussions/101', headers=login(client, VERIFIED_OTHER)).text
    assert 'INLINE-ALLOW' in other_text and 'INLINE-POSTER' not in other_text


# --- 附件 -----------------------------------------------------------------

def test_attachment_download_and_metadata_follow_every_mode(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        attachment = db.execute('SELECT id FROM attachments WHERE topic_id=102 AND post_number=3 LIMIT 1').fetchone()[0]
    path = f'/api/v1/attachments/{attachment}/content'
    cases = [
        ('[posteronly]POSTER-ATTACH[/posteronly]', (REPLIER, VERIFIED_OTHER), (AUTHOR, STAFF)),
        ('[allowviewers=jiang-he]ALLOW-ATTACH[/allowviewers]', (REPLIER,), (AUTHOR, STAFF, VERIFIED_OTHER)),
    ]
    for source, locked, open_emails in cases:
        set_floor(client, source)
        for email in locked:
            headers = login(client, email)
            post = find_post(client, headers)
            assert post['attachments'] == []
            assert client.get(path, headers=headers).status_code == 404
        for email in open_emails:
            headers = login(client, email)
            assert find_post(client, headers)['attachments']
            assert client.get(path, headers=headers).status_code == 200


def test_withdrawn_topic_does_not_revive_restricted_attachment(client):
    set_floor(client, '[posteronly]REVIVE-CHECK[/posteronly]')
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        attachment = db.execute('SELECT id FROM attachments WHERE topic_id=102 AND post_number=3 LIMIT 1').fetchone()[0]
    author = login(client, AUTHOR)
    path = f'/api/v1/attachments/{attachment}/content'
    assert client.get(path, headers=author).status_code == 200
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.execute("UPDATE topics SET state='withdrawn' WHERE id=102")
        db.commit()
    assert client.get(path, headers=author).status_code == 404


# --- 通知 -----------------------------------------------------------------

def test_notifications_never_mention_inside_any_restricted_mode(client):
    actor = login(client, REPLIER)
    source = ('[posteronly]@wei-wei[/posteronly] '
              '[allowviewers=qiao-bei]@jiang-he[/allowviewers]')
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': source, 'intentId': 'w805-mention-modes'})
    assert posted.status_code == 200
    post_id = posted.json()['postId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute("SELECT user_id,kind FROM notifications WHERE event_key=? ORDER BY user_id,kind",
                          (f'mention:{post_id}',)).fetchall()
    assert rows == []


def test_public_mention_still_notifies_beside_restricted_span(client):
    actor = login(client, REPLIER)
    source = '@wei-wei [posteronly]@jiang-he[/posteronly]'
    posted = client.post('/api/v1/discussions/102/replies', headers=actor, json={
        'sourceMarkdown': source, 'intentId': 'w805-mention-public-mixed'})
    assert posted.status_code == 200
    post_id = posted.json()['postId']
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        rows = db.execute("SELECT user_id FROM notifications WHERE event_key=?", (f'mention:{post_id}',)).fetchall()
    assert rows == [('user-u',)]


# --- 缓存 -----------------------------------------------------------------

def test_reply_cache_is_per_transaction_and_never_leaks_between_reads(client):
    set_floor(client, '[replyview]CACHE-SECRET[/replyview]')
    reader = login(client, REPLIER)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        number = db.execute('SELECT MAX(post_number)+1 FROM posts WHERE topic_id=102').fetchone()[0]
        db.execute('''INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version)
                      VALUES (102,?,'user-b','公开回复','published','2026-12-02',1)''', (number,))
        db.commit()
        row = db.execute("SELECT * FROM users WHERE forum_user_id='user-b'").fetchone()
        cache = {}
        assert can_reveal(db, row, 102, 'user-a', reply_cache=cache) is True
        db.execute("UPDATE posts SET state='withdrawn' WHERE topic_id=102 AND post_number=?", (number,))
        db.commit()
        assert can_reveal(db, row, 102, 'user-a', reply_cache=cache) is True  # 同一事务内的快照
    # 新请求、新缓存必须看到撤下后的结果。
    assert 'CACHE-SECRET' not in str(find_post(client, login(client, VERIFIED_OTHER)))


def test_policy_memoises_per_mode_and_allowlist(client):
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        reader = db.execute("SELECT * FROM users WHERE forum_user_id='user-b'").fetchone()
        policy = visibility_policy(db, reader, 102, 'user-a')
        spans = restriction_spans('[posteronly]a[/posteronly][allowviewers=qiao-bei]b[/allowviewers]'
                                  '[allowviewers=wei-wei]c[/allowviewers]')
        assert [policy.allows(span) for span in spans] == [False, True, False]
        assert policy.allows(spans[0]) is False


# --- 渲染与源码投影 -------------------------------------------------------

def test_visible_source_uses_mode_specific_placeholders():
    source = '[replyview]a[/replyview][posteronly]b[/posteronly][allowviewers=wei-wei]c[/allowviewers]'
    assert visible_source(source, False) == '【回复后可见】【仅楼主可见】【仅指定用户可见】'
    assert visible_source(source, True) == 'abc'
    assert PLACEHOLDER == '【回复后可见】' and GENERIC_LABEL == '受限内容'


def test_quote_segments_and_post_source_agree(client):
    source = '公开 [posteronly]BODY-ONLY[/posteronly] 尾部'
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        db.row_factory = sqlite3.Row
        reader = db.execute("SELECT * FROM users WHERE forum_user_id='user-b'").fetchone()
        policy = visibility_policy(db, reader, 102, 'user-a')
        assert visible_quote_segments(db, source, policy, 102, 3) == ['公开 ', ' 尾部']
        assert visible_post_source(db, source, policy, 102, 3) == '公开 【仅楼主可见】 尾部'


def test_four_modes_in_one_floor_are_each_decided(client):
    source = ('[replyview]R1[/replyview][posteronly]P1[/posteronly]'
              '[allowviewers=ruan-dang]A1[/allowviewers][replyview]R2[/replyview]')
    set_floor(client, source)
    reader = login(client, REPLIER)
    with sqlite3.connect(client.app.state.settings.db_path) as db:
        number = db.execute('SELECT MAX(post_number)+1 FROM posts WHERE topic_id=102').fetchone()[0]
        db.execute('''INSERT INTO posts (topic_id,post_number,author_id,source_markdown,state,created_at,version)
                      VALUES (102,?,'user-b','解锁回复','published','2026-12-02',1)''', (number,))
        db.commit()
    projected = find_post(client, reader)['sourceMarkdown']
    assert 'R1' in projected and 'R2' in projected
    assert 'P1' not in projected and 'A1' not in projected
    assert '【仅楼主可见】' in projected and '【仅指定用户可见】' in projected
