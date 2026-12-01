import sqlite3

import pytest

from site_app.problem_editorial_store import MARKER, digest, snapshot
from site_app.research_card_editorial_l188 import initialize, read_card_draft, save_card_draft


def make_stores(tmp_path):
    site, editorial = tmp_path / 'site.sqlite', tmp_path / 'editorial.sqlite'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT PRIMARY KEY, canonical_uid TEXT, statement TEXT)')
        db.executemany('INSERT INTO research_cards VALUES(?,?,?)', [
            ('card1', None, 'Original $x$'), ('linked', 'p1', 'Linked $x$')])
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT PRIMARY KEY,markdown TEXT)')
        db.execute('CREATE TABLE editorial_history(uid TEXT,revision INTEGER)')
        db.execute("INSERT INTO editorial VALUES('p1','existing')")
    return site, editorial


def test_history_staleness_conflicts_and_restore(tmp_path):
    site, editorial = make_stores(tmp_path)
    assert initialize(editorial) is True
    assert initialize(editorial) is False
    source = digest('Original $x$')
    md = MARKER + '\n## The question\n\nOriginal $x$'
    assert save_card_draft(site, editorial, 'card1', source, 'Title', md, 'manual', 'source formatting', 0) == 1
    assert save_card_draft(site, editorial, 'card1', source, 'Title', md, 'manual', 'source formatting', 0) == 1
    current = read_card_draft(editorial, 'card1', 'Original $x$')
    assert current['revision'] == 1 and current['markdown'] == md and not current['stale']
    with pytest.raises(ValueError):
        save_card_draft(site, editorial, 'card1', source, 'Changed', md, 'manual', 'source formatting', 0)
    with pytest.raises(ValueError):
        save_card_draft(site, editorial, 'linked', digest('Linked $x$'), 'Title', md, 'manual', 'source formatting', 0)
    with sqlite3.connect(site) as db:
        db.execute("UPDATE research_cards SET statement='New source' WHERE id='card1'")
    assert read_card_draft(editorial, 'card1', 'New source')['stale']
    with pytest.raises(ValueError):
        save_card_draft(site, editorial, 'card1', source, 'Title', md, 'manual', 'source formatting', 1)
    revised = MARKER + '\n## New question\n\nNew source'
    assert save_card_draft(site, editorial, 'card1', digest('New source'), 'New title', revised, 'machine', 'model and batch', 1) == 2
    backup = tmp_path / 'restored.sqlite'
    snapshot(editorial, backup)
    with sqlite3.connect(backup) as db:
        assert db.execute('SELECT source_text FROM card_editorial_history ORDER BY revision').fetchall() == [
            ('Original $x$',), ('New source',)]
        assert db.execute('SELECT markdown FROM editorial WHERE uid=?', ('p1',)).fetchone() == ('existing',)
    assert read_card_draft(backup, 'card1', 'New source')['revision'] == 2


def test_migration_and_validation_fail_closed(tmp_path):
    site, editorial = make_stores(tmp_path)
    with pytest.raises(FileNotFoundError):
        initialize(tmp_path / 'missing.sqlite')
    unrelated = tmp_path / 'unrelated.sqlite'
    with sqlite3.connect(unrelated) as db:
        db.execute('CREATE TABLE unrelated(id)')
    with pytest.raises(ValueError):
        initialize(unrelated)
    initialize(editorial)
    with pytest.raises(ValueError):
        save_card_draft(site, editorial, 'card1', digest('Original $x$'), 'Title', 'plain', 'manual', 'source formatting', 0)
    with pytest.raises(ValueError):
        save_card_draft(site, editorial, 'card1', digest('Original $x$'), 'Title', MARKER + '\n## Title', 'reviewed', 'source formatting', 0)
    assert read_card_draft(editorial, 'card1', 'Original $x$') is None


