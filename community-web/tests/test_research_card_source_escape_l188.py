import pytest
import hashlib
import json
import sqlite3

from scripts.research_card_source_escape_l188 import repair_body, prepare, apply, _report, COMMIT


def reference(number, text):
    return f'/-!\n# Erdős Problem {number}\n-/\n/-- {text} -/'


def test_recovers_newline_escape_only_with_matching_reference_formula():
    body = 'Let A be an infinite set of integers with $x\neq y$ for distinct points.'
    source = reference(103, r'Let A be an infinite set of integers with $x \neq y$ for distinct points.')
    fixed, changes = repair_body(body, source, 103)
    assert fixed == r'Let A be an infinite set of integers with $x\neq y$ for distinct points.'
    assert changes == ['neq']


def test_recovers_not_and_normalizes_safe_spaces_inside_math():
    body = 'Let A be an infinite sequence of integers such that $ n\not\\equiv a\\pmod{m} $.'
    ref = reference(25, r'Let A be an infinite sequence of integers such that $n \not\equiv a \pmod{m}$.')
    fixed, changes = repair_body(body, ref, 25)
    assert fixed == r'Let A be an infinite sequence of integers such that $n\not\equiv a\pmod{m}$.'
    assert changes == ['not']


def test_refuses_unmatched_reference_and_damage_outside_formula():
    body = 'Let A be an infinite set of integers with $x\neq y$ for distinct points.'
    with pytest.raises(ValueError):
        repair_body(body, reference(103, r'Let A be an infinite set of integers with $x=y$ for distinct points.'), 103)
    with pytest.raises(ValueError):
        repair_body(body, reference(104, r'Let A be an infinite set of integers with $x\neq y$ for distinct points.'), 103)
    with pytest.raises(ValueError):
        repair_body('Some text\neq here and $x=y$ for distinct integer points.',
                    reference(103, r'Some text here and $x\neq y$ for distinct integer points.'), 103)
    with pytest.raises(ValueError):
        repair_body('Let A be an infinite set with $x\neq y$ and $a\nmid b$.',
                    reference(103, r'Let A be an infinite set with $x\neq y$ and $a\mid b$.'), 103)


def make_inputs(tmp_path, trailing_period=True):
    from test_research_metadata_l188 import make_snapshot
    from site_app.internal_archive_builder import build
    from site_app.research_metadata_l188 import project
    from site_app.problem_editorial_store import initialize as initialize_editorial
    from site_app.research_card_editorial_l188 import initialize
    from site_app.research_review_l188 import initialize as initialize_reviews
    from site_app.research_card_review_l188 import initialize_cards
    from scripts.research_card_draft_scan_l188 import scan
    from scripts.research_card_external_titles_l188 import DATASET, URL
    names = ('source.sqlite','site.sqlite','editorial.sqlite','audit.sqlite','upstream.json',
             'metadata.sqlite','reviews.sqlite','evidence.json')
    source, site, editorial, audit, upstream, metadata, reviews, evidence = [tmp_path / n for n in names]
    make_snapshot(source)
    body = 'Let A be an infinite set of integers with $x\neq y$ for distinct points.'
    if not trailing_period:
        body = body.rstrip('.')
    title = 'Erdős Problem #103'
    with sqlite3.connect(source) as db:
        db.executescript('''CREATE TABLE canonical_statement(canonical_uid,statement_en,review_state,build_mode);
          CREATE TABLE canon_verdicts(a_id,b_id,verdict); CREATE TABLE canon_verdicts_2nd(a_id,b_id,verdict);''')
        db.execute('INSERT INTO problems(id,canonical_uid,self_contained,label,paper_time_status) VALUES(?,NULL,?,?,?)',
                   ('card-103',title+'. '+body,'open_problem','external_open'))
        db.execute('INSERT INTO external_card_meta(card_id,source_dataset,source_id,source_url,license) VALUES(?,?,?,?,?)',
                   ('card-103',DATASET,'UM-1',URL,'CC BY 4.0'))
    build(source, site); project(source, metadata); initialize_editorial(site, editorial)
    initialize(editorial); initialize_reviews(reviews); initialize_cards(reviews); scan(site, editorial, audit)
    upstream.write_text(json.dumps([{'id':1,'problem_number':'EP-103','title':title,'statement':body}]),encoding='utf8')
    proof = reference(103, r'Let A be an infinite set of integers with $x\neq y$ for distinct points.')
    raw = proof.encode('utf8')
    blob = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    evidence.write_text(json.dumps({'format':'l188-erdos-formal-evidence-v1','repository':'google-deepmind/formal-conjectures',
        'files':[{'number':103,'commit':COMMIT,'blob_sha':blob,'content':proof}]}),encoding='utf8')
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    return site, editorial, audit, reviews, upstream, sha(upstream), evidence, sha(evidence), metadata


