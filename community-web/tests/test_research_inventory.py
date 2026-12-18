from contextlib import closing
import importlib
import sqlite3

import pytest
from fastapi.testclient import TestClient

from test_research_role_boundary_l184 import guarded_site


@pytest.fixture
def snapshots(tmp_path):
    data = {}
    for kind, sql in {
        'source': """
            CREATE TABLE problems(id TEXT, canonical_uid TEXT, title TEXT, self_contained TEXT,
                label TEXT, msc_primary TEXT, arxiv_id TEXT, source_dataset_id TEXT, source_id TEXT);
            INSERT INTO problems VALUES
                ('c1','p-private','Common mathematical question','one formal statement','real_open','42B20',NULL,'one','1'),
                ('c2','p-private','Common mathematical question','one formal statement','real_open','42B20',NULL,'two','2'),
                ('c3',NULL,'Index of mathematical problems',NULL,'source_index',NULL,NULL,'one','3'),
                ('c4','p-hold','Known theorem','proved statement','solved_in_paper','49Q10',NULL,'one','4');
            CREATE TABLE canonical_problem(canonical_uid TEXT,rep_card_id TEXT,msc_primary TEXT,status TEXT);
            INSERT INTO canonical_problem VALUES ('p-private','c1',NULL,'open'), ('p-hold','c4','49Q10','solved');
            CREATE TABLE source_datasets(id TEXT,name TEXT,url TEXT,license TEXT);
            INSERT INTO source_datasets VALUES ('one','Source One','https://example.org','CC BY'),
                                               ('two','Source Two',NULL,NULL);
            CREATE TABLE msc_code(code TEXT);
            INSERT INTO msc_code VALUES ('42B20'), ('49Q10');
        """,
        'archive': """
            CREATE TABLE problems(problem_uid TEXT);
            INSERT INTO problems VALUES ('p-private'), ('p-hold');
            CREATE TABLE research_meta(uid TEXT, review_state TEXT);
            INSERT INTO research_meta VALUES ('p-private','draft'), ('p-hold','blocked');
        """,
        'trial': """
            CREATE TABLE problems(problem_uid TEXT);
            INSERT INTO problems VALUES ('p-private');
            CREATE TABLE research_meta(uid TEXT, review_state TEXT);
            INSERT INTO research_meta VALUES ('p-private','draft');
        """,
    }.items():
        path = tmp_path / f'{kind}.sqlite'
        with closing(sqlite3.connect(path)) as conn:
            conn.executescript(sql)
        data[kind] = (path, f'{kind} 2026-12-06 v1')
    return data


def test_inventory_history_and_failed_refresh(tmp_path, snapshots):
    from scripts.research_inventory import build_inventory
    from site_app.research_inventory import open_report, read_report, select_findings

    store = tmp_path / 'inventory.sqlite'
    original = {key: path.read_bytes() for key, (path, _) in snapshots.items()}
    first = build_inventory(store, snapshots)
    assert build_inventory(store, snapshots) == first
    assert {key: path.read_bytes() for key, (path, _) in snapshots.items()} == original
    with closing(open_report(store)) as conn:
        report = read_report(conn)
        assert report['metrics']['source_cards']['count'] == 4
        assert report['metrics']['source_canonical']['count'] == 2
        assert report['metrics']['unlinked_cards']['count'] == 1
        assert report['metrics']['trial_problems']['count'] == 1
        assert report['metrics']['citation_edges']['count'] is None
        assert report['metrics']['canonical_msc_from_rep']['count'] == 1
        assert select_findings(conn, first, {'issue': 'cross_source_title'}, 0)[0] == 2
        assert select_findings(conn, first, {'source': 'one', 'domain': '42', 'kind': 'problem'}, 0)[0] >= 1
    invalid = tmp_path / 'invalid.sqlite'
    invalid.write_bytes(b'invalid')
    with pytest.raises((ValueError, sqlite3.Error)):
        build_inventory(store, {**snapshots, 'source': (invalid, 'invalid')})
    with closing(open_report(store)) as conn:
        assert read_report(conn)['revision'] == first
    with closing(sqlite3.connect(snapshots['source'][0])) as conn, conn:
        conn.execute("DELETE FROM problems WHERE id='c3'")
    second = build_inventory(store, snapshots)
    with closing(open_report(store)) as conn:
        report = read_report(conn)
        assert report['revision'] == second
        assert report['previous']['revision'] == first
        assert report['metrics']['source_cards']['count'] == 3
        assert report['previous']['metrics']['source_cards']['count'] == 4


def test_inventory_page_and_csv_are_private_and_read_only(guarded_site, tmp_path, snapshots, monkeypatch):
    from scripts.research_inventory import build_inventory

    store = tmp_path / 'inventory.sqlite'
    build_inventory(store, snapshots)
    with closing(sqlite3.connect(snapshots['source'][0])) as db, db:
        db.execute("DELETE FROM problems WHERE id='c3'")
    build_inventory(store, snapshots)
    monkeypatch.setenv('PROBLEM_INVENTORY_DB', str(store))
    import site_app.internal_archive as module
    app = importlib.reload(module).app
    page, export = '/staff/data-inventory', '/staff/data-inventory/export'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        assert client.get(page, follow_redirects=False).status_code == 303
        client.cookies.set('session', 'member-session')
        assert client.get(page).status_code == 404
        assert client.get(export).status_code == 404
        for account in ('reviewer-session', 'staff-session'):
            client.cookies.set('session', account)
            response = client.get(page, params={'issue': 'cross_source_title', 'source': 'one'})
            assert response.status_code == 200
            assert '题库数据盘点' in response.text and '数据快照' in response.text
            assert '上一版' in response.text and '<td>-1</td>' in response.text
            assert 'Cache-Control' in response.headers and 'no-store' in response.headers['Cache-Control']
            data = client.get(export, params={'issue': 'cross_source_title', 'source': 'one'})
            assert data.status_code == 200 and 'text/csv' in data.headers['Content-Type']
            assert 'c1' in data.text and 'c2' not in data.text
            assert 'Common mathematical question' not in data.text and 'one formal statement' not in data.text
            assert client.post(page).status_code == 405
        assert client.get(page, params={'domain': '" OR TRUE'}).status_code == 422
