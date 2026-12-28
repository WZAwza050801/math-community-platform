"""Isolated member, reviewer, publisher and staff workflow."""
import importlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from scripts.campus_trial_build import build
from scripts.campus_trial_select import select
from site_app.db import connect, reindex
from site_app.pilot_mail import CampusMail
from site_app.problem_editorial_store import MARKER
from site_app.trial_editions import content_digest
from test_campus_trial_build import sample_inputs


@pytest.fixture
def editions(tmp_path, monkeypatch):
    inputs = sample_inputs(tmp_path)
    out = tmp_path / 'trial'
    build(*inputs, out)
    with closing(connect(out / 'index.sqlite')) as db, db:
        for actor, roles in [('member', []), ('peer', []), ('reviewer', ['archive_editor']),
                             ('reviewer2', ['archive_editor']), ('publisher', ['archive_publisher']),
                             ('staff', ['staff'])]:
            db.execute('''INSERT INTO users(forum_user_id,handle,email,password_hash,nickname,
                        email_verified,roles) VALUES(?,?,?,?,?,1,?)''',
                       (actor, actor, actor + '@example.invalid', 'x', actor, json.dumps(roles)))
            db.execute('INSERT INTO sessions VALUES(?,?,1,?,?)', (actor, actor, actor, '2999-01-01T00:00:00Z'))
    selection = tmp_path / 'release.json'
    with closing(connect(out / 'editorial.sqlite')) as db:
        draft = db.execute("SELECT title,markdown,revision FROM editorial WHERE uid='a'").fetchone()
    selection.write_text(json.dumps({'a': {'mode': 'pending', 'reason': 'Synthetic trial approval',
        'version': draft['revision'], 'content_sha256': content_digest(draft['title'], draft['markdown'])}}), encoding='utf-8')
    settings = {'SITE_ENV': 'staging', 'DEMO_FIXTURES': '0', 'COMMUNITY_DB': str(out / 'index.sqlite'),
                'PROBLEM_RESEARCH_ACCESS': 'campus', 'PUBLIC_ORIGIN': 'https://trial.example.invalid',
                'SESSION_SECRET': 'x' * 40, 'PROBLEM_RESEARCH_ROLE_GUARD': '1',
                'PROBLEM_TRIAL_MANIFEST': str(inputs[3]), 'PROBLEM_EDITORIAL_DB': str(out / 'editorial.sqlite'),
                'PROBLEM_BODY_AUDIT_DB': str(out / 'audit.sqlite'), 'PROBLEM_TRIAL_RELEASE_SELECTION': str(selection)}
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    import site_app.internal_archive as module
    with TestClient(importlib.reload(module).app, base_url=settings['PUBLIC_ORIGIN']) as client:
        yield client, out


def test_member_reads_only_open_edition(editions):
    client, _ = editions
    assert client.get('/api/v1/problems/a').status_code == 401
    client.cookies.set('session', 'member')
    detail = client.get('/api/v1/problems/a').json()
    assert detail['trialEdition'] == {'version': 1, 'review': 'pending'}
    assert '数学内容' in detail['statement']
    assert '待核对' in client.get('/problems/a').text
    assert client.get('/api/v1/problems/b').status_code == 404


def submit(client, version='1'):
    client.cookies.set('session', 'member')
    form = {'csrf': 'member', 'intent': 'submission-123456', 'version': version,
            'location': '第一段', 'body': '私下纠错内容', 'source': '原文第一节'}
    result = client.post('/problems/a/correction', data=form, follow_redirects=False)
    assert result.status_code == 303, result.text
    assert client.post('/problems/a/correction', data=form, follow_redirects=False).headers['location'] == result.headers['location']
    return result.headers['location']


def action(client, staff_url, actor, action_name, revision, **params):
    client.cookies.set('session', actor)
    data = {'csrf': actor, 'intent': f'case-action-{action_name}-{revision}', 'action': action_name,
            'revision': str(revision), 'reason': '内部说明', **params}
    return client.post(staff_url, data=data, follow_redirects=False)


