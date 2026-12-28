"""S04: synthetic primary-paper reading and evidence-bound local documents."""
import hashlib
import importlib
import os
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_catalog import build
from site_app.trial_research_archive import document_ref
from test_trial_catalog_selection import _batch_inputs, _source_inputs


PDF = b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF\n'
TEX = '\\documentclass{article}\n\\newcommand{\\R}{\\mathbb R}\n\n<script>alert(1)</script>\n\\end{document}\n'


def _make_archive(tmp_path, approved):
    root = tmp_path / 'paper-archive'
    papers = root / '资料' / '论文'
    papers.mkdir(parents=True)
    (papers / 'shared.pdf').write_bytes(PDF)
    (papers / 'source.tex').write_bytes(TEX.encode('utf-8'))
    with closing(sqlite3.connect(approved['archive'])) as source, closing(sqlite3.connect(root / '题目档案.sqlite')) as db:
        db.row_factory = sqlite3.Row
        source.row_factory = sqlite3.Row
        db.executescript('''
            CREATE TABLE questions(
                uid TEXT PRIMARY KEY,seq INTEGER,original_card TEXT,title TEXT,field TEXT,topic TEXT,msc TEXT,
                source_status TEXT,edition TEXT,body_md TEXT,body_sha256 TEXT,paper_id TEXT,locator TEXT,
                source_statement TEXT,source_sha256 TEXT,release_version INTEGER,release_title TEXT,
                release_body TEXT,release_sha256 TEXT,details_json TEXT,
                FOREIGN KEY(paper_id) REFERENCES papers(paper_id));
            CREATE TABLE papers(paper_id TEXT PRIMARY KEY,title TEXT,authors TEXT,journal TEXT,year INTEGER,doi TEXT);
            CREATE TABLE documents(doc_id TEXT PRIMARY KEY,local_file TEXT UNIQUE,kind TEXT,sha256 TEXT);
            CREATE TABLE evidence(uid TEXT,doc_id TEXT,role TEXT,label TEXT,local_link TEXT,source_url TEXT,
                PRIMARY KEY(uid,doc_id),FOREIGN KEY(uid) REFERENCES questions(uid),
                FOREIGN KEY(doc_id) REFERENCES documents(doc_id));
            CREATE TABLE prerequisites(uid TEXT,skill TEXT,notes TEXT,PRIMARY KEY(uid,skill));
            CREATE TABLE findings(finding_id TEXT PRIMARY KEY,uid TEXT,severity TEXT,review_status TEXT,record_json TEXT);
        ''')
        db.execute("INSERT INTO papers VALUES('shared','Shared Paper','A. Reader','Synthetic Journal',2024,'10.1234/shared')")
        for seq, uid in enumerate(('a', 'b'), 1):
            row = source.execute('SELECT * FROM questions WHERE uid=?', (uid,)).fetchone()
            db.execute('''INSERT INTO questions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (
                uid, seq, row['original_card'], row['release_title'], '合成领域', '合成专题', '49Q10',
                '论文发表时开放', '合成阅读稿', row['release_body'], hashlib.sha256(row['release_body'].encode()).hexdigest(),
                'shared', '§1，PDF 2' if uid == 'a' else '论文源码第 2–3 行', row['source_statement'],
                row['source_sha256'], row['release_version'], row['release_title'], row['release_body'],
                row['release_sha256'], '{}'))
        db.executemany('INSERT INTO documents VALUES(?,?,?,?)', (
            ('paper-shared', '资料/论文/shared.pdf', 'PDF', hashlib.sha256(PDF).hexdigest()),
            ('tex-b', '资料/论文/source.tex', 'TeX', hashlib.sha256(TEX.encode()).hexdigest()),
        ))
        db.executemany('INSERT INTO evidence VALUES(?,?,?,?,?,?)', (
            ('a', 'paper-shared', '代表原文', 'Shared Paper PDF', '资料/论文/shared.pdf#page=2', 'https://example.invalid/shared'),
            ('b', 'paper-shared', '对照文献', 'Shared Paper comparison', '资料/论文/shared.pdf', 'https://example.invalid/shared'),
            ('b', 'tex-b', '代表原文', 'TeX <script>alert(1)</script>', '资料/论文/source.tex', 'https://example.invalid/tex'),
        ))
        db.executemany('INSERT INTO prerequisites VALUES(?,?,?)', (
            ('a', '测度论', '理解测度与可测集；这是阅读建议，不是正式先修边。'),
            ('b', '线性代数', '读懂有限维线性映射。'),
        ))
        db.commit()
    return root


@pytest.fixture
def archive_reading(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    out = tmp_path / 'catalog'
    assert build(*inputs, out, **approved)['eligible'] == 2
    archive = _make_archive(tmp_path, approved)
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('reader','reader','reader@example.invalid','x','合成试读者',1)""")
        db.execute("INSERT INTO sessions VALUES('reader','reader',1,'reader','2999-01-01T00:00:00Z')")
        db.execute("""UPDATE trial_catalog_papers SET title='Shared Paper',doi='10.1234/shared'
                      WHERE card_id IN ('card-a','card-b')""")
    settings = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(out / 'index.sqlite'),
                'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://trial.example.invalid',
                'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'PROBLEM_TRIAL_FULL_CATALOG': '1',
                'PROBLEM_TRIAL_MANIFEST': str(out / 'manifest.json'),
                'PROBLEM_EDITORIAL_DB': str(out / 'editorial.sqlite'),
                'PROBLEM_BODY_AUDIT_DB': str(out / 'audit.sqlite'),
                'PROBLEM_TRIAL_RELEASE_SELECTION': str(out / 'selection.json'),
                'PROBLEM_TRIAL_ARCHIVE': str(archive)}
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                 'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
        monkeypatch.delenv(name, raising=False)
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app, base_url=settings['PUBLIC_ORIGIN']) as client:
        client.cookies.set('session', 'reader')
        yield client, archive, out


def test_primary_paper_aggregation_and_problem_reading_are_native_html(archive_reading):
    client, _, _ = archive_reading
    index = client.get('/papers')
    assert index.status_code == 200 and 'Shared Paper' in index.text and '当前收录 2 道题' in index.text
    assert 'Paper r' not in index.text and 'Paper x' not in index.text
    paper = client.get('/papers/' + document_ref('shared'))
    assert paper.status_code == 200 and '/problems/a' in paper.text and '/problems/b' in paper.text
    assert '/problems?paper=Shared+Paper' in paper.text
    assert '找到 2 道题' in client.get('/problems', params={'paper': 'Shared Paper'}).text
    detail = client.get('/problems/a')
    assert detail.status_code == 200
    for text in ('前置知识', '测度论', '阅读建议和已知关联', '论文定位与证据', '第 1 版',
                 '论文发表时开放', '已核目标：PDF 第 2 页', '查阅受控原文'):
        assert text in detail.text
    assert '/problems/a/evidence/' + document_ref('paper-shared') in detail.text


def test_pdf_target_content_and_cross_problem_binding(archive_reading):
    client, _, _ = archive_reading
    pdf_ref = document_ref('paper-shared')
    preview = client.get('/problems/a/evidence/' + pdf_ref)
    assert preview.status_code == 200
    assert '<p class="status" role="status" aria-live="polite" data-pdf-status></p>' in preview.text
    assert 'pdf-preview.js?v=s04-r2' in preview.text
    assert 'data-pdf-initial-page="2"' in preview.text and '已核目标页：PDF 第 2 页' in preview.text
    assert '/problems/a/evidence/' + pdf_ref + '/content' in preview.text
    content = client.get(preview.text.split('data-pdf-url="', 1)[1].split('"', 1)[0])
    assert content.status_code == 200 and content.content == PDF
    assert content.headers['content-type'].startswith('application/pdf')
    assert 'no-store' in content.headers['cache-control'] and content.headers['x-content-type-options'] == 'nosniff'
    access = client.get('/api/v1/problems/a/evidence/' + pdf_ref + '/access')
    assert access.status_code == 204 and access.content == b''
    assert 'no-store' in access.headers['cache-control'] and access.headers['x-content-type-options'] == 'nosniff'
    comparison = client.get('/problems/b/evidence/' + pdf_ref)
    assert comparison.status_code == 200 and 'data-pdf-initial-page="1"' in comparison.text
    assert '未记录已核目标页' in comparison.text
    for path in ('/problems/a/evidence/' + document_ref('tex-b'),
                 '/problems/b/evidence/not-a-reference',
                 '/problems/a/evidence/' + document_ref('unknown')):
        response = client.get(path)
        assert response.status_code == 404 and TEX not in response.text
        access = client.get(path.replace('/problems/', '/api/v1/problems/', 1) + '/access')
        assert access.status_code == 404 and TEX not in access.text


def test_tex_is_escaped_text_with_line_numbers_and_blank_lines(archive_reading):
    client, _, _ = archive_reading
    path = '/problems/b/evidence/' + document_ref('tex-b')
    page = client.get(path)
    assert page.status_code == 200
    assert 'research-page-guard-l184.js?v=13' in page.text
    assert 'data-evidence-bibliographic-only="0"' in page.text
    assert '<script>alert(1)</script>' not in page.text
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page.text
    assert '<li value="2" aria-current="location">' in page.text
    assert '<li value="3" aria-current="location">' in page.text
    assert '<li value="3"' in page.text and '<pre></pre>' in page.text
    assert 'TeX 第 2–3 行' in client.get('/problems/b').text
    assert '不编译' in page.text
    raw = client.get(path + '/content')
    assert raw.status_code == 200 and raw.content == TEX.encode()
    assert raw.headers['content-type'].startswith('text/plain')
    access = client.get(path.replace('/problems/', '/api/v1/problems/', 1) + '/access')
    assert access.status_code == 204 and access.content == b''


def test_revocation_closes_old_group_evidence_and_content_urls(archive_reading):
    client, _, out = archive_reading
    pdf_path = '/problems/a/evidence/' + document_ref('paper-shared')
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET closed=1 WHERE forum_user_id='reader'")
    access_path = pdf_path.replace('/problems/', '/api/v1/problems/', 1) + '/access'
    for path in ('/papers', '/papers/' + document_ref('shared'), pdf_path, pdf_path + '/content', access_path):
        response = client.get(path)
        assert response.status_code == 403, path
        assert 'Shared Paper' not in response.text and PDF.decode('latin1') not in response.text


@pytest.mark.parametrize('path', ('../outside.pdf', '/absolute/outside.pdf', '..\\outside.pdf'))
def test_manifest_path_escape_is_rejected_without_exposing_local_paths(archive_reading, path):
    client, archive, _ = archive_reading
    with closing(sqlite3.connect(archive / '题目档案.sqlite')) as db, db:
        db.execute("UPDATE documents SET local_file=? WHERE doc_id='paper-shared'", (path,))
        db.execute("UPDATE evidence SET local_link=? WHERE doc_id='paper-shared'", (path + '#page=2',))
    response = client.get('/problems/a/evidence/' + document_ref('paper-shared') + '/content')
    assert response.status_code == 404
    assert str(archive) not in response.text and 'outside.pdf' not in response.text


def test_reparse_point_escape_is_rejected(archive_reading, tmp_path):
    client, archive, _ = archive_reading
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'shared.pdf').write_bytes(PDF)
    link = archive / '资料' / '论文' / 'linked'
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            raise
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], check=True, capture_output=True)
    local = '资料/论文/linked/shared.pdf'
    with closing(sqlite3.connect(archive / '题目档案.sqlite')) as db, db:
        db.execute("UPDATE documents SET local_file=? WHERE doc_id='paper-shared'", (local,))
        db.execute("UPDATE evidence SET local_link=? WHERE doc_id='paper-shared'", (local + '#page=2',))
    response = client.get('/problems/a/evidence/' + document_ref('paper-shared') + '/content')
    assert response.status_code == 404 and response.content != PDF


def test_digest_drift_and_release_drift_fail_closed(archive_reading):
    client, archive, _ = archive_reading
    pdf_path = '/problems/a/evidence/' + document_ref('paper-shared')
    (archive / '资料' / '论文' / 'shared.pdf').write_bytes(PDF + b'drift')
    page = client.get(pdf_path)
    assert page.status_code == 200 and '原文文件暂不可用或未通过完整性核对' in page.text
    assert 'data-evidence-bibliographic-only="1"' in page.text
    assert client.get(pdf_path + '/content').status_code == 404
    access_path = pdf_path.replace('/problems/', '/api/v1/problems/', 1) + '/access'
    assert client.get(access_path).status_code == 404
    metadata_access = client.get(access_path, params={'bibliographic_only': '1'})
    assert metadata_access.status_code == 204 and metadata_access.content == b''
    (archive / '资料' / '论文' / 'shared.pdf').write_bytes(PDF)
    with closing(sqlite3.connect(archive / '题目档案.sqlite')) as db, db:
        db.execute("UPDATE questions SET release_sha256='drifted' WHERE uid='a'")
    problem = client.get('/problems/a')
    assert problem.status_code == 200 and '归档证据与当前试读版本未能完成绑定核对' in problem.text
    assert 'Shared Paper PDF' not in problem.text
    assert client.get(pdf_path).status_code == 404
    assert client.get(access_path).status_code == 404
    assert client.get(access_path, params={'bibliographic_only': '1'}).status_code == 404
    assert '当前收录 1 道题' in client.get('/papers').text


def test_reviewed_release_without_matching_approval_cannot_read_evidence(archive_reading):
    client, _, out = archive_reading
    with closing(sqlite3.connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE trial_releases SET review='reviewed' WHERE uid='a'")
    assert client.get('/problems/a').status_code == 404
    path = '/problems/a/evidence/' + document_ref('paper-shared')
    assert client.get(path).status_code == 404
    assert client.get(path + '/content').status_code == 404
    papers = client.get('/papers')
    assert papers.status_code == 200 and '当前收录 1 道题' in papers.text
    assert '/problems/b' in client.get('/papers/' + document_ref('shared')).text


def test_local_permission_denied_degrades_to_bibliographic_record(archive_reading, monkeypatch):
    client, _, _ = archive_reading
    original_open = Path.open

    def denied(path, *args, **kwargs):
        if path.name == 'shared.pdf':
            raise PermissionError('synthetic local ACL denial')
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', denied)
    page = client.get('/problems/a/evidence/' + document_ref('paper-shared'))
    assert page.status_code == 200 and '原文文件暂不可用或未通过完整性核对' in page.text
    assert 'Shared Paper PDF' in page.text and PDF.decode('latin1') not in page.text
    assert client.get('/problems/a/evidence/' + document_ref('paper-shared') + '/content').status_code == 404


def test_corrupt_pdf_is_rejected_even_when_manifest_digest_is_updated(archive_reading):
    client, archive, _ = archive_reading
    damaged = b'not a PDF document'
    (archive / '资料' / '论文' / 'shared.pdf').write_bytes(damaged)
    with closing(sqlite3.connect(archive / '题目档案.sqlite')) as db, db:
        db.execute("UPDATE documents SET sha256=? WHERE doc_id='paper-shared'",
                   (hashlib.sha256(damaged).hexdigest(),))
    path = '/problems/a/evidence/' + document_ref('paper-shared')
    page = client.get(path)
    assert page.status_code == 200 and '原文文件暂不可用或未通过完整性核对' in page.text
    assert client.get(path + '/content').status_code == 404
    assert client.get(path + '/content').content != damaged
