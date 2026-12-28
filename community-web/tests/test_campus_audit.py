"""Only synthetic accounts in disposable trial databases."""
from contextlib import closing
import sqlite3

import pytest

from site_app import audit_store
from site_app.db import connect
from test_campus_feedback import login, submit as feedback
from test_campus_users import admins, fields, send, view
from test_expert_review import desk, post, ready
from test_trial_catalog_reading import reading
from test_trial_corrections import editions, action, submit, MARKER

ROOT = '/staff/audit'


def test_access_requires_live_role_admin(editions):
    c,folder = editions
    view(c,'unknown',ROOT,303)
    for who in ('staff','member','publisher','reviewer'):
        view(c,who,ROOT,404)
        assert ROOT not in view(c,who,'/problems/a')
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE handle='member'""")
        db.commit()
        assert '暂无符合条件' in view(c,'member',ROOT)
        assert 'actor=id%3Amember' in view(c,'member','/staff/users/member')
        db.execute("UPDATE users SET roles='[]' WHERE handle='member'")
    view(c,'member',ROOT,404)
    view(c,'member','/api/v1/trial-staff-access?role=role_admin',404)


def test_grants_cli_redaction_and_filters(admins):
    c,path = admins
    assert ROOT in view(c,'staff','/staff/workbench')
    data = dict(fields(c),staff='1',archive_publisher='1')
    send(c,data)
    send(c,data,status=409)
    html = view(c,'peer',ROOT+'?role=role_admin&event=roles.change&actor=%40STAFF&target=member')
    assert '共 1 条' in html and '授予　' in html and '@member' in html and '@staff' in html
    assert '本周审校排班' not in html and 'member@example.invalid' not in html
    assert '服务器本地操作' in view(c,'peer',ROOT)
    assert '共 0 条' in view(c,'peer',ROOT+'?actor=id%3Amember')
    assert '共 0 条' in view(c,'peer',ROOT+'?actor=%27+OR+1%3D1')
    for query in ('role=member','event=roles.fake','start=2026-02-30','end=2026-01-01&start=2026-01-02',
                  'target='+'a'*129,'actor=x%0Aab'):
        view(c,'peer',ROOT+'?'+query,422)
    with closing(connect(path)) as db,db:
        db.execute("UPDATE users SET closed=1,roles='[]' WHERE handle='staff'")
    html = view(c,'peer',ROOT+'?actor=id%3Astaff')
    assert '已注销账号' in html and '共 1 条' in html and '@staff' not in html


def test_correction_distinct_roles_success_only(admins):
    c,path = admins
    case = submit(c).split('/')[-1]
    url = '/staff/problem-corrections/'+case
    assert action(c,url,'staff','take',1).status_code==404
    assert action(c,url,'reviewer','propose',1,base='1',title='保密草稿',
                  markdown=MARKER+'\n## 陈述\n补入假设后的合成陈述。').status_code==303
    assert action(c,url,'reviewer','approve',2,base='1',proposal='2').status_code==303
    for _ in range(2):
        assert action(c,url,'publisher','publish',3,base='1',proposal='2',reply='只给当事人').status_code==303
    c.cookies.clear()
    result = view(c,'staff',ROOT+'?role=archive_publisher&target='+case)
    assert '共 1 条' in result and '题目纠错 · 发布修订' in result and '@publisher' in result
    assert '共 2 条' in view(c,'staff',ROOT+'?role=archive_editor&target=a')
    assert '共 0 条' in view(c,'staff',ROOT+'?role=staff')
    with closing(connect(path)) as db:
        rows = db.execute("SELECT * FROM campus_audit_log WHERE area='correction' ORDER BY id").fetchall()
        assert [r['action'] for r in rows]==['propose','approve','publish']
        assert all(r['related']=='a' for r in rows)
        for secret in ('保密草稿','只给当事人','内部说明','私下纠错内容'):
            assert secret not in result+str([tuple(r) for r in rows])


def test_feedback_keeps_metadata_and_rolls_back(admins):
    c,path = admins
    login(c,'member')
    receipt,_=feedback(c,body='反馈正文不能出现在审计页')
    case = receipt.split('/')[-1]
    login(c,'staff')
    for step,params in [('start',{}),('reply',{'reply':'不能披露的回复'})]:
        assert c.post('/staff/contact/'+case+'/'+step,data=dict(params,csrf='staff'),
                      follow_redirects=False).status_code==303
    c.cookies.clear()
    with closing(connect(path)) as db,db:
        db.execute('BEGIN')
        audit_store.record(db,'staff','tag','create','discarded')
        db.rollback()
        db.execute("DELETE FROM contact_cases WHERE id=?",(case,))
        for query in ('DELETE FROM campus_audit_log',"UPDATE campus_audit_log SET role='x'"):
            with pytest.raises(sqlite3.IntegrityError,match='append-only'):
                db.execute(query)
    html = view(c,'peer',ROOT+'?role=staff')
    assert '共 2 条' in html and case in html and '反馈 · 站内回复' in html
    assert '反馈正文不能出现在审计页' not in html and '不能披露的回复' not in html


def test_history_idempotent_local_dates_and_paging(admins):
    c,path = admins
    with closing(connect(path)) as db,db:
        # Simulate installation over a populated directory with no operation history table.
        db.execute('DROP TRIGGER campus_log_roles_0')
        db.execute("""INSERT INTO campus_role_changes(actor,target,granted,revoked,reason,created_at)
            VALUES('staff','member','["staff"]','[]','private-import','2026-04-30T16:00:00Z')""")
        audit_store.initialize(db)
        audit_store.initialize(db)
        for i in range(25):
            db.execute("""INSERT INTO campus_role_changes(actor,target,granted,revoked,reason,created_at)
                VALUES('staff','member','[]','["staff"]','private','2026-05-01T15:59:59Z')""")
        db.execute("""INSERT INTO campus_role_changes(actor,target,granted,revoked,reason,created_at)
            VALUES('staff','member','[]','["staff"]','private','2026-05-01T16:00:00Z')""")
    query = ROOT+'?actor=staff&target=member&start=2026-05-01&end=2026-05-01'
    html = view(c,'peer',query)
    assert '共 26 条' in html and 'page=2' in html and 'target=member' in html
    assert html.count('2026-05-01 23:59:59')==25
    html = view(c,'peer',query+'&page=2')
    assert html.count('历史回填')==1 and '2026-05-01 00:00:00' in html and 'private-import' not in html


def test_legacy_reply_review_and_repeated_decisions(admins):
    c,path = admins
    with closing(connect(path)) as db,db:
        db.execute('DROP TRIGGER campus_log_reply_0')
        db.execute('DROP TRIGGER campus_log_reply_1')
        db.execute("""INSERT INTO reply_review_actions
            (topic_id,post_number,post_id,actor_id,subject_user_id,reason,
             post_version_before,post_version_after,intent_id,created_at)
            VALUES(1,2,3,'staff','member','private review',1,2,'old','2026-05-01T00:00:00Z')""")
        audit_store.initialize(db)
        for version, outcome in ((4,'return'),(6,'approve')):
            db.execute("""UPDATE reply_review_actions SET action=?,post_version_before=?,post_version_after=?,
                          intent_id=?,created_at=? WHERE post_id=3""",
                       (outcome,version-1,version,outcome,f'2026-05-0{version}T00:00:00Z'))
    html=view(c,'peer',ROOT+'?actor=staff')
    assert '共 3 条' in html and '回复审核 · 结果未留存' in html and 'private review' not in html
    assert html.index('回复审核 · 通过</strong>') < html.index('回复审核 · 退回</strong>')


def test_expert_release_includes_votes_and_no_draft(desk):
    c,folder = desk
    ready(c)
    post(c,'pub','added-id','publish',5)
    with closing(connect(folder/'index.sqlite')) as db,db:
        db.execute("""UPDATE users SET roles='["role_admin"]' WHERE handle='other'""")
    html = view(c,'other',ROOT+'?target=added-id')
    assert '共 5 条' in html and '专家审校 · 批准入库' in html and '@pub' in html
    assert '核对原文第 2 页' not in html and '人工核验正文' not in html
    assert '共 2 条' in view(c,'other',ROOT+'?event=expert.agree')


def test_legacy_staff_writes_and_retries(admins):
    from site_app.writes import _create_site_notice, _change_site_notice

    c,path = admins
    with closing(connect(path)) as db,db:
        actor = db.execute("SELECT * FROM users WHERE handle='staff'").fetchone()
        create = dict(title='公告测试',body='公告编辑的未公开内容',intentId='audit-notice-create')
        notice = _create_site_notice(db,actor,create)
        assert notice==_create_site_notice(db,actor,create)
        for index,kind in enumerate(('publish','withdraw'),1):
            payload = dict(action=kind,expectedVersion=index,intentId='audit-notice-'+kind)
            for _ in range(2):
                _change_site_notice(db,actor,notice['noticeId'],payload)
    login(c,'staff')
    assert c.post('/staff/taxonomy/terms', data=dict(csrf='staff',slug='new-math',name='新数学标签'),
                  follow_redirects=False).status_code==303
    c.cookies.clear()
    html = view(c,'peer',ROOT+'?role=staff')
    assert '共 4 条' in html and 'new-math' in html and '公告编辑的未公开内容' not in html
    assert '公告 · 发布' in html and '公告 · 撤下' in html
