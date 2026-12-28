"""S03 synthetic catalog reading: exact scope, current editions and native HTML."""
import importlib
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from test_trial_catalog_selection import _batch_inputs, _source_inputs


@pytest.fixture
def reading(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    out = tmp_path / 'catalog'
    assert build(*inputs, out, **approved)['eligible'] == 2
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('reader','reader','reader@example.invalid','x','合成试读者',1)""")
        db.execute("INSERT INTO sessions VALUES('reader','reader',1,'reader','2999-01-01T00:00:00Z')")
    settings = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(out / 'index.sqlite'),
                'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://trial.example.invalid',
                'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'PROBLEM_TRIAL_FULL_CATALOG': '1',
                'PROBLEM_TRIAL_MANIFEST': str(out / 'manifest.json'),
                'PROBLEM_EDITORIAL_DB': str(out / 'editorial.sqlite'),
                'PROBLEM_BODY_AUDIT_DB': str(out / 'audit.sqlite'),
                'PROBLEM_TRIAL_RELEASE_SELECTION': str(out / 'selection.json')}
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                 'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
        monkeypatch.delenv(name, raising=False)
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app, base_url=settings['PUBLIC_ORIGIN']) as client:
        client.cookies.set('session', 'reader')
        yield client, out


def test_two_problem_catalog_combines_filters_and_multi_paper_without_duplicates(reading):
    client, out = reading
    listing = client.get('/problems')
    assert listing.status_code == 200 and '找到 2 道题' in listing.text
    assert 'href="/problems/a"' in listing.text and 'href="/problems/b"' in listing.text
    assert 'href="/problems/r"' not in listing.text and 'href="/problems/x"' not in listing.text
    assert '<form action="/problems" method="get"' in listing.text

    for params in ({'q': 'Title a'}, {'q': '001234'}, {'paper': 'Second paper a'},
                   {'paper': '10.1234/second-a'}, {'paper': '2401.00005', 'year_from': '2019', 'year_to': '2019'}):
        result = client.get('/problems', params=params)
        assert result.status_code == 200 and '找到 1 道题' in result.text, params
        assert 'href="/problems/a"' in result.text and 'href="/problems/b"' not in result.text
    combined = client.get('/problems', params={'q': 'Title a', 'paper': 'Second paper a',
                                               'year_from': '2019', 'year_to': '2019', 'direction': '49Q10'})
    assert '找到 1 道题' in combined.text and 'href="/problems/a"' in combined.text
    assert '找到 0 道题' in client.get('/problems', params={
        'q': 'Title b', 'paper': 'Second paper a', 'year_from': '2019'}).text
    with closing(sqlite3.connect(out / 'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM trial_catalog_papers WHERE uid='a'").fetchone()[0] == 2


def test_empty_invalid_and_beyond_last_page_are_explicit(reading):
    client, _ = reading
    empty = client.get('/problems', params={'q': 'no-such-problem'})
    assert empty.status_code == 200 and '找到 0 道题' in empty.text
    assert '这一页没有符合条件的题目。' in empty.text
    for params in ({'year_from': '2020', 'year_to': '2019'}, {'year_from': '1e3'},
                   {'field': 'invalid'}, {'subfield': 'invalid'}, {'offset': '-1'}, {'offset': '100001'}):
        assert client.get('/problems', params=params).status_code == 422, params
    beyond = client.get('/problems', params={'offset': '30'})
    assert beyond.status_code == 200 and '找到 2 道题' in beyond.text
    assert '这一页没有符合条件的题目。' in beyond.text and '上一页' in beyond.text
    assert 'href="/problems/a"' not in beyond.text and 'href="/problems/b"' not in beyond.text


def test_alias_and_detail_use_only_the_current_version_without_javascript(reading):
    client, _ = reading
    alias = client.get('/problems/001234', follow_redirects=False)
    assert alias.status_code == 302 and alias.headers['location'] == '/problems/a'
    detail = client.get('/problems/a')
    assert detail.status_code == 200
    for text in ('Title a', '第 1 版', '待核对 · 试读', '正文中的研究状态反映资料记录时点',
                 '报告题目错误', '围绕这个问题发起讨论'):
        assert text in detail.text
    assert '/problems/a/correction?version=1' in detail.text
    assert '/internal/problems/a/discuss' in detail.text
    assert '对照原文并参与审校' not in detail.text
    assert client.get('/problems/r').status_code == 404
    assert client.get('/problems/x').status_code == 404
    api = client.get('/api/v1/problems/a')
    assert api.status_code == 200
    assert api.json()['problemUid'] == 'a'
    assert api.json()['trialEdition'] == {'version': 1, 'review': 'pending'}
    assert api.json()['title'] == 'Title a'
    assert client.get('/api/v1/problems/r').status_code == 404
    assert client.get('/api/v1/problems/x').status_code == 404


def test_revocation_immediately_closes_catalog_detail_and_api(reading):
    client, out = reading
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='reader'")
    for path, expected in (('/problems', 403), ('/problems/a', 403), ('/api/v1/problems/a', 403)):
        response = client.get(path)
        assert response.status_code == expected, path
        assert 'Title a' not in response.text and 'Original statement a' not in response.text
