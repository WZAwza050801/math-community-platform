"""Isolated synthetic members and drafts only."""
import hashlib
import json
import sqlite3
from contextlib import closing
from html import unescape

import pytest

from site_app import campus_audit_reading as audit
from test_trial_catalog_reading import reading


def make_data(client, path, monkeypatch):
    uids = sorted(client.app.state.campus_trial_uids)
    rows = [dict(uid=uid, title='题目 <script>测试</script>', kind='existing',
                 key=str(i+1), batch=1, grade='B', pending=['定义'], msc=['53D42'],
                 markdown='正文 “预览” <img src=x> 相关题 candidate-a', checked='2026-12-27')
            for i, uid in enumerate(uids)]
    rows.append(dict(rows[0], uid='candidate-a', key='U7', kind='candidate', grade='E',
                     origin='example', credit='CC BY 4.0', pending=[]))
    data = json.dumps(rows).encode()
    monkeypatch.setattr(audit, 'SHA256', hashlib.sha256(data).hexdigest())
    path.write_bytes(data)
    return uids


def test_auth_snapshot_and_readonly(reading, monkeypatch):
    client, folder = reading
    path = folder / audit.SNAPSHOT
    assert audit.PATH not in client.get('/problems').text
    uids = make_data(client, path, monkeypatch)
    audit.install(client.app)
    assert audit.PATH in client.get('/problems').text
    response = client.get(audit.PATH, params={'q':'53d42','grade':'E','kind':'candidate'})
    assert response.status_code == 200 and '共 1 题' in response.text
    assert '&lt;script&gt;测试' in response.text and '待专家审定' in response.text
    assert 'no-store' in response.headers['cache-control']
    detail = client.get(audit.PATH+'candidate-a?kind=candidate')
    assert '&lt;img src=x&gt;' in detail.text and 'CC BY 4.0' in detail.text
    assert audit.PATH+'?kind=candidate' in unescape(detail.text)
    assert client.get(audit.PATH+'missing').status_code == 404
    assert client.get('/problems/candidate-a').status_code == 404
    assert client.post(audit.PATH+uids[0]).status_code == 405
    assert '共 2 题' in client.get(audit.PATH+'?grade=B').text
    assert '共 1 题' in client.get(audit.PATH+'?q=candidate-a').text
    assert '没有符合条件' in client.get(audit.PATH+'?q=unknown').text
    assert '待核项' in client.get(audit.PATH+uids[0]).text
    with closing(sqlite3.connect(folder/'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='reader'")
    assert client.get(audit.PATH+uids[0]).status_code == 403
    client.cookies.clear()
    assert client.get(audit.PATH, follow_redirects=False).status_code == 303


def test_disabled_if_unbound_or_modified(reading, monkeypatch):
    client, folder = reading
    path = folder / audit.SNAPSHOT
    make_data(client, path, monkeypatch)
    with pytest.raises(ValueError):
        audit._load(path, set())
    path.write_bytes(path.read_bytes() + b' ')
    audit.install(client.app)
    assert not hasattr(client.app.state, 'audit_reading_count')
    assert client.get(audit.PATH).status_code == 404
