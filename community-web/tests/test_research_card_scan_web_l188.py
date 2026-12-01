import importlib
import sqlite3

from fastapi.testclient import TestClient

from scripts.research_card_draft_scan_l188 import scan
from site_app.db import init_db
from site_app.problem_editorial_store import MARKER, digest


def test_card_scan_filters_and_detail_reject_stale_results(tmp_path, monkeypatch):
    index, editorial, audit = (tmp_path / name for name in ('index.sqlite', 'editorial.sqlite', 'audit.sqlite'))
    init_db(index)
    with sqlite3.connect(index) as db:
        db.executescript('''
          CREATE TABLE research_meta(uid TEXT PRIMARY KEY);
          CREATE TABLE research_cards (id TEXT PRIMARY KEY,canonical_uid TEXT,statement TEXT,label TEXT,paper_status TEXT,
             flagged INTEGER,source_title TEXT,source_url TEXT,source_year INTEGER,source_dataset TEXT,source_id TEXT,source_license TEXT);
          CREATE TABLE research_suggestions (card_id TEXT,canonical_uid TEXT,other_card TEXT,verdict TEXT,source TEXT);
        ''')
        db.executemany('INSERT INTO research_cards VALUES (?,NULL,?,NULL,NULL,0,?,NULL,NULL,NULL,NULL,NULL)', [
            ('c1', r'Broken $\unknownxyz{x}$', 'One'),
            ('c2', r'Outside \partial', 'Two'),
            ('c3', 'Source three', 'Three'),
            ('c4', 'Plain text', 'Four'),
        ])
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE card_editorial_history(card_id TEXT,revision INTEGER,source_hash TEXT,
            source_text TEXT,title TEXT,markdown TEXT,origin TEXT,provenance TEXT,saved_at TEXT)''')
        db.execute('INSERT INTO card_editorial_history VALUES (?,?,?,?,?,?,?,?,?)',
            ('c3', 1, digest('Source three'), 'Source three', 'Three', MARKER+'\n## Three\n\nUnclosed $x', 'machine', '{}', 'time'))
    scan(index, editorial, audit)
    for key, value in {'SITE_ENV':'test', 'DEMO_FIXTURES':'0', 'COMMUNITY_DB':str(index),
                       'PROBLEM_EDITORIAL_DB':str(editorial), 'PROBLEM_CARD_AUDIT_DB':str(audit),
                       'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv('PROBLEM_METADATA_DB', raising=False)
    monkeypatch.delenv('PROBLEM_REVIEW_DB', raising=False)
    import site_app.internal_archive as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        for kind, present, absent in [('math','c1','c2'), ('bare','c2','c1'), ('syntax','c3','c4'),
                                      ('raw','c4','c3'), ('any','c1','c4')]:
            response = client.get('/internal/cards', params={'issue':kind})
            assert response.status_code == 200
            assert f'/internal/cards/{present}' in response.text
            assert f'/internal/cards/{absent}' not in response.text
        metadata = tmp_path / 'metadata.sqlite'
        with sqlite3.connect(metadata) as db:
            db.execute('CREATE TABLE card_statement_hash(card_id TEXT,canonical_uid TEXT,sha256 TEXT)')
            db.execute('CREATE TABLE problems(id TEXT,msc_primary TEXT,msc_secondary_json TEXT)')
            db.executemany('INSERT INTO card_statement_hash VALUES (?,NULL,?)',
                [('c1', digest(r'Broken $\unknownxyz{x}$')), ('c2', digest(r'Outside \partial'))])
            db.executemany('INSERT INTO problems VALUES (?,?,?)', [('c1','11A05','[]'),('c2','20A05','[]')])
        monkeypatch.setenv('PROBLEM_METADATA_DB', str(metadata))
        combined = client.get('/internal/cards?issue=math&msc=11')
        assert combined.status_code == 200 and '/internal/cards/c1' in combined.text
        assert '/internal/cards/c2' not in combined.text
        assert '查看全部题卡</a>' not in client.get('/internal/cards?unlinked=1&issue=any').text
        monkeypatch.delenv('PROBLEM_METADATA_DB', raising=False)
        assert '公式排版提示' in client.get('/internal/cards/c1').text
        assert '疑似裸 LaTeX 命令' in client.get('/internal/cards/c2').text
        assert '公式定界符待核对' in client.get('/internal/cards/c3').text
        assert client.get('/internal/cards?issue=not-a-filter').status_code == 422
        with sqlite3.connect(index) as db:
            db.execute("UPDATE research_cards SET statement='changed source' WHERE id='c2'")
        with sqlite3.connect(editorial) as db:
            db.execute("UPDATE card_editorial_history SET markdown='changed draft' WHERE card_id='c3'")
        assert '/internal/cards/c2' not in client.get('/internal/cards?issue=bare').text
        unscanned = client.get('/internal/cards?issue=unscanned').text
        assert '/internal/cards/c2' in unscanned and '/internal/cards/c3' in unscanned
        assert '扫描结果与当前内容不匹配' in client.get('/internal/cards/c2').text
        with sqlite3.connect(audit) as db:
            db.execute("UPDATE scan_manifest SET renderer_sha256='wrong'")
        assert client.get('/internal/cards?issue=any').status_code == 503
        assert '扫描暂不可用' in client.get('/internal/cards/c1').text