def test_correction_is_private_and_publication_updates_title_text_search_and_receipt(editions):
    client, out = editions
    receipt = submit(client)
    staff_url = '/staff/problem-corrections/' + receipt.split('/')[-1]
    for actor in ('peer', 'staff', 'reviewer'):
        client.cookies.set('session', actor)
        assert client.get(receipt).status_code == 404
    client.cookies.set('session', 'staff')
    assert client.get(staff_url).status_code == 404
    assert action(client, staff_url, 'staff', 'take', 1).status_code == 404
    assert action(client, staff_url, 'reviewer', 'take', 1).status_code == 303
    assert action(client, staff_url, 'reviewer', 'propose', 2, base='1', title='新标题',
                  markdown=MARKER + '\n<!-- math-macros: sphere -->\n## 陈述\n'
                           + r'发布后才出现的内容 \(\S^2\)').status_code == 303
    detail = client.get(staff_url).text
    assert '修订差异' in detail and '-标题' in detail and '+新标题' in detail
    assert '-### 陈述' in detail and '+发布后才出现的内容' in detail
    assert action(client, staff_url, 'reviewer', 'approve', 3, base='1', proposal='2').status_code == 303
    client.cookies.set('session', 'member')
    assert '发布后才出现' not in client.get('/problems/a').text
    assert not client.get('/api/v1/search', params={'q': '发布后才出现', 'scope': 'problem'}).json()['items']
    assert '待发布' in client.get(receipt).text
    assert action(client, staff_url, 'reviewer', 'publish', 4, base='1', proposal='2', reply='已核对').status_code == 404
    client.cookies.set('session', 'publisher')
    assert '私下纠错内容' not in client.get(staff_url).text
    result = action(client, staff_url, 'publisher', 'publish', 4, base='1', proposal='2', reply='已核对')
    assert result.status_code == 303, result.text
    assert '私下纠错内容' not in client.get(staff_url).text
    assert action(client, staff_url, 'publisher', 'publish', 4, base='1', proposal='2', reply='已核对').status_code == 303
    client.cookies.set('session', 'reviewer')
    reviewed = client.get(staff_url).text
    assert '提交时第 1 版' in reviewed and '当前第 2 版' in reviewed
    assert '查看提交时的版本' in reviewed and '数学内容' in reviewed and '内部说明' in reviewed
    client.cookies.set('session', 'member')
    assert '已更正' in client.get(receipt).text and '内部说明' not in client.get(receipt).text
    assert '新标题' in client.get('/problems').text and '发布后才出现' in client.get('/problems/a').text
    assert not client.get('/api/v1/search', params={'q': '数学内容', 'scope': 'problem'}).json()['items']
    match = client.get('/api/v1/search', params={'q': '发布后才出现', 'scope': 'problem'}).json()['items'][0]
    assert match['title'] == '新标题' and match['trialEdition'] == {'version': 2, 'review': 'reviewed'}
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute("SELECT count(*) FROM notifications WHERE user_id='member'").fetchone()[0] == 1
        assert db.execute("SELECT statement FROM problems WHERE problem_uid='a'").fetchone()[0] == 'Original statement'
        reindex(db)
        db.commit()
    assert client.get('/api/v1/search', params={'q': '发布后才出现', 'scope': 'problem'}).json()['items'][0]['title'] == '新标题'
    with TestClient(client.app, base_url='https://trial.example.invalid') as restarted:
        restarted.cookies.set('session', 'member')
        assert restarted.get('/api/v1/problems/a').json()['trialEdition']['version'] == 2
        assert '已更正' in restarted.get(receipt).text


