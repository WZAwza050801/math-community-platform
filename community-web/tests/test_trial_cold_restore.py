"""S10: restore a stopped synthetic release, then resume its private correction workflow."""
from contextlib import closing
import importlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_backup import copy_dataset, restore_isolated, verify
from scripts.campus_trial_catalog import build
from scripts.campus_trial_select import sha256_file
from site_app.campus_trial_access import validate
from site_app.pilot_mail import password_hash
from site_app.problem_editorial_store import MARKER
from site_app.trial_research_archive import document_ref
from test_trial_catalog_selection import _batch_inputs, _source_inputs
from test_trial_corrections import action
from test_trial_research_archive import PDF, TEX, _make_archive


ORIGIN = 'https://trial.example.invalid'
PASSWORD = 'cold-restore-synthetic-password'
CORE = ('index.sqlite', 'editorial.sqlite', 'audit.sqlite', 'manifest.json', 'selection.json')


def _seed_users(root):
    users = (
        ('member', [], 1, 0), ('peer', [], 1, 0), ('unverified', [], 0, 0),
        ('revoked', [], 1, 1), ('reviewer', ['archive_editor'], 1, 0),
        ('publisher', ['archive_publisher'], 1, 0),
    )
    with closing(sqlite3.connect(root / 'index.sqlite')) as db, db:
        for actor, roles, verified, closed in users:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                           email_verified,roles,closed) VALUES(?,?,?,?,?,?,?,?)''',
                       (actor, actor, actor + '@example.invalid', password_hash(PASSWORD), actor,
                        verified, json.dumps(roles), closed))
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)',
                       (actor, actor, actor, '2999-01-01T00:00:00Z'))


def _configure(monkeypatch, root, archive):
    settings = {
        'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(root / 'index.sqlite'),
        'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': ORIGIN,
        'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1', 'PROBLEM_TRIAL_FULL_CATALOG': '1',
        'PROBLEM_TRIAL_MANIFEST': str(root / 'manifest.json'),
        'PROBLEM_EDITORIAL_DB': str(root / 'editorial.sqlite'),
        'PROBLEM_BODY_AUDIT_DB': str(root / 'audit.sqlite'),
        'PROBLEM_TRIAL_RELEASE_SELECTION': str(root / 'selection.json'),
        'PROBLEM_TRIAL_ARCHIVE': str(archive),
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    for name in ('PROBLEM_METADATA_DB', 'PROBLEM_REVIEW_DB', 'PROBLEM_VARIANT_AUDIT_DB',
                 'PROBLEM_CARD_AUDIT_DB', 'PROBLEM_NUMERIC_AUDIT_DB', 'PROBLEM_TITLE_AUDIT_DB'):
        monkeypatch.delenv(name, raising=False)


def _reload(module):
    return importlib.reload(module).app


def _submit(client):
    client.cookies.set('session', 'member')
    form = {'csrf': 'member', 'intent': 'cold-restore-submission', 'version': '1',
            'location': '第一段', 'body': '冷恢复前的私人纠错内容', 'source': '原文第一节'}
    result = client.post('/problems/a/correction', data=form, follow_redirects=False)
    assert result.status_code == 303, result.text
    replay = client.post('/problems/a/correction', data=form, follow_redirects=False)
    assert replay.status_code == 303 and replay.headers['location'] == result.headers['location']
    receipt = result.headers['location']
    client.cookies.set('session', 'peer')
    assert client.get(receipt).status_code == 404
    client.cookies.set('session', 'member')
    assert '已收到' in client.get(receipt).text
    return receipt


def _export(client, actor):
    client.cookies.set('session', actor)
    return client.post('/account/export', data={'csrf': actor, 'handle': actor, 'password': PASSWORD})


def _snapshot(root):
    with closing(sqlite3.connect(root / 'index.sqlite')) as db:
        return {
            'releases': db.execute('SELECT uid,version,review FROM trial_releases ORDER BY uid').fetchall(),
            'corrections': db.execute('''SELECT id,user_id,uid,seen_version,state,revision,published_version,reply
                FROM trial_corrections ORDER BY id''').fetchall(),
            'correction_events': db.execute('''SELECT id,case_id,actor,action,from_state,to_state,reason,created_at
                FROM trial_correction_events ORDER BY id''').fetchall(),
            'release_events': db.execute('''SELECT uid,version,actor,reason,created_at
                FROM trial_release_events ORDER BY uid,version''').fetchall(),
            'notifications': db.execute('SELECT user_id,event_key FROM notifications ORDER BY user_id,event_key').fetchall(),
            'selection_sha': db.execute('SELECT selection_sha FROM trial_release_config WHERE id=1').fetchone()[0],
        }


def _check_databases(root, archive):
    for path in (*(root / name for name in CORE[:3]), archive / '题目档案.sqlite'):
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
            assert db.execute('PRAGMA foreign_key_check').fetchall() == []


def test_complete_cold_restore_reconciles_reading_permissions_and_correction(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    source = tmp_path / 'source'
    assert build(*inputs, source, **approved)['eligible'] == 2
    archive = _make_archive(tmp_path, approved)
    _seed_users(source)
    _configure(monkeypatch, source, archive)
    import site_app.internal_archive as module

    with TestClient(_reload(module), base_url=ORIGIN) as client:
        client.cookies.set('session', 'member')
        assert client.get('/api/v1/problems/a').json()['trialEdition']['version'] == 1
        receipt = _submit(client)
    before = _snapshot(source)
    source_core_hashes = {name: sha256_file(source / name) for name in CORE}

    backup = tmp_path / 'cold-backup'
    copied = copy_dataset([source / name for name in CORE[:4]], backup,
                          selection=source / 'selection.json', archive=archive)
    assert copied['format'] == 'campus-trial-offline-copy-v2'
    assert copied['rollback_ready'] is False and copied['cross_database_atomic'] is False
    assert {'selection.json', 'archive/题目档案.sqlite', 'archive/资料/论文/shared.pdf',
            'archive/资料/论文/source.tex'} <= set(copied['files'])
    assert verify(backup) == copied

    # A later source write must not leak into the already-frozen cold backup.
    with closing(sqlite3.connect(source / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,email_verified)
                      VALUES('after-backup','after-backup','after@example.invalid','x','备份后写入',1)""")
    assert sha256_file(source / 'index.sqlite') != source_core_hashes['index.sqlite']
    assert {name: sha256_file(source / name) for name in CORE[1:]} == {
        name: source_core_hashes[name] for name in CORE[1:]}

    restored = tmp_path / 'new-empty-restore'
    restored_receipt = restore_isolated(backup, restored)
    assert restored_receipt['format'] == copied['format']
    assert restored_receipt['files'] == copied['files']
    assert restored_receipt['rollback_ready'] is False
    restored_archive = restored / 'archive'
    assert _snapshot(restored) == before
    assert {name: sha256_file(restored / name) for name in CORE} == source_core_hashes
    _check_databases(restored, restored_archive)
    assert validate(restored / 'index.sqlite', restored / 'editorial.sqlite', restored / 'audit.sqlite',
                    restored / 'manifest.json', full_catalog=True) == frozenset({'a', 'b'})
    with closing(sqlite3.connect(restored / 'index.sqlite')) as db:
        assert db.execute("SELECT 1 FROM users WHERE forum_user_id='after-backup'").fetchone() is None

    # D03 negative: an initialized index rejects a different release selection.
    mismatched = tmp_path / 'mismatched-selection'
    shutil.copytree(restored, mismatched)
    selection_path = mismatched / 'selection.json'
    selection = json.loads(selection_path.read_text(encoding='utf-8'))
    selection['a']['reason'] = '不匹配的合成选择'
    selection_path.write_text(json.dumps(selection, ensure_ascii=False), encoding='utf-8')
    _configure(monkeypatch, mismatched, mismatched / 'archive')
    with pytest.raises(RuntimeError, match='Trial release selection changed after initialization'):
        with TestClient(_reload(module), base_url=ORIGIN):
            pass

    _configure(monkeypatch, restored, restored_archive)
    with TestClient(_reload(module), base_url=ORIGIN) as client:
        client.cookies.set('session', 'member')
        assert client.get(receipt).status_code == 200 and '已收到' in client.get(receipt).text
        assert client.get('/api/v1/problems/a').json()['trialEdition'] == {'version': 1, 'review': 'pending'}
        assert '找到 2 道题' in client.get('/problems').text
        assert '找到 1 道题' in client.get('/problems', params={'paper': 'Second paper a'}).text
        assert client.get('/api/v1/problems/not-selected').status_code == 404

        # D06: controlled source bytes and their cross-problem boundary survive restoration.
        pdf_path = '/problems/a/evidence/' + document_ref('paper-shared') + '/content'
        tex_path = '/problems/b/evidence/' + document_ref('tex-b') + '/content'
        assert client.get(pdf_path).content == PDF
        assert client.get(tex_path).content == TEX.encode('utf-8')
        assert client.get('/problems/a/evidence/' + document_ref('tex-b') + '/content').status_code == 404

        # D05 subset: no anonymous, unverified or closed account receives private content.
        for actor in (None, 'unverified', 'revoked'):
            client.cookies.clear()
            if actor:
                client.cookies.set('session', actor)
            for path in ('/problems', '/problems/a', '/api/v1/problems/a', pdf_path, receipt):
                response = client.get(path, follow_redirects=False)
                rejected = {303, 401, 403, 404} if actor is None else {403, 404}
                assert response.status_code in rejected, (actor, path, response.status_code)
                assert 'Title a' not in response.text and '冷恢复前的私人纠错内容' not in response.text

        # Revocation after restoration must also close the real personal-data export.
        with closing(sqlite3.connect(restored / 'index.sqlite')) as db, db:
            db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
        blocked_export = _export(client, 'member')
        assert blocked_export.status_code == 403
        assert '冷恢复前的私人纠错内容' not in blocked_export.text
        with closing(sqlite3.connect(restored / 'index.sqlite')) as db, db:
            db.execute("UPDATE users SET email_verified=1 WHERE forum_user_id='member'")

        # D08: resume the restored private case; another role publishes version 2.
        case_id = receipt.rsplit('/', 1)[-1]
        staff_url = '/staff/problem-corrections/' + case_id
        assert action(client, staff_url, 'reviewer', 'take', 1).status_code == 303
        assert action(client, staff_url, 'reviewer', 'propose', 2, base='1', title='冷恢复后的新标题',
                      markdown=MARKER + '\n<!-- math-macros: sphere -->\n## 陈述\n'
                               + r'恢复后发布的内容 \(\S^2\)').status_code == 303
        assert action(client, staff_url, 'reviewer', 'approve', 3, base='1', proposal='2').status_code == 303
        client.cookies.set('session', 'member')
        assert '待发布' in client.get(receipt).text
        assert '恢复后发布的内容' not in client.get('/problems/a').text
        assert action(client, staff_url, 'reviewer', 'publish', 4, base='1', proposal='2',
                      reply='恢复后已核对').status_code == 404
        with closing(sqlite3.connect(restored / 'index.sqlite')) as db, db:
            db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='publisher'")
        assert action(client, staff_url, 'publisher', 'publish', 4, base='1', proposal='2',
                      reply='恢复后已核对').status_code == 404
        with closing(sqlite3.connect(restored / 'index.sqlite')) as db, db:
            assert db.execute("SELECT version FROM trial_releases WHERE uid='a'").fetchone()[0] == 1
            assert db.execute('SELECT count(*) FROM notifications').fetchone()[0] == 0
            db.execute("UPDATE users SET roles='[\"archive_publisher\"]' WHERE forum_user_id='publisher'")
        assert action(client, staff_url, 'publisher', 'publish', 4, base='1', proposal='2',
                      reply='恢复后已核对').status_code == 303
        client.cookies.set('session', 'peer')
        assert client.get(receipt).status_code == 404
        client.cookies.set('session', 'member')
        assert '已更正' in client.get(receipt).text and '恢复后已核对' in client.get(receipt).text
        assert client.get('/api/v1/problems/a').json()['trialEdition'] == {'version': 2, 'review': 'reviewed'}
        assert '冷恢复后的新标题' in client.get('/problems').text
        match = client.get('/api/v1/search', params={'q': '恢复后发布的内容', 'scope': 'problem'}).json()['items']
        assert len(match) == 1 and match[0]['title'] == '冷恢复后的新标题'

        own_export = _export(client, 'member')
        assert own_export.status_code == 200 and own_export.headers['cache-control'] == 'private, no-store'
        own_corrections = own_export.json()['scope']['problem_corrections']
        assert len(own_corrections) == 1 and own_corrections[0]['id'] == case_id
        assert own_corrections[0]['published_version'] == 2 and own_corrections[0]['state'] == 'fixed'
        peer_export = _export(client, 'peer')
        assert peer_export.status_code == 200 and peer_export.json()['scope']['problem_corrections'] == []
        assert '冷恢复前的私人纠错内容' not in peer_export.text
        closed_export = _export(client, 'revoked')
        assert closed_export.status_code == 403 and '冷恢复前的私人纠错内容' not in closed_export.text

        # The old archive binding must fail closed instead of presenting version 1 as version 2 evidence.
        client.cookies.set('session', 'member')
        assert client.get(pdf_path).status_code == 404
        assert client.get('/problems/b/evidence/' + document_ref('paper-shared') + '/content').content == PDF

    with closing(sqlite3.connect(restored / 'index.sqlite')) as db:
        assert db.execute("SELECT version FROM trial_releases WHERE uid='a'").fetchone()[0] == 2
        assert db.execute("SELECT state,published_version FROM trial_corrections WHERE id=?", (case_id,)).fetchone() == ('fixed', 2)
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id='member'").fetchone()[0] == 1
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []


def test_complete_restore_rejects_tampered_selection_and_archive(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    source = tmp_path / 'source'
    build(*inputs, source, **approved)
    archive = _make_archive(tmp_path, approved)
    backup = tmp_path / 'backup'
    copy_dataset([source / name for name in CORE[:4]], backup,
                 selection=source / 'selection.json', archive=archive)

    damaged = tmp_path / 'damaged-selection'
    shutil.copytree(backup, damaged)
    (damaged / 'selection.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError, match='checksum'):
        restore_isolated(damaged, tmp_path / 'selection-restore')
    assert not (tmp_path / 'selection-restore').exists()

    damaged = tmp_path / 'damaged-archive'
    shutil.copytree(backup, damaged)
    with (damaged / 'archive' / '资料' / '论文' / 'shared.pdf').open('ab') as stream:
        stream.write(b'damaged')
    with pytest.raises(ValueError, match='checksum'):
        restore_isolated(damaged, tmp_path / 'archive-restore')
    assert not (tmp_path / 'archive-restore').exists()


def test_complete_backup_cli_round_trip_uses_runnable_manifest_name(tmp_path):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    source = tmp_path / 'source'
    build(*inputs, source, **approved)
    archive = _make_archive(tmp_path, approved)
    backup = tmp_path / 'cli-backup'
    command = [sys.executable, '-B', '-m', 'scripts.campus_trial_backup', 'copy']
    for name in CORE[:4]:
        command += ['--' + ('manifest' if name == 'manifest.json' else name.removesuffix('.sqlite')),
                    str(source / name)]
    command += ['--selection', str(source / 'selection.json'), '--archive', str(archive),
                '--destination', str(backup), '--writers-stopped']
    result = subprocess.run(command, check=True, capture_output=True, text=True, encoding='utf-8')
    receipt = json.loads(result.stdout)
    assert receipt['format'] == 'campus-trial-offline-copy-v2'
    assert (backup / 'manifest.json').is_file() and not (backup / 'candidates.json').exists()

    restored = tmp_path / 'cli-restore'
    result = subprocess.run([sys.executable, '-B', '-m', 'scripts.campus_trial_backup',
                             'restore-isolated', str(backup), str(restored)],
                            check=True, capture_output=True, text=True, encoding='utf-8')
    restored_receipt = json.loads(result.stdout)
    assert restored_receipt['files'] == receipt['files']
    assert (restored / 'manifest.json').is_file()
    assert (restored / 'archive' / '资料' / '论文' / 'shared.pdf').read_bytes() == PDF
    assert validate(restored / 'index.sqlite', restored / 'editorial.sqlite', restored / 'audit.sqlite',
                    restored / 'manifest.json', full_catalog=True) == frozenset({'a', 'b'})
    _check_databases(restored, restored / 'archive')
    with pytest.raises(FileExistsError):
        restore_isolated(backup, restored)


def test_restored_startup_rejects_each_cross_package_core_file(tmp_path, monkeypatch):
    inputs = _source_inputs(tmp_path)
    approved = _batch_inputs(tmp_path, inputs[0], inputs[1])
    source = tmp_path / 'source'
    build(*inputs, source, **approved)
    archive = _make_archive(tmp_path, approved)
    _seed_users(source)
    _configure(monkeypatch, source, archive)
    import site_app.internal_archive as module
    with TestClient(_reload(module), base_url=ORIGIN):
        pass
    original_hashes = {name: sha256_file(source / name) for name in CORE}

    other_inputs = tmp_path / 'other-inputs'
    other_inputs.mkdir()
    other_approved = _batch_inputs(other_inputs, inputs[0], inputs[1], uids=('b',))
    other = tmp_path / 'other-package'
    build(*inputs, other, **other_approved)

    for name in CORE:
        mismatched = tmp_path / ('mismatched-' + name.replace('.', '-'))
        shutil.copytree(source, mismatched)
        shutil.copyfile(other / name, mismatched / name)
        _configure(monkeypatch, mismatched, archive)
        try:
            with TestClient(_reload(module), base_url=ORIGIN):
                pass
        except RuntimeError:
            pass
        else:
            pytest.fail(f'cross-package file was accepted: {name}')
        assert sha256_file(mismatched / name) == sha256_file(other / name)
    assert {name: sha256_file(source / name) for name in CORE} == original_hashes
