import hashlib
import sqlite3

import pytest

from scripts.campus_trial_select import SCAN_FORMAT, select
from site_app.research_aux_math_l188 import renderer_sha256


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


@pytest.fixture
def snapshots(tmp_path):
    index, editorial, scan = [tmp_path / name for name in ('index.db', 'editorial.db', 'scan.db')]
    source = 'source 123'
    markdown = '导言\n### 问题陈述\n' + '数学内容' * 12 + '\n### 背景\n继续说明。'
    with sqlite3.connect(index) as db:
        db.executescript('''CREATE TABLE problems(problem_uid TEXT, statement TEXT);
            CREATE TABLE research_meta(uid TEXT, review_state TEXT);
            CREATE TABLE sources(problem_uid TEXT,title TEXT,href TEXT);''')
        for uid in ('a', 'b', 'c', 'd', 'e', 'f'):
            db.execute('INSERT INTO problems VALUES (?,?)', (uid, source))
            db.execute('INSERT INTO research_meta VALUES (?,?)', (uid, 'blocked' if uid == 'f' else 'draft'))
            db.execute('INSERT INTO sources VALUES (?,?,?)', (uid, '论文', 'https://example.org/' + uid))
        db.execute("UPDATE sources SET href='javascript:alert(1)' WHERE problem_uid='e'")
    with sqlite3.connect(editorial) as db:
        db.execute('''CREATE TABLE editorial(uid TEXT, source_hash TEXT, draft_source_hash TEXT,
                    title TEXT, markdown TEXT, revision INTEGER, in_source INTEGER, status TEXT)''')
        for uid in ('a', 'b', 'c', 'd', 'e', 'f'):
            db.execute('INSERT INTO editorial VALUES (?,?,?,?,?,?,?,?)',
                       (uid, digest(source), digest(source), '标题', markdown, 1, 1, 'pending_review'))
        db.execute("UPDATE editorial SET draft_source_hash='stale' WHERE uid='d'")
        db.execute('CREATE TABLE editorial_machine_review(uid TEXT, revision INTEGER, verdict TEXT)')
    with sqlite3.connect(scan) as db:
        db.execute('CREATE TABLE scan_manifest(format TEXT,renderer_sha256 TEXT)')
        db.execute('INSERT INTO scan_manifest VALUES (?,?)', (SCAN_FORMAT, renderer_sha256()))
        db.execute('''CREATE TABLE body_math_scan(uid TEXT,source_hash TEXT,draft_sha256 TEXT,
                    revision INTEGER,fallbacks INTEGER,warning INTEGER)''')
        for uid in ('a', 'b', 'c', 'd', 'e', 'f'):
            db.execute('INSERT INTO body_math_scan VALUES (?,?,?,?,?,?)',
                       (uid, digest(source), digest(markdown), 1, int(uid == 'c'), 0))
    return index, editorial, scan


def test_only_matching_screened_internal_candidates_are_selected(snapshots):
    report = select(*snapshots, count=2)
    assert [item['uid'] for item in report['items']] == ['a', 'b']
    assert report['mathematics_reviewed'] is False
    assert report['screening_is_not_content_or_copyright_approval'] is True
    with pytest.raises(ValueError, match='only 2 eligible'):
        select(*snapshots, count=3)


def test_rejects_scan_from_different_renderer(snapshots):
    with sqlite3.connect(snapshots[2]) as db:
        db.execute("UPDATE scan_manifest SET renderer_sha256='obsolete'")
    with pytest.raises(ValueError, match='different renderer'):
        select(*snapshots, count=1)


def test_excludes_current_machine_review_findings(snapshots):
    with sqlite3.connect(snapshots[1]) as db:
        db.execute("INSERT INTO editorial_machine_review VALUES ('a',1,'needs_revision')")
    assert select(*snapshots, count=1)['items'][0]['uid'] == 'b'


def test_refuses_snapshots_with_sqlite_sidecars(snapshots):
    snapshots[0].with_name(snapshots[0].name + '-wal').write_bytes(b'pending')
    with pytest.raises(ValueError, match='offline snapshots'):
        select(*snapshots, count=1)