def test_workbench_and_transfer_respect_existing_feedback_boundaries(editions):
    client, out = editions
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("""INSERT INTO contact_cases(id,user_id,email,category,body,state,created_at)
            VALUES('ct-000000000000000000000001','member',NULL,'content','不该转交的原文','open','2026-12-05T08:00:00Z')""")
    path = '/staff/contact/ct-000000000000000000000001/trial-transfer'
    client.cookies.set('session', 'reviewer')
    assert client.get('/staff/workbench').status_code == 404
    assert client.get(path).status_code == 404
    client.cookies.set('session', 'staff')
    assert '站务工作台' in client.get('/staff/workbench').text
    assert '不该转交的原文' not in client.get(path).text
    form = {'csrf': 'staff', 'intent': 'transfer-intent-123', 'target': 'a:1',
            'location': '公式二', 'body': '供审校的最少必要说明'}
    result = client.post(path, data=form, follow_redirects=False)
    assert result.status_code == 303
    assert client.post(path, data=form, follow_redirects=False).status_code == 303
    assert client.post(path, data={**form, 'intent': 'transfer-intent-456'}, follow_redirects=False).status_code == 409
    assert 'name="target"' not in client.get(path).text
    client.cookies.set('session', 'reviewer')
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM trial_corrections').fetchone()[0] == 1
        case_id = db.execute('SELECT id FROM trial_corrections').fetchone()[0]
    detail = client.get('/staff/problem-corrections/' + case_id).text
    assert '供审校的最少必要说明' in detail and '不该转交的原文' not in detail
    client.cookies.set('session', 'member')
    feedback = client.get('/account/contact/ct-000000000000000000000001').text
    assert '已转交审校' in feedback and case_id in feedback


def test_pending_approval_cannot_publish_after_new_proposal_or_role_revocation(editions):
    client, out = editions
    receipt = submit(client)
    route = '/staff/problem-corrections/' + receipt.split('/')[-1]
    long_text = '中文公式说明' * 1600
    assert action(client, route, 'reviewer', 'propose', 1, base='1', title='长稿', markdown=long_text).status_code == 303
    assert action(client, route, 'reviewer', 'approve', 2, base='1', proposal='2').status_code == 303
    assert action(client, route, 'reviewer', 'propose', 3, base='1', title='替换稿',
                  markdown=r'无法发布的公式 \(\unknownCommand\)').status_code == 303
    assert action(client, route, 'publisher', 'publish', 3, base='1', proposal='2', reply='已更正').status_code == 409
    assert action(client, route, 'reviewer', 'approve', 4, base='1', proposal='3').status_code == 303
    assert action(client, route, 'publisher', 'publish', 5, base='1', proposal='3', reply='已更正').status_code == 422
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET roles='[]' WHERE forum_user_id='publisher'")
        assert db.execute('SELECT count(*) FROM notifications').fetchone()[0] == 0
    assert action(client, route, 'publisher', 'publish', 5, base='1', proposal='3', reply='已更正').status_code == 404
    assert client.get('/api/v1/trial-staff-access?role=archive_publisher').status_code == 404
    client.cookies.set('session', 'member')
    assert client.get('/api/v1/problems/a').json()['trialEdition']['version'] == 1
    assert '待发布' in client.get(receipt).text


def test_release_rechecks_role_after_formula_scan(editions, monkeypatch):
    from site_app import problem_editorial_latex

    client, out = editions
    receipt = submit(client)
    route = '/staff/problem-corrections/' + receipt.split('/')[-1]
    assert action(client, route, 'reviewer', 'propose', 1, base='1', title='新稿', markdown='核对后的陈述').status_code == 303
    assert action(client, route, 'reviewer', 'approve', 2, base='1', proposal='2').status_code == 303
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET roles=? WHERE forum_user_id='reviewer'",
                   (json.dumps(['archive_editor', 'archive_publisher']),))

    def scan_and_revoke(items):
        with closing(connect(out / 'index.sqlite')) as db, db:
            db.execute("UPDATE users SET roles=? WHERE forum_user_id='reviewer'", (json.dumps(['archive_editor']),))
        return {key: {'fallbacks': 0, 'warning': False} for key, _, _ in items}

    with monkeypatch.context() as step:
        step.setattr(problem_editorial_latex, 'render_many', scan_and_revoke)
        assert action(client, route, 'reviewer', 'publish', 3, base='1', proposal='2', reply='已更正').status_code == 404
    with closing(connect(out / 'index.sqlite')) as db, db:
        assert db.execute('SELECT version FROM trial_releases').fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM notifications').fetchone()[0] == 0
        db.execute("UPDATE users SET roles=? WHERE forum_user_id='reviewer'",
                   (json.dumps(['archive_editor', 'archive_publisher']),))
    assert action(client, route, 'reviewer', 'publish', 3, base='1', proposal='2', reply='已更正').status_code == 303


