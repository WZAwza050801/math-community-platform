"""The member catalog searches one released problem per matching group of papers."""
from contextlib import closing
import importlib
import sqlite3

from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from site_app.db import connect
from test_campus_trial_build import digest, sample_inputs


def test_full_catalog_combines_filters_keeps_blocked_records_private_and_keeps_source_accounts_out(tmp_path, monkeypatch):
    index, editorial, audit, _ = sample_inputs(tmp_path)
    with closing(sqlite3.connect(index)) as db, db:
        db.executescript("""
            UPDATE research_meta SET review_state='blocked' WHERE uid='b';
            ALTER TABLE research_meta ADD COLUMN rep_card TEXT;
            UPDATE research_meta SET rep_card='card-'||uid;
            ALTER TABLE research_cards ADD COLUMN statement TEXT;
            ALTER TABLE research_cards ADD COLUMN source_title TEXT;
            ALTER TABLE research_cards ADD COLUMN source_url TEXT;
            ALTER TABLE research_cards ADD COLUMN source_year TEXT;
            UPDATE research_cards SET statement='Original statement';
            INSERT INTO research_cards VALUES ('other-a','a','Original statement','Other paper',NULL,'2020');
        """)
    metadata = tmp_path / 'metadata.sqlite'
    with closing(sqlite3.connect(metadata)) as db, db:
        db.executescript("""
            CREATE TABLE msc_code(code,name_zh,name_en);
            CREATE TABLE msc_branch(code,name_zh,name_en);
            CREATE TABLE canonical_problem(canonical_uid,msc_primary,msc_secondary);
            CREATE TABLE problems(id,canonical_uid,msc_primary,msc_secondary_json,arxiv_id,pub_year);
            CREATE TABLE papers(arxiv_id,title,crossref_doi,pub_year);
            CREATE TABLE source_statement_hash(canonical_uid,card_id,sha256);
            CREATE TABLE card_statement_hash(card_id,canonical_uid,sha256);
            INSERT INTO msc_code VALUES ('49Q10','极小曲面','Minimal surfaces');
            INSERT INTO msc_code VALUES ('42B20','奇异与振荡积分','Singular and oscillatory integrals');
            INSERT INTO msc_code VALUES ('42B25','调和分析：极大函数/乘子/奇异积分','Maximal functions, Littlewood-Paley theory');
            INSERT INTO msc_branch VALUES ('49','变分法','Calculus of variations');
            INSERT INTO canonical_problem VALUES ('a','49Q10','["42B20"]');
            INSERT INTO problems VALUES ('card-a','a','49Q10','["42B20","42B25"]','2401.00001',2024);
            INSERT INTO papers VALUES ('2401.00001','Bubble theorem','10.1234/bubble',2024);
        """)
        sha = digest('Original statement')
        db.execute('INSERT INTO source_statement_hash VALUES (?,?,?)', ('a', 'card-a', sha))
        db.execute('INSERT INTO card_statement_hash VALUES (?,?,?)', ('card-a', 'a', sha))
    out = tmp_path / 'release'
    assert build(index, editorial, audit, metadata, out) == {'eligible': 1, 'retained_in_research_archive': 1}
    with closing(sqlite3.connect(out / 'audit.sqlite')) as db:
        assert {row[0] for row in db.execute('SELECT uid FROM body_math_scan')} == {'a'}
        assert {row[0] for row in db.execute('SELECT uid FROM body_math_hints')} == {'a'}
    with closing(connect(out / 'index.sqlite')) as db, db:
        assert db.execute('SELECT count(*) FROM users').fetchone()[0] == 0
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
            VALUES('test','test','test@example.invalid','hash','测试',1)""")
        db.execute("INSERT INTO sessions VALUES('test','test',1,'test','2999-01-01T00:00:00Z')")
    settings = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(out / 'index.sqlite'),
                'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://trial.example.invalid',
                'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'PROBLEM_TRIAL_FULL_CATALOG': '1',
                'PROBLEM_TRIAL_MANIFEST': str(out / 'manifest.json'), 'PROBLEM_EDITORIAL_DB': str(out / 'editorial.sqlite'),
                'PROBLEM_BODY_AUDIT_DB': str(out / 'audit.sqlite'), 'PROBLEM_TRIAL_RELEASE_SELECTION': str(out / 'selection.json')}
    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app, base_url=settings['PUBLIC_ORIGIN']) as client:
        assert client.get('/problems', follow_redirects=False).status_code == 303
        assert client.get('/api/v1/problems/a').status_code == 401
        client.cookies.set('session', 'test')
        assert client.get('/internal/cards').status_code == 404
        assert client.get('/api/v1/problems/b').status_code == 404
        response = client.get('/problems', params={'q': '数学内容', 'paper': '10.1234/bubble',
                                                   'direction': '变分法', 'year_from': '2024', 'year_to': ''})
        assert response.status_code == 200
        assert '找到 1 道题' in response.text and 'Bubble theorem' in response.text and '待核对' in response.text
        assert 'private, no-store' == response.headers['cache-control']
        assert '找到 0 道题' in client.get('/problems', params={'paper': 'Bubble', 'year_to': '2020'}).text
        assert 'Other paper' in client.get('/problems', params={'paper': 'Other paper', 'year_to': '2020'}).text
        assert '找到 1 道题' in client.get('/problems', params={'paper': '2401.00001', 'direction': '49Q'}).text
        assert '找到 0 道题' in client.get('/problems', params={'paper': '%'}).text
        assert client.get('/problems', params={'year_from': '2024', 'year_to': '2020'}).status_code == 422
        assert client.get('/problems', params={'year_from': '1e3'}).status_code == 422

        topic = {'field': 'harmonic-analysis', 'subfield': 'singular-oscillatory-integrals'}
        result = client.get('/problems', params={**topic, 'paper': '10.1234/bubble', 'year_from': '2024'})
        assert result.status_code == 200
        assert '找到 1 道题' in result.text
        assert 'MSC 42B20 · 奇异积分与振荡积分' in result.text
        assert 'MSC 42B25' not in result.text
        assert 'Bubble theorem' in result.text
        assert '找到 0 道题' in client.get('/problems', params={**topic, 'paper': 'Bubble', 'year_to': '2020'}).text
        assert 'Other paper' in client.get('/problems', params={**topic, 'paper': 'Other paper', 'year_to': '2020'}).text
        whole_field = client.get('/problems', params={'field': 'harmonic-analysis'})
        assert '找到 1 道题' in whole_field.text
        assert 'MSC 42B25 · 极大函数与 Littlewood–Paley 理论' in whole_field.text
        assert client.get('/problems', params={'subfield': topic['subfield']}).status_code == 422
        assert client.get('/problems', params={**topic, 'subfield': 'invalid'}).status_code == 422

        kakeya = {'field': 'harmonic-analysis', 'subfield': 'kakeya-geometric-harmonic-analysis'}
        assert '找到 0 道题' in client.get('/problems', params=kakeya).text
        from site_app.trial_catalog_topics import TOPIC_ASSIGNMENTS, TopicAssignment
        approved = TopicAssignment(digest('Original statement'), '2401.00001',
                                   '题面明确给出 Kakeya 管束的端点估计。',
                                   ('管束估计', '端点问题'))
        monkeypatch.setitem(TOPIC_ASSIGNMENTS, kakeya['subfield'], {'a': approved, 'b': approved})
        topic_result = client.get('/problems', params={**kakeya, 'paper': '10.1234/bubble', 'year_from': '2024'})
        assert '找到 1 道题' in topic_result.text
        assert approved.evidence in topic_result.text
        assert '管束估计' in topic_result.text and '端点问题' in topic_result.text
        assert '原 MSC：42B20、42B25、49Q10' in topic_result.text
        assert '找到 0 道题' in client.get('/problems', params={**kakeya, 'paper': 'Bubble', 'year_to': '2020'}).text
        with closing(connect(out / 'index.sqlite')) as db, db:
            db.execute("DELETE FROM trial_catalog_directions WHERE uid='a' AND code LIKE '42%'")
        assert '找到 1 道题' in client.get('/problems', params={'field': 'harmonic-analysis'}).text
        stale = approved._replace(source_sha256=digest('Changed statement'))
        monkeypatch.setitem(TOPIC_ASSIGNMENTS, kakeya['subfield'], {'a': stale})
        assert '找到 0 道题' in client.get('/problems', params=kakeya).text
