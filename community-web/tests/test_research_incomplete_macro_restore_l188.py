import hashlib
import io
import json
import sqlite3
import tarfile

import pytest

from scripts import research_incomplete_macro_restore_l188 as worker
from site_app.problem_editorial_store import digest


@pytest.fixture
def data(tmp_path, monkeypatch):
    site, editorial, reviews, cache, evidence = [tmp_path / name for name in ('site.db','editorial.db','reviews.db','cache','evidence')]
    cache.mkdir(); evidence.mkdir()
    raw = b'\\documentclass{amsart}\n\\include{diagram}\n\\begin{document}\n\\input{epsf.sty}\nTest.\n\\end{document}\n'
    cached = raw.replace(b'\\include{diagram}', b'').replace(b'\\input{epsf.sty}', b'')
    (cache/'2401.00001.tex').write_bytes(cached)
    archive = evidence/'2401.00001v1.archive'
    with tarfile.open(archive, 'w:gz') as tar:
        member = tarfile.TarInfo('main.tex'); member.size = len(raw); tar.addfile(member, io.BytesIO(raw))
    sha = lambda x: hashlib.sha256(x).hexdigest()
    monkeypatch.setattr(worker, 'PROOFS', {'2401.00001': {'version': 1, 'member': 'main.tex',
        'archive_sha256': sha(archive.read_bytes()), 'main_sha256': sha(raw), 'cache_sha256': sha(cached),
        'removed': [r'\include{diagram}', r'\input{epsf.sty}']}})
    original = r'Is $\Mod(G)$ finite?'
    title = 'A question'
    old = '<!-- problem-markdown-v1 -->\n## A question\n\n' + original
    new = old.replace(r'\Mod', r'{\operatorname{Mod}}')
    source_hash = digest(original)
    first = json.dumps({'kind':'machine_rewrite'})
    second = json.dumps({'kind':'source_macro_exact_l188_batch_v1','previous_revision':1,
        'arxiv':'2401.00001','paper_sha256':sha(cached),'definitions':{r'\Mod':r'{\operatorname{Mod}}'}})
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT,statement TEXT); CREATE TABLE sources(problem_uid TEXT,href TEXT);')
        db.execute('INSERT INTO problems VALUES(?,?)', ('p1', original))
        db.execute('INSERT INTO sources VALUES(?,?)', ('p1', 'https://arxiv.org/abs/2401.00001'))
    with sqlite3.connect(editorial) as db:
        db.executescript('''CREATE TABLE editorial(uid TEXT,revision INTEGER,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,status TEXT,in_source INTEGER,provenance TEXT);
            CREATE TABLE editorial_history(uid TEXT,revision INTEGER,source_hash TEXT,title TEXT,markdown TEXT,status TEXT,provenance TEXT);
            CREATE TABLE editorial_math_audit(uid TEXT,revision INTEGER,rendered INTEGER,fallbacks INTEGER,warning INTEGER);
            CREATE TABLE editorial_machine_review(uid TEXT,revision INTEGER,source_hash TEXT,model TEXT,verdict TEXT,notes TEXT,usage TEXT,reviewed_at TEXT DEFAULT 'today');''')
        db.execute('INSERT INTO editorial VALUES(?,?,?,?,?,?,?,?,?)', ('p1',2,source_hash,source_hash,title,new,'pending_review',1,second))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('p1',1,source_hash,title,old,'pending_review',first))
        db.execute('INSERT INTO editorial_history VALUES(?,?,?,?,?,?,?)', ('p1',2,source_hash,title,new,'pending_review',second))
        db.execute("INSERT INTO editorial_machine_review(uid,revision,source_hash,model,verdict,notes,usage) VALUES('p1',2,?,'model','needs_revision','retain','{}')",(source_hash,))
    with sqlite3.connect(reviews) as db: db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site, editorial, reviews, cache, evidence, archive, old, new


def test_restores_prior_draft_without_erasing_history_and_is_idempotent(data, tmp_path, monkeypatch):
    site, editorial, reviews, cache, evidence, archive, old, new = data
    report = worker.preview(site, editorial, reviews, cache, evidence)
    assert len(report['items']) == 1
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    assert worker.apply(report,site,editorial,tmp_path/'metadata',reviews,cache,evidence,tmp_path/'backup')['applied'] == 1
    assert worker.apply(report,site,editorial,tmp_path/'metadata',reviews,cache,evidence,tmp_path/'backup2')['already_applied'] == 1
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT revision,markdown FROM editorial').fetchone() == (3,old)
        assert db.execute('SELECT markdown FROM editorial_history ORDER BY revision').fetchall() == [(old,), (new,), (old,)]
        assert db.execute('SELECT notes FROM editorial_machine_review WHERE revision=3').fetchone()[0].endswith('retain')
        assert db.execute('SELECT count(*) FROM editorial_source_findings').fetchone()[0] == 1


def test_refuses_changed_source_evidence_manual_history_or_human_review(data, tmp_path, monkeypatch):
    site, editorial, reviews, cache, evidence, archive, old, _ = data
    report = worker.preview(site, editorial, reviews, cache, evidence)
    with sqlite3.connect(reviews) as db: db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker, 'backup', lambda *args: None)
    with pytest.raises(ValueError): worker.apply(report,site,editorial,tmp_path/'metadata',reviews,cache,evidence,tmp_path/'b')
    with sqlite3.connect(reviews) as db: db.execute('DELETE FROM research_reviews')
    with sqlite3.connect(editorial) as db: db.execute("UPDATE editorial_history SET provenance='manual' WHERE revision=1")
    assert worker.preview(site,editorial,reviews,cache,evidence)['items'] == []
    archive.write_bytes(b'changed')
    with pytest.raises(ValueError): worker.preview(site,editorial,reviews,cache,evidence)


def test_review_added_during_backup_is_checked_again(data, tmp_path, monkeypatch):
    site, editorial, reviews, cache, evidence, *_ = data
    report=worker.preview(site,editorial,reviews,cache,evidence)
    def add_review(*_):
        with sqlite3.connect(reviews) as db: db.execute("INSERT INTO research_reviews VALUES('p1')")
    monkeypatch.setattr(worker,'backup',add_review)
    with pytest.raises(ValueError): worker.apply(report,site,editorial,tmp_path/'m',reviews,cache,evidence,tmp_path/'b')
    with sqlite3.connect(editorial) as db: assert db.execute('SELECT revision FROM editorial').fetchone()[0] == 2
