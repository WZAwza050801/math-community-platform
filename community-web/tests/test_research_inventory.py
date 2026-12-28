from contextlib import closing
import csv
import hashlib
import importlib
import io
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


def write_history_csv(path, columns, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture
def history_csv(tmp_path):
    columns = ('规范题号', '相差版本数', '旧稿修订', '12月8日版本')
    current = write_history_csv(tmp_path / 'current.csv', ('规范题号',), [
        {'规范题号': 'p-private'}, {'规范题号': 'p-hold'}, {'规范题号': 'p-current-only'},
    ])
    differences = write_history_csv(tmp_path / 'differences.csv', columns, [
        {'规范题号': 'p-private', '相差版本数': '1', '旧稿修订': 'r1', '12月8日版本': 'd1'},
        {'规范题号': 'p-hold', '相差版本数': '2', '旧稿修订': 'r2', '12月8日版本': 'd2'},
        {'规范题号': 'p-history-only', '相差版本数': '3', '旧稿修订': 'r3', '12月8日版本': 'd3'},
    ])
    risk = write_history_csv(tmp_path / 'risk.csv', (*columns, '首批最高级别'), [
        {'规范题号': 'p-hold', '相差版本数': '2', '旧稿修订': 'r2',
         '12月8日版本': 'd2', '首批最高级别': 'P1'},
    ])
    return {
        'current': (current, '合成当前批 2026-12-20'),
        'differences': (differences, '合成历史差异 r1'),
        'risk': (risk, '合成首批风险 r1'),
    }


def test_inventory_history_and_failed_refresh(tmp_path, snapshots):
    from scripts.research_inventory import build_inventory
    from site_app.research_inventory import open_report, read_refresh, read_report, select_findings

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
        assert report['metrics']['input_files']['count'] == 3
        assert report['metrics']['findings']['count'] == conn.execute(
            'SELECT COUNT(*) FROM inventory_findings WHERE revision=?', (first,)).fetchone()[0]
        assert report['metrics']['citation_edges']['count'] is None
        assert report['metrics']['canonical_msc_from_rep']['count'] == 1
        assert report['history'] is None
        assert all(report['metrics'][key]['count'] is None for key in (
            'history_current', 'history_differences', 'history_overlap',
            'history_risk', 'history_risk_overlap'))
        assert read_refresh(conn)['status'] == 'succeeded'
        assert select_findings(conn, first, {'issue': 'cross_source_title'}, 0)[0] == 2
        assert select_findings(conn, first, {'source': 'one', 'domain': '42', 'kind': 'problem'}, 0)[0] >= 1
    invalid = tmp_path / 'invalid.sqlite'
    invalid.write_bytes(b'invalid')
    with pytest.raises((ValueError, sqlite3.Error)):
        build_inventory(store, {**snapshots, 'source': (invalid, 'invalid')})
    with closing(open_report(store)) as conn:
        assert read_report(conn)['revision'] == first
        failure = read_refresh(conn)
        assert failure['status'] == 'failed' and failure['revision'] is None
        assert failure['error_type'] == 'DatabaseError'
        assert failure['detail'] and failure['attempted_at'].endswith('+00:00')
    missing = tmp_path / 'missing.sqlite'
    with pytest.raises(FileNotFoundError):
        build_inventory(store, {**snapshots, 'source': (missing, 'missing')})
    with closing(open_report(store)) as conn:
        assert read_report(conn)['revision'] == first
        assert read_refresh(conn)['error_type'] == 'FileNotFoundError'
    with closing(sqlite3.connect(snapshots['source'][0])) as conn, conn:
        conn.execute("DELETE FROM problems WHERE id='c3'")
    second = build_inventory(store, snapshots)
    with closing(open_report(store)) as conn:
        report = read_report(conn)
        assert report['revision'] == second
        assert report['previous']['revision'] == first
        assert report['metrics']['source_cards']['count'] == 3
        assert report['previous']['metrics']['source_cards']['count'] == 4
        assert read_refresh(conn)['status'] == 'succeeded'
        assert read_refresh(conn)['revision'] == second


def test_inventory_page_and_csv_are_private_and_read_only(guarded_site, tmp_path, snapshots, monkeypatch):
    from scripts.research_inventory import build_inventory

    store = tmp_path / 'inventory.sqlite'
    build_inventory(store, snapshots)
    with closing(sqlite3.connect(snapshots['source'][0])) as db, db:
        db.execute("DELETE FROM problems WHERE id='c3'")
    build_inventory(store, snapshots)
    invalid = tmp_path / 'invalid.sqlite'
    invalid.write_bytes(b'invalid')
    with pytest.raises(sqlite3.DatabaseError):
        build_inventory(store, {**snapshots, 'source': (invalid, 'invalid')})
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
            assert '最近刷新失败' in response.text and '上一成功版本' in response.text
            assert '本版未声明有效期' in response.text
            assert '输入快照文件' in response.text and '待整理发现' in response.text
            assert '未提供历史对照' in response.text and '五项计数均无法统计' in response.text
            assert '报告已过期' not in response.text
            assert '上一版' in response.text and '<td>-1</td>' in response.text
            assert 'Cache-Control' in response.headers and 'no-store' in response.headers['Cache-Control']
            data = client.get(export, params={'issue': 'cross_source_title', 'source': 'one'})
            assert data.status_code == 200 and 'text/csv' in data.headers['Content-Type']
            assert 'c1' in data.text and 'c2' not in data.text
            assert 'Common mathematical question' not in data.text and 'one formal statement' not in data.text
            assert client.post(page).status_code == 405
        assert client.get(page, params={'domain': '" OR TRUE'}).status_code == 422



def test_inventory_never_records_failure_into_an_input_snapshot(tmp_path, snapshots):
    from scripts.research_inventory import build_inventory

    source = snapshots['source'][0]
    original = source.read_bytes()
    with pytest.raises(ValueError, match='separate files'):
        build_inventory(source, snapshots)
    assert source.read_bytes() == original


def test_inventory_missing_expired_and_current_states(guarded_site, tmp_path, snapshots, monkeypatch):
    from scripts.research_inventory import build_inventory
    import site_app.internal_archive as module

    page, export = '/staff/data-inventory', '/staff/data-inventory/export'

    def open_site(store):
        monkeypatch.setenv('PROBLEM_INVENTORY_DB', str(store))
        return TestClient(importlib.reload(module).app, base_url='https://campus.example.edu')

    missing = tmp_path / 'missing-report.sqlite'
    with open_site(missing) as client:
        client.cookies.set('session', 'staff-session')
        response = client.get(page)
        assert response.status_code == 200
        assert '报告缺失' in response.text and '不展示零计数' in response.text
        assert '完整统计' not in response.text and '最近刷新失败' not in response.text
        assert client.get(export).status_code == 503

    store = tmp_path / 'dated-report.sqlite'
    with pytest.raises(ValueError, match='valid_until'):
        build_inventory(store, snapshots, valid_until='2026-12-20')
    with open_site(store) as client:
        client.cookies.set('session', 'staff-session')
        response = client.get(page)
        assert response.status_code == 200
        assert '报告缺失' in response.text and '最近刷新失败' in response.text
        assert '没有可用成功版本' in response.text

    build_inventory(store, snapshots, valid_until='2000-01-01T08:00:00+08:00')
    with open_site(store) as client:
        client.cookies.set('session', 'staff-session')
        response = client.get(page)
        assert response.status_code == 200
        assert '报告已过期' in response.text
        assert '2000-01-01T00:00:00Z' in response.text
        assert '最近刷新失败' not in response.text and '数据快照' in response.text

    build_inventory(store, snapshots, valid_until='2999-01-01T00:00:00Z')
    with open_site(store) as client:
        client.cookies.set('session', 'staff-session')
        response = client.get(page)
        assert response.status_code == 200
        assert '当前在声明有效期内' in response.text
        assert '报告已过期' not in response.text and '最近刷新失败' not in response.text


def test_history_counts_filters_page_and_csv(guarded_site, tmp_path, snapshots, history_csv, monkeypatch):
    from scripts.research_inventory import build_inventory
    from site_app.research_inventory import open_report, read_report, select_findings

    original = {key: path.read_bytes() for key, (path, _) in history_csv.items()}
    store = tmp_path / 'history-inventory.sqlite'
    revision = build_inventory(store, snapshots, history=history_csv)
    assert build_inventory(store, snapshots, history=history_csv) == revision
    assert {key: path.read_bytes() for key, (path, _) in history_csv.items()} == original
    checksums = {key: hashlib.sha256(path.read_bytes()).hexdigest()
                 for key, (path, _) in history_csv.items()}
    with closing(open_report(store)) as conn:
        report = read_report(conn)
        history = report['history']
        assert history['current']['count'] == 3
        assert history['differences']['count'] == 3
        assert history['overlap_count'] == 2
        assert history['risk']['count'] == 1
        assert history['risk_overlap_count'] == 1
        assert history['overlap_version_gaps'] == {'1': 1, '2': 1}
        assert history['overlap_risk_levels'] == {'P1': 1}
        assert all(history[key]['sha256'] == checksums[key] for key in history_csv)
        assert report['metrics']['findings']['count'] == conn.execute(
            'SELECT COUNT(*) FROM inventory_findings WHERE revision=?', (revision,)).fetchone()[0]
        total, rows = select_findings(conn, revision, {'issue': 'history_overlap'}, 0)
        assert total == 2 and {row['object_id'] for row in rows} == {'p-private', 'p-hold'}
        total, rows = select_findings(conn, revision, {'issue': 'history_risk_overlap'}, 0)
        assert total == 1 and rows[0]['object_id'] == 'p-hold'
        all_findings = select_findings(conn, revision, {}, None).fetchall()
        assert all(row['object_id'] != 'p-history-only' for row in all_findings)
        assert all(row['object_id'] != 'p-current-only' for row in all_findings)

    monkeypatch.setenv('PROBLEM_INVENTORY_DB', str(store))
    import site_app.internal_archive as module
    app = importlib.reload(module).app
    page, export = '/staff/data-inventory', '/staff/data-inventory/export'
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'member-session')
        assert client.get(page).status_code == 404
        assert client.get(export).status_code == 404
        client.cookies.set('session', 'staff-session')
        response = client.get(page)
        assert response.status_code == 200
        assert '历史旧稿对照' in response.text and '合成历史差异 r1' in response.text
        assert '不代表数学错误或服务器状态' in response.text
        assert f"SHA-256 {checksums['current'][:12]}" in response.text
        assert '相差 1 版' in response.text and '相差 2 版' in response.text
        for issue, expected in [('history_overlap', {'p-private', 'p-hold'}),
                                ('history_risk_overlap', {'p-hold'})]:
            response = client.get(page, params={'issue': issue})
            assert response.status_code == 200
            assert f'当前筛选共 {len(expected)} 条待整理记录' in response.text
            assert 'p-history-only' not in response.text
            download = client.get(export, params={'issue': issue})
            assert download.status_code == 200
            rows = list(csv.DictReader(io.StringIO(download.content.decode('utf-8-sig'))))
            assert {row['记录编号'] for row in rows} == expected
            assert all(row['检查项'] == issue for row in rows)
            assert 'one formal statement' not in download.text


