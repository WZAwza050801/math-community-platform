"""P41 campus graph on a disposable two-problem catalog."""
from contextlib import closing
import json
import re
import sqlite3

from test_trial_catalog_reading import reading


def seed_graph(out):
    with closing(sqlite3.connect(out / 'index.sqlite')) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""SELECT r.uid,r.version,e.source_sha,e.content_sha,m.rep_card
                             FROM trial_releases r JOIN trial_editions e USING(uid,version)
                             JOIN research_meta m ON m.uid=r.uid""").fetchall()
    common = dict(name='Hausdorff 测度与维数', domain='几何与拓扑', use='用余维一测度表达界面面积',
                  notes='用小尺度覆盖定义测度，再看界面面积如何计算。', mastery='能用小尺度覆盖写出测度。', supplement=None)
    skills = [
        common,
        dict(name='Borel 与 Lebesgue 测度', domain='分析、测度及函数空间', use='识别体积和零测修改条件',
             notes='体积在零测修改下不变。', mastery='辨别集合的可测性。', supplement=None),
        dict(name='可求长性、面积公式与几何测度', domain='几何与拓扑', use='理解面积公式的适用条件',
             notes='把界面写成可求长集，辨认可测法向量。', mastery='理解切平面与面积公式的关系。', supplement='核对约化边界。'),
        dict(name='Riemann 度量、联络与测地线', domain='几何与拓扑', use='读球面距离与等距构型',
             notes='从度量出发读懂测地线方程。', mastery='辨认长度极值。', supplement=None),
    ]
    data = {row['uid']: dict(row, title='多气泡等周问题' if row['uid'] == 'a' else '球面覆盖问题 $W_2$',
                             field='分析与几何', topic='等周问题', locator='合成阅读材料 · 第 3 页',
                             skills=skills if row['uid'] == 'a' else [common, dict(name='面积', domain=None,
                             use=None, notes='试读建议。', mastery=None, supplement=None)]) for row in rows}
    (out / 'reading-graph.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')


def test_graph_and_node_roundtrip(reading):
    client, out = reading
    assert '暂时没有' in client.get('/mathlib-graph').text
    seed_graph(out)
    path = '/mathlib-graph/a'
    assert path in client.get('/problems/a').text
    assert '前置知识图谱' in client.get('/mathlib-graph').text
    page = client.get(path)
    assert page.status_code == 200 and 'no-store' in page.headers['cache-control']
    assert 'campus-graph.css' in page.text and 'campus-graph.js' in page.text
    assert page.text.count('<path data-start=') == 12 and '文字版阅读路径' in page.text
    assert 'href="/problems/a#problem-sources"' in page.text
    hrefs = re.findall(r'id="[^"]+" href="(/mathlib-graph/a/nodes/[^"]+)" data-note=', page.text)
    assert len(set(hrefs)) == 11
    for href in hrefs:
        node = client.get(href)
        assert node.status_code == 200 and 'no-store' in node.headers['cache-control']
        assert '返回图谱' in node.text and '相邻节点' in node.text and '合成阅读材料' in node.text
        assert href.replace('/nodes/', '#') in node.text
    skill = next(href for href in hrefs if '/skill-' in href)
    detail = client.get(skill)
    assert '学习目标' in detail.text and '球面覆盖问题' in detail.text
    assert client.get(skill.replace('/a/', '/b/')).status_code == 200
    assert '<span data-problem-math>球面覆盖问题 $W_2$</span>' in detail.text
    assert client.get(path + '/nodes/missing').status_code == 404
    assert client.get('/mathlib-graph/absent').status_code == 404
    client.cookies.clear()
    for route in ('/mathlib-graph', path, skill):
        assert client.get(route, follow_redirects=False).status_code == 303


def test_exclude_drifted_and_unavailable_graphs(reading):
    client, out = reading
    seed_graph(out)
    resource = out / 'reading-graph.json'
    raw = json.loads(resource.read_text(encoding='utf8'))
    for key in ('rep_card', 'version', 'content_sha', 'source_sha'):
        resource.write_text(json.dumps({**raw, 'b': {**raw['b'], key: 'wrong'}}), encoding='utf8')
        assert '球面覆盖问题' not in client.get('/mathlib-graph').text
        assert client.get('/mathlib-graph/b').status_code == 404
        assert '/mathlib-graph/b' not in client.get('/problems/b').text
    resource.write_text(json.dumps(raw), encoding='utf8')
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE problems SET statement='changed' WHERE problem_uid='a'")
    assert client.get('/mathlib-graph/a').status_code == 404
    assert '多气泡等周问题' not in client.get('/mathlib-graph').text
    resource.write_text('{', encoding='utf8')
    assert '暂时没有' in client.get('/mathlib-graph').text
