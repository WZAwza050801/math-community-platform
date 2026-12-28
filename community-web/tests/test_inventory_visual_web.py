"""P58 原版卡片结构必须继续使用真实、只读的盘点报告。"""
from contextlib import closing
from html import unescape
import importlib
import re

from fastapi.testclient import TestClient

from test_research_inventory import history_csv, snapshots  # noqa: F401  (pytest fixtures)
from test_research_role_boundary_l184 import guarded_site  # noqa: F401  (pytest fixture)


def text(fragment):
    return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', fragment)).split())


def test_inventory_visual_uses_real_metrics_and_existing_actions(
        guarded_site, tmp_path, snapshots, history_csv, monkeypatch):  # noqa: F811
    from scripts.research_inventory import build_inventory
    from site_app.research_inventory import open_report, read_report

    store = tmp_path / 'visual-inventory.sqlite'
    build_inventory(store, snapshots, valid_until='2999-01-01T00:00:00Z', history=history_csv)
    with closing(open_report(store)) as connection:
        payload = read_report(connection)
    monkeypatch.setenv('PROBLEM_INVENTORY_DB', str(store))
    import site_app.internal_archive as module
    app = importlib.reload(module).app
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'staff-session')
        response = client.get('/staff/data-inventory')
        assert response.status_code == 200
        assert 'no-store' in response.headers['Cache-Control']
        assert '/static/research-inventory.css?v=p58-r1' in response.text

    heading = re.search(r'<h1>(.*?)</h1>', response.text, re.S)
    assert heading and text(heading.group(1)) == '题库治理 Archive health'
    cards = re.findall(
        r'<div class="inventory-core-card" data-metric="([^"]+)">'
        r'<span>(.*?)</span><strong>(.*?)</strong><small>(.*?)</small></div>',
        response.text, re.S)
    keys = ('source_cards', 'source_canonical', 'trial_problems', 'archive_problems')
    assert [card[0] for card in cards] == list(keys)
    assert [text(card[2]) for card in cards] == [
        f"{payload['metrics'][key]['count']:,}" for key in keys]
    for card, key in zip(cards, keys):
        assert text(card[1]) == payload['metrics'][key]['title']
        assert text(card[3]) == payload['metrics'][key]['basis']

    issue_keys = ('history_overlap', 'missing_license', 'canonical_missing_msc',
                  'unlinked', 'history_risk_overlap')
    rows = re.findall(
        r'<a href="([^"]+)" data-issue="([^"]+)">.*?'
        r'<span class="inventory-issue-count">(.*?)</span></a>',
        response.text, re.S)
    assert [row[1] for row in rows] == list(issue_keys)
    metric_keys = dict(zip(issue_keys, (
        'history_overlap', 'missing_license', 'canonical_missing_msc',
        'unlinked_cards', 'history_risk_overlap')))
    for href, key, actual in rows:
        assert href == f'/staff/data-inventory?issue={key}#findings'
        count = payload['metrics'][metric_keys[key]]['count']
        expected = '无法统计' if count is None else f'{count:,}'
        assert text(actual) == f'{expected} 项'

    history_values = re.findall(
        r'<div><span>[^<]*</span><strong>([^<]*)</strong></div>', response.text)
    assert history_values == ['3', '3', '2', '1', '1']
    assert ('href="/staff/data-inventory?issue=history_overlap#findings">查看差异 →</a>'
            in response.text)
    assert ('class="inventory-export-primary" href="/staff/data-inventory/export"'
            in response.text)
    assert 'id="findings" class="inventory-panel inventory-records"' in response.text
    assert 'method="get"' in response.text
    for element_id in ('inventory-snapshot', 'inventory-counts', 'inventory-sources'):
        assert f'id="{element_id}"' in response.text
    for design_placeholder in ('16,250', '12,786', '12,753', '40 / 40', '218 / 218'):
        assert design_placeholder not in response.text


def test_inventory_visual_missing_report_has_no_fake_summary(
        guarded_site, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv('PROBLEM_INVENTORY_DB', str(tmp_path / 'missing.sqlite'))
    import site_app.internal_archive as module
    app = importlib.reload(module).app
    with TestClient(app, base_url='https://campus.example.edu') as client:
        client.cookies.set('session', 'staff-session')
        response = client.get('/staff/data-inventory')
        assert response.status_code == 200
    heading = re.search(r'<h1>(.*?)</h1>', response.text, re.S)
    assert heading and text(heading.group(1)) == '题库治理 Archive health'
    assert '报告缺失' in response.text and '不展示零计数' in response.text
    assert 'class="inventory-core-card"' not in response.text
    assert 'class="inventory-issue-list"' not in response.text
    assert 'class="inventory-export-primary"' not in response.text
    for design_placeholder in ('16,250', '12,786', '12,753', '40 / 40', '218 / 218'):
        assert design_placeholder not in response.text
