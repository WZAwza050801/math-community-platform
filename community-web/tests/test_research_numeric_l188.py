import importlib
import sqlite3

from fastapi.testclient import TestClient

from scripts.research_numeric_scan_l188 import scan
from site_app.problem_editorial_store import MARKER,digest,initialize,save_draft
from site_app.research_numeric_l188 import numeric_available,numeric_for


def test_numeric_hints_are_version_bound_and_visible_in_review_queue(tmp_path,monkeypatch):
    from site_app.db import init_db
    site,editorial,audit=(tmp_path/name for name in ('site.sqlite','editorial.sqlite','numeric.sqlite'))
    init_db(site)
    source='Assume n=2 and p=5.'
    with sqlite3.connect(site) as db:
        db.executescript('''CREATE TABLE research_meta (uid TEXT PRIMARY KEY,rep_card TEXT,review_state TEXT,source_status TEXT,
            statement_state TEXT,statement_mode TEXT,variant TEXT,rep_label TEXT,rep_paper_status TEXT,rep_flagged INTEGER);
            CREATE TABLE research_cards (id TEXT,canonical_uid TEXT);
            CREATE TABLE research_events (id INTEGER,uid TEXT,kind TEXT,year TEXT,source_card TEXT,source_arxiv TEXT,source_url TEXT);''')
        db.execute("INSERT INTO problems VALUES('p1','Title',?,'','pending_verification','overall',NULL,'[]')",(source,))
        db.execute("INSERT INTO research_meta(uid,rep_card) VALUES('p1','c1')")
        db.execute("INSERT INTO research_cards VALUES('c1','p1')")
    initialize(site,editorial)
    old=MARKER+'\n## Title\n\nAssume n=2.'
    save_draft(editorial,'p1',digest(source),'Title',old,'machine',status='pending_review')
    scan(site,editorial,audit)
    assert numeric_available(audit)
    assert numeric_for(audit,'p1',1,digest(source),old)=={'missing':['5'],'added':[]}
    assert numeric_for(audit,'p1',2,digest(source),old) is None
    for key,value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','PROBLEM_RESEARCH_ACCESS':'loopback',
                      'COMMUNITY_DB':str(site),'PROBLEM_EDITORIAL_DB':str(editorial),'PROBLEM_NUMERIC_AUDIT_DB':str(audit)}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('PROBLEM_METADATA_DB',raising=False)
    import site_app.internal_archive as module
    module=importlib.reload(module)
    with TestClient(module.app) as client:
        queue=client.get('/internal/editorial?view=numeric_missing')
        assert queue.status_code==200 and 'p1' in queue.text and '不能据此判断数学错误' in queue.text
        detail=client.get('/internal/editorial/p1')
        assert detail.status_code==200 and '原文中出现、稿件中未直接出现：5' in detail.text
        with sqlite3.connect(site) as db:
            db.execute('UPDATE problems SET statement=? WHERE problem_uid=?',('Changed source.','p1'))
        assert '数字字面值对照线索' not in client.get('/internal/editorial/p1').text
        assert '/internal/editorial/p1' not in client.get('/internal/editorial?view=numeric_missing').text
        with sqlite3.connect(site) as db:
            db.execute('UPDATE problems SET statement=? WHERE problem_uid=?',(source,'p1'))
        updated=MARKER+'\n## Title\n\nAssume n=2 and p=5.'
        save_draft(editorial,'p1',digest(source),'Title',updated,'machine',expected_revision=1,status='pending_review')
        assert '数字字面值对照线索' not in client.get('/internal/editorial/p1').text
        assert '/internal/editorial/p1' not in client.get('/internal/editorial?view=numeric_missing').text
    with sqlite3.connect(audit) as db:db.execute("UPDATE manifest SET scanner_sha256='outdated'")
    assert not numeric_available(audit)
