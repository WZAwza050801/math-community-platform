import hashlib
import json
import sqlite3

import pytest

from test_research_backup_l188 import inputs
from site_app.research_backup_l188 import backup
from scripts.research_portable_bundle_l188 import create, verify


def prepare(tmp_path, inputs):
    paper = b'paper source'
    checksum = hashlib.sha256(paper).hexdigest()
    with sqlite3.connect(inputs[1]) as db:
        db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
                      VALUES(?,?,?,?,?,?,?)''',
                   ('p1', 1, 'a' * 64, 'title', 'draft', 'draft',
                    json.dumps({'paper': {'arxiv': '2401.00001', 'paper_sha256': checksum}})))
    backup_dir = tmp_path / 'backup'
    backup(*inputs, backup_dir)
    code = tmp_path / 'code'
    for directory in ('site_app', 'scripts'):
        (code / directory).mkdir(parents=True)
    for name in ('pyproject.toml', 'uv.lock', 'site_app/app.py', 'site_app/.env', 'scripts/credentials.json'):
        (code / name).write_text('test', encoding='utf-8')
    data, cache, recovered = (tmp_path / n for n in ('data', 'cache', 'recovered'))
    for path in (data, cache, recovered):
        path.mkdir()
    (cache / '2401.00001.tex').write_bytes(paper)
    with sqlite3.connect(data / 'job.sqlite') as db:
        db.execute('CREATE TABLE manifest(id)')
        db.execute('CREATE TABLE tasks(state)')
        db.executemany('INSERT INTO tasks VALUES(?)', [('pending',), ('ready',)])
    scan = tmp_path / 'scan.sqlite'
    with sqlite3.connect(scan) as db:
        db.execute('CREATE TABLE scan_manifest(id)')
    upstream, handoff = tmp_path / 'upstream.json', tmp_path / 'handoff.md'
    upstream.write_text('{}')
    handoff.write_text('handoff')
    return backup_dir, code, data, cache, recovered, [scan], upstream, tmp_path / 'source.sqlite', handoff


def test_bundle_preserves_history_evidence_and_pending_without_secrets(tmp_path, inputs):
    args = prepare(tmp_path, inputs)
    output = tmp_path / 'bundle'
    info = create(*args, output)
    assert info['research_snapshot_matches_metadata'] is True
    assert info['paper_references'] == 1
    assert info['job_databases'] == 1
    assert info['job_states'] == {'pending': 1, 'ready': 1}
    assert verify(output) == info
    assert (output / 'papers/cache/2401.00001.tex').read_bytes() == b'paper source'
    assert not (output / 'code/site_app/.env').exists()
    assert not (output / 'code/scripts/credentials.json').exists()
    with sqlite3.connect(output / 'jobs/job.sqlite') as db:
        assert db.execute("SELECT count(*) FROM tasks WHERE state='pending'").fetchone()[0] == 1
    (output / 'papers/cache/2401.00001.tex').write_bytes(b'tampered')
    with pytest.raises(ValueError, match='checksum mismatch'):
        verify(output)


def test_bundle_refuses_missing_paper_and_unsafe_output(tmp_path, inputs):
    args = prepare(tmp_path, inputs)
    (args[3] / '2401.00001.tex').unlink()
    with pytest.raises(ValueError, match='Missing referenced paper'):
        create(*args, tmp_path / 'missing')
    with pytest.raises(ValueError, match='outside all input'):
        create(*args, args[2] / 'nested')


def test_bundle_refuses_unlisted_files(tmp_path, inputs):
    args = prepare(tmp_path, inputs)
    output = tmp_path / 'bundle'
    create(*args, output)
    (output / 'extra').write_text('unlisted')
    with pytest.raises(ValueError, match='unlisted'):
        verify(output)


def test_bundle_rejects_research_source_with_changed_metadata(tmp_path, inputs):
    args = prepare(tmp_path, inputs)
    with sqlite3.connect(args[7]) as db:
        db.execute("UPDATE problems SET self_contained='changed source'")
    with pytest.raises(ValueError, match='does not match the metadata'):
        create(*args, tmp_path / 'mismatch')


def test_bundle_requires_referenced_external_evidence(tmp_path, inputs):
    args = list(prepare(tmp_path, inputs))
    evidence = tmp_path / 'formal-evidence.json'
    evidence.write_text('{"public":"reference"}',encoding='utf8')
    checksum = hashlib.sha256(evidence.read_bytes()).hexdigest()
    mirror = tmp_path/'mirror.db'
    mirror.write_bytes(b'fixed mirror evidence')
    mirror_checksum = hashlib.sha256(mirror.read_bytes()).hexdigest()
    with sqlite3.connect(inputs[1]) as db:
        raw = db.execute('SELECT provenance FROM editorial_history WHERE uid=?',('p1',)).fetchone()[0]
        provenance = json.loads(raw)
        provenance.update(kind='l188_card_reference_escape_v1',evidence_sha256=checksum)
        db.execute('UPDATE editorial_history SET provenance=? WHERE uid=?',(json.dumps(provenance),'p1'))
        db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
            VALUES(?,?,?,?,?,?,?)''',('p1',2,'a'*64,'title','draft','draft',
            json.dumps({'kind':'l188_card_mirror_escape_v1','evidence_sha256':mirror_checksum})))
        db.execute('''INSERT INTO editorial_history(uid,revision,source_hash,title,markdown,status,provenance)
            VALUES(?,?,?,?,?,?,?)''',('p1',3,'a'*64,'title','draft','draft',
            json.dumps({'kind':'l188_card_mirror_escape_v2','evidence_sha256':mirror_checksum})))
    args[0] = tmp_path / 'backup-with-reference'
    backup(*inputs, args[0])
    with pytest.raises(ValueError, match='external evidence is missing'):
        create(*args,tmp_path/'missing-evidence')
    output = tmp_path/'with-evidence'
    info = create(*args,output,[evidence,mirror])
    assert info['external_evidence_files'] == 2
    assert (output/'evidence'/(checksum+'.json')).read_bytes() == evidence.read_bytes()
    assert (output/'evidence'/(mirror_checksum+'.db')).read_bytes() == mirror.read_bytes()
    assert verify(output) == info


