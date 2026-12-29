"""Append-only campus reading, independent of any real member account or question."""
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from site_app import campus_audit_reading as audit, expert_store
from test_campus_audit_reading import make_data
from test_trial_catalog_reading import reading


def batch(folder, monkeypatch, bad=''):
    directory = folder / 'audit-batches'
    directory.mkdir()
    uids = [f'op-2026-{i:06}' for i in range(800000, 800020)]
    plan = '\n'.join(uids).encode()
    monkeypatch.setattr(audit, 'PLAN_SHA256', hashlib.sha256(plan).hexdigest())
    (directory / 'uids.txt').write_bytes(plan if bad != 'plan' else b'')
    rows = [dict(uid=uid, title='续审', kind='added', key=str(i), batch=54, grade='D',
                 pending=['原始来源'], msc=['55P42'], markdown='新稿', checked='2026-12-29')
            for i, uid in enumerate(uids, 1061)]
    if bad == 'duplicate':
        rows[1]['uid'] = rows[0]['uid']
    if bad == 'short':
        rows.pop()
    if bad == 'status':
        rows[0]['grade'] = 'A'
    data = json.dumps(dict(batch=54, previous='x' if bad == 'link' else audit.SHA256,
                           receipt='a'*64, checkpoint='b'*64, rows=rows)).encode()
    n = 55 if bad == 'gap' else 54
    path = directory / f'b{n:03}-{hashlib.sha256(data).hexdigest()}.json'
    path.write_bytes(data if bad != 'bytes' else data + b' ')
    return uids


def test_append_and_restart(reading, monkeypatch):
    client, folder = reading
    path = folder / audit.SNAPSHOT
    old = make_data(client, path, monkeypatch)
    original = audit._load(path, set(old))
    uids = batch(folder, monkeypatch)
    audit.install(client.app)
    state = client.app.state
    assert state.audit_reading_count == len(original) + 20
    assert list(state.expert_index) == list(original) + uids
    assert state.expert_snapshot == audit.SHA256
    assert all(state.expert_index[k] == v for k, v in original.items())
    assert '共 20 题' in client.get(audit.PATH+'?grade=D').text
    detail = client.get(audit.PATH+uids[0]).text
    assert '待专家审定' in detail and '来源严重不足' in detail
    assert client.get('/problems/'+uids[0]).status_code == 404
    with closing(sqlite3.connect(':memory:')) as db:
        expert_store.initialize(db, original, audit.SHA256)
        db.execute('UPDATE expert_tasks SET owner=? WHERE uid=?', ('reader', old[0]))
        for _ in range(2):
            expert_store.initialize(db, state.expert_index, audit.SHA256)
        assert db.execute('SELECT owner FROM expert_tasks WHERE uid=?', (old[0],)).fetchone() == ('reader',)
        assert db.execute('SELECT owner,state FROM expert_tasks WHERE uid=?', (uids[0],)).fetchone() == (None, 'open')


@pytest.mark.parametrize('bad', ['gap', 'bytes', 'link', 'plan', 'short', 'duplicate', 'status'])
def test_reject_changed_batch(tmp_path, monkeypatch, bad):
    batch(tmp_path, monkeypatch, bad)
    with pytest.raises(ValueError):
        audit._append_batches(tmp_path / 'audit-batches', {})