def test_expired_submission_and_reused_intent_cannot_create_or_change_cases(editions):
    client, out = editions
    client.cookies.set('session', 'member')
    form = {'csrf': 'member', 'intent': 'reader-intent-123456', 'version': '1',
            'location': '第一段', 'body': '原始纠错内容', 'source': '原文第一节'}
    assert client.post('/problems/a/correction', data={**form, 'version': '0',
                       'intent': 'expired-intent-123456'}, follow_redirects=False).status_code == 409
    result = client.post('/problems/a/correction', data=form, follow_redirects=False)
    assert result.status_code == 303
    replay = client.post('/problems/a/correction', data=form, follow_redirects=False)
    assert replay.status_code == 303 and replay.headers['location'] == result.headers['location']
    assert client.post('/problems/a/correction', data={**form, 'body': '相同意图的不同内容'},
                       follow_redirects=False).status_code == 409
    with closing(connect(out / 'index.sqlite')) as db:
        rows = db.execute('SELECT id,body FROM trial_corrections').fetchall()
        assert len(rows) == 1 and rows[0]['body'] == '原始纠错内容'


def test_reader_revocation_closes_saved_form_and_private_receipt(editions):
    client, out = editions
    receipt = submit(client)
    form_page = client.get('/problems/a/correction?version=1')
    assert form_page.status_code == 200
    fields = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]+)"', form_page.text))
    with closing(connect(out / 'index.sqlite')) as db, db:
        db.execute("UPDATE users SET email_verified=0 WHERE forum_user_id='member'")
    response = client.post('/problems/a/correction', data={**fields, 'location': '第二段',
                           'body': '撤权后不应创建', 'source': ''}, follow_redirects=False)
    assert response.status_code == 403 and '撤权后不应创建' not in response.text
    for path in (receipt, '/account/problem-corrections'):
        response = client.get(path)
        assert response.status_code == 403 and '私下纠错内容' not in response.text
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT count(*) FROM trial_corrections').fetchone()[0] == 1


def test_two_editors_cannot_save_competing_proposals_from_same_revision(editions):
    client, out = editions
    receipt = submit(client)
    route = '/staff/problem-corrections/' + receipt.split('/')[-1]
    barrier = Barrier(2)
    with TestClient(client.app, base_url=str(client.base_url)) as first, \
            TestClient(client.app, base_url=str(client.base_url)) as second:
        def propose(editor, actor, title, intent):
            barrier.wait(timeout=20)
            return action(editor, route, actor, 'propose', 1, base='1', title=title,
                          markdown=title + '\n正文', intent=intent)
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(propose, editor, actor, title, intent)
                     for editor, actor, title, intent in (
                         (first, 'reviewer', '编辑甲稿', 'concurrent-propose-a'),
                         (second, 'reviewer2', '编辑乙稿', 'concurrent-propose-b'))]
            statuses = [call.result(timeout=30).status_code for call in calls]
    assert sorted(statuses) == [303, 409]
    with closing(connect(out / 'index.sqlite')) as db:
        case = db.execute('SELECT state,revision,proposal_version FROM trial_corrections').fetchone()
        assert dict(case) == {'state': 'reviewing', 'revision': 2, 'proposal_version': 2}
        assert db.execute('SELECT count(*) FROM trial_editions WHERE version=2').fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM trial_correction_events WHERE action='propose'").fetchone()[0] == 1
        assert db.execute("""SELECT count(*) FROM trial_correction_intents
                          WHERE actor IN ('reviewer','reviewer2')""").fetchone()[0] == 1