def test_bundle_indexes_pinned_class_evidence_from_history(tmp_path):
    from scripts.research_portable_bundle_l188 import external_evidence_hashes
    path=tmp_path/'editorial.sqlite'
    checksum='a'*64
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE editorial_history(provenance TEXT)')
        db.execute('INSERT INTO editorial_history VALUES(?)',(json.dumps({'kind':'source_macro_exact_l188_batch_v1',
            'paper_evidence':{'format':'research-pinned-class-evidence-v1','evidence_sha256':checksum}}),))
    assert external_evidence_hashes(path)=={checksum}


def test_bundle_indexes_original_paper_archive_for_incomplete_macro_restore(tmp_path):
    from scripts.research_portable_bundle_l188 import external_evidence_hashes
    path = tmp_path / 'editorial.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE editorial_history(provenance TEXT)')
        db.execute('INSERT INTO editorial_history VALUES(?)', (json.dumps({
            'kind': 'l188_incomplete_macro_restore_v1', 'archive_sha256': 'b' * 64}),))
    assert external_evidence_hashes(path) == {'b' * 64}


def test_bundle_preserves_explicit_supplemental_source_proof(tmp_path, inputs):
    args = prepare(tmp_path, inputs)
    evidence = tmp_path / 'paper.archive'
    evidence.write_bytes(b'fixed public source archive')
    checksum = hashlib.sha256(evidence.read_bytes()).hexdigest()
    output = tmp_path / 'bundle-extra'
    info = create(*args, output, supplemental_evidence=[evidence])
    assert info['supplemental_evidence_files'] == 1
    assert (output/'supplemental-evidence'/(checksum+'.archive')).read_bytes() == evidence.read_bytes()
    assert verify(output) == info
    (output/'supplemental-evidence'/(checksum+'.archive')).write_bytes(b'changed')
    with pytest.raises(ValueError, match='checksum mismatch'):
        verify(output)


def test_bundle_can_include_fixed_source_metadata_xml(tmp_path, inputs):
    args=prepare(tmp_path,inputs)
    metadata=tmp_path/'metadata.xml';metadata.write_text('<feed/>',encoding='utf8')
    checksum=hashlib.sha256(metadata.read_bytes()).hexdigest()
    output=tmp_path/'bundle-with-xml'
    info=create(*args,output,supplemental_evidence=[metadata])
    assert info['supplemental_evidence_files']==1
    assert (output/'supplemental-evidence'/(checksum+'.xml')).read_bytes()==metadata.read_bytes()
    assert verify(output)==info