def test_history_register_validation(tmp_path, history_csv):
    from site_app.inventory_history import compare_history

    columns = ('规范题号', '相差版本数')
    with pytest.raises(ValueError, match='Current and historical'):
        compare_history({'current': history_csv['current']})
    with pytest.raises(ValueError, match='Unknown history'):
        compare_history({**history_csv, 'unknown': history_csv['current']})

    duplicate = write_history_csv(tmp_path / 'duplicate.csv', ('规范题号',), [
        {'规范题号': 'p-private'}, {'规范题号': 'p-private'}])
    with pytest.raises(ValueError, match='duplicate UID'):
        compare_history({**history_csv, 'current': (duplicate, 'duplicate')})
    empty_uid = write_history_csv(tmp_path / 'empty-uid.csv', ('规范题号',), [{'规范题号': ''}])
    with pytest.raises(ValueError, match='empty UID'):
        compare_history({**history_csv, 'current': (empty_uid, 'empty UID')})

    for key in ('current', 'differences', 'risk'):
        missing = write_history_csv(tmp_path / f'missing-{key}.csv', (' unrelated ',), [])
        with pytest.raises(ValueError, match='lacks columns'):
            compare_history({**history_csv, key: (missing, 'missing columns')})
    empty_difference = write_history_csv(tmp_path / 'empty-difference.csv', ('规范题号',), [])
    with pytest.raises(ValueError, match='相差版本数'):
        compare_history({**history_csv, 'differences': (empty_difference, 'empty difference')})
    empty_risk = write_history_csv(tmp_path / 'empty-risk.csv', columns, [])
    with pytest.raises(ValueError, match='首批最高级别'):
        compare_history({**history_csv, 'risk': (empty_risk, 'empty risk')})

    for key in ('differences', 'risk'):
        fields = (*columns, '首批最高级别') if key == 'risk' else columns
        row = {'规范题号': 'p-private', '相差版本数': 'not-a-number'}
        if key == 'risk':
            row['首批最高级别'] = 'P1'
        invalid = write_history_csv(tmp_path / f'invalid-{key}.csv', fields, [row])
        with pytest.raises(ValueError, match='invalid version gap'):
            compare_history({**history_csv, key: (invalid, 'invalid gap')})

    outside = write_history_csv(tmp_path / 'outside.csv', (*columns, '首批最高级别'), [
        {'规范题号': 'p-outside', '相差版本数': '1', '首批最高级别': 'P2'}])
    with pytest.raises(ValueError, match='outside'):
        compare_history({**history_csv, 'risk': (outside, 'outside')})

    empty_current = write_history_csv(tmp_path / 'valid-empty-current.csv', ('规范题号',), [])
    summary, findings = compare_history({**history_csv, 'current': (empty_current, 'valid empty')})
    assert summary['current']['count'] == 0 and summary['overlap_count'] == 0
    assert summary['risk_overlap_count'] == 0 and findings == []