def test_source_bound_batch_preserves_raw_and_replays(tmp_path, monkeypatch):
    from site_app.research_backup_l188 import verify
    args = make_inputs(tmp_path)
    result = prepare(*args[:-1])
    assert len(result['items']) == 1 and result['items'][0]['changes'] == ['neq']
    report = _report(result)
    site, editorial, audit, reviews, upstream, _, evidence, _, metadata = args
    outcome = apply(report, site, editorial, audit, reviews, metadata, upstream, evidence, tmp_path/'backup')
    assert outcome == {'inserted':1,'already_applied':0}
    verify(tmp_path/'backup')
    with sqlite3.connect(editorial) as db:
        source, draft, provenance = db.execute('SELECT source_text,markdown,provenance FROM card_editorial_history').fetchone()
    assert '\neq' in source and r'\neq' in draft
    assert json.loads(provenance)['reference_commit'] == COMMIT
    from fastapi.testclient import TestClient
    import importlib.util
    from pathlib import Path
    for key, value in {'SITE_ENV':'test','DEMO_FIXTURES':'0','COMMUNITY_DB':str(site),
                       'PROBLEM_EDITORIAL_DB':str(editorial),'PROBLEM_RESEARCH_ACCESS':'loopback'}.items():
        monkeypatch.setenv(key,value)
    for key in ('PROBLEM_METADATA_DB','PROBLEM_REVIEW_DB','PROBLEM_CARD_AUDIT_DB'):
        monkeypatch.delenv(key,raising=False)
    spec=importlib.util.spec_from_file_location('site_app._test_l188_card_escape',Path(__file__).parents[1]/'site_app/internal_archive.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    with TestClient(module.app) as client:
        page=client.get('/internal/cards/card-103')
        assert page.status_code == 200
        assert '查看固定版本的对照资料' in page.text and f'/blob/{COMMIT}/FormalConjectures/ErdosProblems/103.lean' in page.text
        assert '待数学核对' in page.text and '查看题卡原始陈述' in page.text
    assert apply(report, site, editorial, audit, reviews, metadata, upstream, evidence, tmp_path/'replay') == {
        'inserted':0,'already_applied':1}
    evidence.write_text('{}',encoding='utf8')
    with pytest.raises(ValueError, match='evidence checksum'):
        apply(report, site, editorial, audit, reviews, metadata, upstream, evidence, tmp_path/'changed')


def test_batch_will_not_override_existing_review(tmp_path):
    from site_app.research_card_review_l188 import add_card
    from site_app.problem_editorial_store import digest
    args = make_inputs(tmp_path)
    report = _report(prepare(*args[:-1]))
    site, editorial, audit, reviews, upstream, _, evidence, _, metadata = args
    with sqlite3.connect(site) as db:
        original = db.execute("SELECT statement FROM research_cards WHERE id='card-103'").fetchone()[0]
    add_card(reviews,'card-103','teacher','i'*20,'comment','Check this source',digest(original))
    with pytest.raises(ValueError, match='Preview changed'):
        apply(report,site,editorial,audit,reviews,metadata,upstream,evidence,tmp_path/'denied')
    assert not (tmp_path/'denied').exists()
    with sqlite3.connect(editorial) as db:
        assert db.execute('SELECT count(*) FROM card_editorial_history').fetchone()[0] == 0


def test_upstream_final_period_can_be_absent_without_changing_stored_source(tmp_path):
    args = list(make_inputs(tmp_path, trailing_period=False))
    items = json.loads(args[4].read_text(encoding='utf8'))
    items[0]['statement'] += '.'
    args[4].write_text(json.dumps(items),encoding='utf8')
    args[5] = hashlib.sha256(args[4].read_bytes()).hexdigest()
    result = prepare(*args[:-1])
    assert len(result['items']) == 1
    item = result['items'][0]
    assert json.loads(item['provenance'])['upstream_body_match'] == 'trailing_periods_removed'
    assert item['source'].endswith('points') and item['markdown'].endswith('points')


def test_reference_link_is_confined_to_fixed_repository_and_safe_path():
    from site_app.research_card_editorial_l188 import reference_url
    item = {'kind':'l188_card_reference_escape_v1','reference_repository':'google-deepmind/formal-conjectures',
            'reference_commit':COMMIT,'reference_path':'FormalConjectures/ErdosProblems/103.lean'}
    url = reference_url(json.dumps(item))
    assert url == f'https://github.com/google-deepmind/formal-conjectures/blob/{COMMIT}/FormalConjectures/ErdosProblems/103.lean'
    for key, value in [('reference_repository','evil'),('reference_commit','main'),
                       ('reference_path','FormalConjectures/ErdosProblems/../../evil')]:
        assert reference_url(json.dumps({**item,key:value})) is None
    assert reference_url('not json') is None


def test_mirror_formula_repair_matches_display_formula_and_preserves_punctuation():
    from scripts.research_card_source_escape_l188 import repair_mirror_body
    source = 'Let A be a set of positive integers with $ m\nmid n. $ for all points.'
    mirror = r'Let A be a set of positive integers with \[m\nmid n\] for all points.'
    fixed, changes = repair_mirror_body(source,mirror)
    assert fixed == r'Let A be a set of positive integers with $m\nmid n.$ for all points.'
    assert changes == ['nmid']
    with pytest.raises(ValueError):
        repair_mirror_body(source,mirror.replace(r'\nmid',r'\mid'))
    with pytest.raises(ValueError):
        repair_mirror_body(source,mirror.replace('set of positive integers','unrelated example objects'))


def test_mirror_reference_links_are_confined_to_the_fixed_repository():
    from site_app.research_card_editorial_l188 import reference_url, mirror_problem_url
    item = {'kind':'l188_card_mirror_escape_v1','reference_repository':'0bserver07/erdos-navigator',
            'reference_commit':'6895cfc0d2e46dd990d1b234eeaf8f0f9c7e9a00',
            'reference_path':'data/erdos_problems.db','reference_number':327}
    assert reference_url(json.dumps(item)).endswith('/data/erdos_problems.db')
    assert mirror_problem_url(json.dumps(item)) == 'https://www.erdosproblems.com/327'
    assert mirror_problem_url(json.dumps({**item,'reference_number':'327/../../evil'})) is None
    assert reference_url(json.dumps({**item,'reference_path':'../../evil'})) is None


def test_mirror_batch_binds_snapshot_and_preserves_source(tmp_path,monkeypatch):
    from scripts import research_card_source_escape_l188 as module
    from site_app.research_backup_l188 import verify
    args = list(make_inputs(tmp_path))
    mirror = tmp_path/'mirror.db'
    with sqlite3.connect(mirror) as db:
        db.execute('CREATE TABLE problems(number TEXT,statement TEXT)')
        db.execute('CREATE TABLE source_provenance(source TEXT,as_of TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?)',('103',r'Let A be an infinite set of integers with $x\neq y$ for distinct points.'))
        db.execute('INSERT INTO source_provenance VALUES(?,?)',('erdosproblems_site','2026-02-01'))
    raw = mirror.read_bytes()
    monkeypatch.setattr(module,'MIRROR_BLOB',hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest())
    args[6],args[7] = mirror,hashlib.sha256(raw).hexdigest()
    result = prepare(*args[:-1],profile='mirror')
    assert len(result['items'])==1
    assert json.loads(result['items'][0]['provenance'])['reference_snapshot_as_of']=='2026-02-01'
    report = _report(result)
    site, editorial, audit, reviews, upstream, _, evidence, _, metadata = args
    assert apply(report,site,editorial,audit,reviews,metadata,upstream,evidence,tmp_path/'mirror-backup') == {
        'inserted':1,'already_applied':0}
    verify(tmp_path/'mirror-backup')
    assert apply(report,site,editorial,audit,reviews,metadata,upstream,evidence,tmp_path/'mirror-replay') == {
        'inserted':0,'already_applied':1}
    mirror.write_bytes(b'tampered')
    with pytest.raises(ValueError,match='evidence checksum'):
        apply(report,site,editorial,audit,reviews,metadata,upstream,evidence,tmp_path/'bad')


def test_extended_profile_recovers_nu_only_from_reference():
    from scripts.research_card_source_escape_l188 import repair_mirror_body_v2
    source = 'Let A be a counting function with $\nu(r)$ for each radius and all points.'
    reference = r'Let A be a counting function with $\nu(r)$ for each radius and all points.'
    fixed, changes = repair_mirror_body_v2(source,reference)
    assert fixed == reference and changes == ['nu']
    with pytest.raises(ValueError):
        repair_mirror_body_v2(source,reference.replace(r'\nu(r)',r'u(r)'))


def test_extended_profile_preserves_existing_machine_title_draft(tmp_path, monkeypatch):
    from scripts import research_card_source_escape_l188 as module
    from site_app.research_card_editorial_l188 import save_card_draft
    from site_app.problem_editorial_store import digest, MARKER
    from scripts.research_card_draft_scan_l188 import scan
    args = list(make_inputs(tmp_path))
    site, editorial, _, reviews, upstream, _, _, _, metadata = args
    with sqlite3.connect(site) as db:
        original = db.execute("SELECT statement FROM research_cards WHERE id='card-103'").fetchone()[0]
    title, body = original.split('. ',1)
    draft = MARKER+'\n## '+title+'\n\n'+body+'\n'
    save_card_draft(site,editorial,'card-103',digest(original),title,draft,'machine',
                    json.dumps({'kind':'l188_external_exact_title_v1'}),0)
    audit = tmp_path/'draft-audit.sqlite'
    scan(site,editorial,audit)
    mirror = tmp_path/'mirror.db'
    with sqlite3.connect(mirror) as db:
        db.execute('CREATE TABLE problems(number TEXT,statement TEXT)')
        db.execute('CREATE TABLE source_provenance(source TEXT,as_of TEXT)')
        db.execute('INSERT INTO problems VALUES(?,?)',('103',r'Let A be an infinite set of integers with $x\neq y$ for distinct points.'))
        db.execute('INSERT INTO source_provenance VALUES(?,?)',('erdosproblems_site','2026-02-01'))
    raw = mirror.read_bytes()
    monkeypatch.setattr(module,'MIRROR_BLOB',hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest())
    args[2],args[6],args[7] = audit,mirror,hashlib.sha256(raw).hexdigest()
    result = prepare(*args[:-1],profile='mirror-v2')
    assert len(result['items'])==1
    report = _report(result)
    assert apply(report,site,editorial,audit,reviews,metadata,upstream,mirror,tmp_path/'before-v2') == {
        'inserted':1,'already_applied':0}
    with sqlite3.connect(editorial) as db:
        rows=db.execute("SELECT revision,title,markdown FROM card_editorial_history ORDER BY revision").fetchall()
    assert len(rows)==2 and rows[0] == (1,title,draft)
    assert rows[1][0:2] == (2,title) and r'\neq' in rows[1][2]
    assert apply(report,site,editorial,audit,reviews,metadata,upstream,mirror,tmp_path/'replay-v2') == {
        'inserted':0,'already_applied':1}
    save_card_draft(site,editorial,'card-103',digest(original),'Teacher title',
                    MARKER+'\n## Teacher title\n\nTeacher edit','manual','human edit',2)
    with pytest.raises(ValueError,match='Preview changed'):
        apply(report,site,editorial,audit,reviews,metadata,upstream,mirror,tmp_path/'manual-preserved')
    with sqlite3.connect(editorial) as db:
        assert db.execute("SELECT origin,title FROM card_editorial_history ORDER BY revision DESC LIMIT 1").fetchone() == ('manual','Teacher title')