def test_renderer_outage_is_retryable_without_partial_release(editions, monkeypatch):
    from site_app import problem_editorial_latex

    client, out = editions
    receipt = submit(client)
    route = '/staff/problem-corrections/' + receipt.split('/')[-1]
    assert action(client, route, 'reviewer', 'propose', 1, base='1', title='新稿',
                  markdown='核对后的陈述').status_code == 303
    assert action(client, route, 'reviewer', 'approve', 2, base='1', proposal='2').status_code == 303

    def unavailable(items):
        raise OSError('synthetic renderer outage')

    with monkeypatch.context() as step:
        step.setattr(problem_editorial_latex, 'render_many', unavailable)
        response = action(client, route, 'publisher', 'publish', 3, base='1', proposal='2', reply='已更正')
        assert response.status_code == 503
    with closing(connect(out / 'index.sqlite')) as db:
        assert db.execute('SELECT version FROM trial_releases').fetchone()[0] == 1
        assert db.execute("SELECT state FROM trial_corrections").fetchone()[0] == 'awaiting_release'
        assert db.execute('SELECT count(*) FROM notifications').fetchone()[0] == 0
    assert action(client, route, 'publisher', 'publish', 3, base='1', proposal='2',
                  reply='已更正').status_code == 303
    client.cookies.set('session', 'member')
    assert '已更正' in client.get(receipt).text


def test_versioned_database_refuses_legacy_startup(editions, monkeypatch):
    client, _ = editions
    monkeypatch.delenv('PROBLEM_TRIAL_RELEASE_SELECTION')
    import site_app.internal_archive as module
    legacy = importlib.reload(module).app
    with pytest.raises(RuntimeError, match='requires trial release mode'):
        with TestClient(legacy, base_url=str(client.base_url)):
            pass


def test_selected_trial_can_build_exact_staff_chosen_ids(tmp_path):
    index, editorial, scan, manifest = sample_inputs(tmp_path)
    with pytest.raises(ValueError, match='ineligible or missing'):
        select(index, editorial, scan, uids=['missing'])
    manifest.write_text(json.dumps(select(index, editorial, scan, uids=['b'])), encoding='utf-8')
    out = tmp_path / 'chosen'
    build(index, editorial, scan, manifest, out)
    with closing(connect(out / 'index.sqlite')) as db:
        assert [row[0] for row in db.execute('SELECT problem_uid FROM problems')] == ['b']


def test_trial_reader_from_registration_to_corrected_edition(editions, monkeypatch):
    client, _ = editions
    monkeypatch.delenv("PILOT_EMAIL_DOMAINS", raising=False)
    monkeypatch.setenv("PILOT_SMTP_HOST", "smtp.example.invalid")
    monkeypatch.setenv("PILOT_SMTP_FROM", "sender@example.invalid")
    monkeypatch.setenv("PILOT_SMTP_AUTHORIZATION", "synthetic-only")
    sent = {}
    monkeypatch.setattr(CampusMail, "send", lambda self, address, code: sent.update({address: code}))
    email = "trial-reader@example.net"
    account = {"email": email, "password": "synthetic-password-123"}
    assert client.post("/register", data={**account, "handle": "trial-reader", "nickname": "试读者"},
                       follow_redirects=False).status_code == 303
    assert client.post("/verify", data={"email": email, "token": sent[email]}).status_code == 200
    assert client.post("/login", data=account, follow_redirects=False).status_code == 303
    assert 'href="/problems/a"' in client.get("/problems").text
    assert 'href="/problems/a/correction?version=1"' in client.get("/problems/a").text
    form = client.get("/problems/a/correction?version=1")
    fields = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]+)"', form.text))
    assert fields["version"] == "1"
    response = client.post("/problems/a/correction", data={**fields, "location": "首段",
                           "body": "补全条件", "source": "合成例题"}, follow_redirects=False)
    assert response.status_code == 303
    receipt = response.headers["location"]
    queue = "/staff/problem-corrections/" + receipt.rsplit("/", 1)[-1]
    assert client.get(queue).status_code == 404
    reader = client.cookies.get("session")
    client.cookies.clear()
    assert action(client, queue, "reviewer", "take", 1).status_code == 303
    assert action(client, queue, "reviewer", "propose", 2, base="1", title="修订题",
                  markdown=MARKER + "\n## 陈述\n补入假设后的合成陈述。").status_code == 303
    assert action(client, queue, "reviewer", "approve", 3, base="1", proposal="2").status_code == 303
    assert action(client, queue, "publisher", "publish", 4, base="1", proposal="2",
                  reply="已核实并更正").status_code == 303
    client.cookies.set("session", reader)
    assert "已核实并更正" in client.get(receipt).text
    assert "补入假设后的合成陈述" in client.get("/problems/a").text
