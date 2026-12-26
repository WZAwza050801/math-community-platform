"""Campus paper search, citation export, scoped reading and metadata-only installation."""
from contextlib import closing
import importlib
import sqlite3
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from scripts.campus_paper_index import build
from site_app.trial_research_archive import document_ref
from test_trial_research_archive import archive_reading


def test_paper_filters_reader_and_export(archive_reading):
    client, root, out = archive_reading
    paper = '/papers/' + document_ref('shared')
    for filters in ({'q': 'reader'}, {'q': 'Shared Paper'}, {'q': '10.1234/shared'},
                    {'field': '合成领域', 'year': '2024'}):
        page = client.get('/papers', params=filters)
        assert page.status_code == 200 and paper in page.text
        assert 'no-store' in page.headers['cache-control']
    assert '没有找到匹配' in client.get('/papers?q=other').text
    assert client.get('/papers?year=invalid').status_code == 422
    assert client.get('/papers', params={'q': 'a' * 161}).status_code == 422
    ris = client.get('/papers?export=ris')
    assert 'attachment' in ris.headers['content-disposition'] and 'no-store' in ris.headers['cache-control']
    assert 'AU  - A. Reader' in ris.text and 'DO  - 10.1234/shared' in ris.text
    assert client.get('/papers?q=none&export=ris').content == b''
    a = client.get(paper)
    assert 'PDF 第 2 页' in a.text and '/account/notes?uid=a' in a.text
    assert 'data-digest="' in a.text and 'data-start="2"' in a.text
    b = client.get(paper + '?uid=b')
    assert 'TeX 第 2–3 行' in b.text and 'Shared Paper PDF' not in b.text
    assert 'Shared Paper comparison' in b.text and '/account/notes?uid=b' in b.text
    assert '<script>alert' not in b.text and 'example.invalid/tex' not in b.text
    assert client.get(paper + '?uid=missing').status_code == 404
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE problems SET statement='new' WHERE problem_uid='a'")
    assert client.get(paper + '?uid=a').status_code == 404
    assert '当前收录 1 道题' in client.get('/papers').text
    client.cookies.clear()
    shared = client.get(paper + '?uid=b&extra=discard', follow_redirects=False)
    assert parse_qs(urlsplit(shared.headers['location']).query) == {'next': [paper + '?uid=b']}
    invalid = client.get(paper + '?uid=bad/path', follow_redirects=False)
    assert parse_qs(urlsplit(invalid.headers['location']).query) == {'next': [paper]}
    for path in (paper, '/papers', '/papers?export=ris'):
        assert client.get(path, follow_redirects=False).status_code == 303


def test_private_index_binds_without_serving_the_archive(archive_reading, monkeypatch):
    client, root, out = archive_reading
    path = out / 'paper-index.sqlite'
    assert build(root / '题目档案.sqlite', path) == [1, 2, 3]
    monkeypatch.delenv('PROBLEM_TRIAL_ARCHIVE')
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app, base_url='https://trial.example.invalid') as c:
        c.cookies.set('session', 'reader')
        paper = '/papers/' + document_ref('shared')
        assert paper + '?uid=b' in c.get('/problems/b').text
        assert 'data-kind="PDF"' in c.get(paper).text
        assert 'data-kind="TeX"' in c.get(paper + '?uid=b').text
        assert '站内查阅' not in c.get(paper).text
        assert c.get('/problems/a/evidence/' + document_ref('paper-shared') + '/content').status_code == 404
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE questions SET original_card='wrong'")
        assert c.get(paper).status_code == 404
        assert paper not in c.get('/problems/b').text
        assert c.get('/papers?export=ris').content == b''