def test_card_page_displays_source_bound_draft_and_falls_back(tmp_path, monkeypatch):
    import importlib
    from fastapi.testclient import TestClient
    from site_app.db import init_db

    site, editorial = make_stores(tmp_path)
    init_db(site)
    with sqlite3.connect(site) as db:
        db.executescript('''
            ALTER TABLE research_cards ADD COLUMN label TEXT;
            ALTER TABLE research_cards ADD COLUMN paper_status TEXT;
            ALTER TABLE research_cards ADD COLUMN flagged INTEGER;
            ALTER TABLE research_cards ADD COLUMN source_title TEXT;
            ALTER TABLE research_cards ADD COLUMN source_url TEXT;
            ALTER TABLE research_cards ADD COLUMN source_year INTEGER;
            ALTER TABLE research_cards ADD COLUMN source_dataset TEXT;
            ALTER TABLE research_cards ADD COLUMN source_id TEXT;
            ALTER TABLE research_cards ADD COLUMN source_license TEXT;
            CREATE TABLE research_suggestions(card_id,canonical_uid,other_card,verdict,source);
            CREATE TABLE research_meta(uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
                statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
        ''')
    initialize(editorial)
    text = MARKER + '\n## Readable title\n\nFormatted $x$ <script>alert(1)</script>'
    save_card_draft(site, editorial, 'card1', digest('Original $x$'), 'Readable title', text, 'manual', 'source', 0)
    for key, value in {'SITE_ENV':'test', 'DEMO_FIXTURES':'0', 'COMMUNITY_DB':str(site),
                       'PROBLEM_EDITORIAL_DB':str(editorial), 'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('PROBLEM_METADATA_DB', raising=False)
    monkeypatch.delenv('PROBLEM_REVIEW_DB', raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        page = client.get('/internal/cards/card1')
        assert page.status_code == 200 and 'Readable title' in page.text
        assert '<div hidden><h2 id="problem-statement">' in page.text
        assert '人工排版稿 · 待数学核对' in page.text and 'Formatted $x$' in page.text
        assert 'Original $x$' in page.text and '&lt;script&gt;' in page.text and '<script>alert(1)' not in page.text
        import json
        with sqlite3.connect(site) as db:
            db.execute("INSERT INTO research_cards(id,statement,source_title) VALUES('card2','Original title. Other $y$','Dataset')")
        save_card_draft(site, editorial, 'card2', digest('Original title. Other $y$'), 'Original title',
                        MARKER + '\n## Original title\n\nOther $y$', 'machine',
                        json.dumps({'kind': 'l188_external_exact_title_v1'}), 0)
        listed = client.get('/internal/cards', params={'unlinked':1, 'q':'Other'})
        assert listed.status_code == 200 and '>Original title</a>' in listed.text
        assert '自动分离原题名' in listed.text
        detail = client.get('/internal/cards/card2')
        assert '自动分离原题名' in detail.text and '正文和公式待数学核对' in detail.text
        with sqlite3.connect(site) as db:
            db.execute("INSERT INTO research_cards(id,statement,source_title) VALUES('card3','Spaced title. Other $y$','Dataset')")
        save_card_draft(site, editorial, 'card3', digest('Spaced title. Other $y$'), 'Spaced title',
                        MARKER + '\n## Spaced title\n\nOther $y$', 'machine',
                        json.dumps({'kind': 'l188_external_spaced_math_v1'}), 0)
        assert '自动调整公式定界符' in client.get('/internal/cards/card3').text
        assert '自动调整公式定界符' in client.get('/internal/cards', params={'unlinked':1, 'q':'Spaced title'}).text
        with sqlite3.connect(site) as db:
            db.execute("INSERT INTO research_cards(id,statement,source_title) VALUES('card4','Source $z$ text','Dataset')")
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind': 'l188_machine_topic_label_v1'}), 0)
        assert '机器生成主题 · 原文及公式待核对' in client.get('/internal/cards/card4').text
        assert '机器生成主题 · 原文及公式待核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind': 'l188_topic_simple_math_v1'}), 1)
        assert '机器主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards/card4').text
        assert '机器主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind': 'l188_topic_paragraphs_v1'}), 2)
        assert '机器主题 · 自动分段 · 待数学核对' in client.get('/internal/cards/card4').text
        assert '机器主题 · 自动分段 · 待数学核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind': 'l188_existing_machine_topic_label_v1'}), 3)
        assert '机器生成主题 · 正文及公式待数学核对' in client.get('/internal/cards/card4').text
        assert '机器生成主题 · 正文及公式待数学核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind':'l188_existing_card_simple_math_v1',
                                    'previous_kind':'l188_existing_machine_topic_label_v1'}), 4)
        assert '机器生成主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards/card4').text
        assert '机器生成主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        save_card_draft(site, editorial, 'card4', digest('Source $z$ text'), 'Machine topic title',
                        MARKER + '\n## Machine topic title\n\nSource $z$ text', 'machine',
                        json.dumps({'kind':'l188_existing_card_ascii_math_v1','machine_topic':True}), 5)
        assert '机器生成主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards/card4').text
        assert '机器生成主题 · 部分符号排版 · 待数学核对' in client.get('/internal/cards', params={'unlinked':1,'q':'Source $z$'}).text
        with sqlite3.connect(site) as db:
            db.execute("INSERT INTO research_cards(id,statement,source_title) VALUES('card5','Notation $ x=1 $','Dataset')")
        save_card_draft(site, editorial, 'card5', digest('Notation $ x=1 $'), 'Notation',
                        MARKER + '\n## Notation\n\n$x=1$', 'machine',
                        json.dumps({'kind': 'l188_external_spaced_notation_v1'}), 0)
        assert '自动调整公式定界符' in client.get('/internal/cards/card5').text
        assert '自动调整公式定界符' in client.get('/internal/cards', params={'unlinked':1,'q':'Notation'}).text
        with sqlite3.connect(site) as db:
            db.execute("UPDATE research_cards SET statement='Changed title. Other $y$' WHERE id='card2'")
        listed = client.get('/internal/cards', params={'unlinked':1, 'q':'Other'})
        assert '>Dataset</a>' in listed.text and '>Original title</a>' not in listed.text
        save_card_draft(site, editorial, 'card1', digest('Original $x$'), 'Alternative title', text, 'manual', 'source', 1)
        assert '<div class="problem-section-heading"><h2 id="problem-statement">' in client.get('/internal/cards/card1').text
        with sqlite3.connect(site) as db:
            db.execute("UPDATE research_cards SET statement='Changed original' WHERE id='card1'")
        page = client.get('/internal/cards/card1')
        assert '整理稿基于旧版原文' in page.text and 'Changed original' in page.text
        assert '<div class="problem-section-heading"><h2 id="problem-statement">' in page.text
        assert 'Formatted $x$' not in page.text
        with sqlite3.connect(site) as db:
            db.execute("UPDATE research_cards SET statement='Original $x$',canonical_uid='p1' WHERE id='card1'")
        assert 'Formatted $x$' not in client.get('/internal/cards/card1').text
        monkeypatch.setenv('PROBLEM_EDITORIAL_DB', str(tmp_path / 'missing.sqlite'))
        with sqlite3.connect(site) as db:
            db.execute("UPDATE research_cards SET canonical_uid=NULL WHERE id='card1'")
        page = client.get('/internal/cards/card1')
        assert page.status_code == 200 and '整理稿暂不可用' in page.text and 'Original $x$' in page.text
