"""Private corrections for immutable reading snapshots. Never promote a draft into the catalog here."""
from site_app.errors import ApiError
from site_app.trial_editions import current
from site_app.writes import _now, _notify


def initialize(db):
    # A reading UID need not have a trial_edition. Keep the original release FKs intact.
    db.execute("""CREATE TABLE IF NOT EXISTS reading_corrections (
        id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(forum_user_id), uid TEXT NOT NULL,
        snapshot TEXT NOT NULL, draft_title TEXT NOT NULL, location TEXT NOT NULL, body TEXT NOT NULL,
        source TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
            ('received','reviewing','accepted','rejected','fixed','withdrawn')),
        revision INTEGER NOT NULL DEFAULT 1, reply TEXT NOT NULL DEFAULT '',
        published_version INTEGER, created_at TEXT NOT NULL,
        FOREIGN KEY(uid,published_version) REFERENCES trial_editions(uid,version))""")
    db.execute("""CREATE INDEX IF NOT EXISTS reading_corrections_owner
                  ON reading_corrections(user_id,created_at,id)""")
    db.execute("""CREATE INDEX IF NOT EXISTS reading_corrections_problem
                  ON reading_corrections(uid,state)""")
    db.execute("""CREATE TABLE IF NOT EXISTS reading_correction_events (
        id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES reading_corrections(id),
        actor TEXT NOT NULL, action TEXT NOT NULL, reason TEXT NOT NULL,
        intent TEXT NOT NULL, payload_sha TEXT NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(actor,intent))""")
    db.execute("""CREATE VIEW IF NOT EXISTS campus_corrections AS
        SELECT id,user_id,uid,seen_version,proposal_version,published_version,location,body,source,
               state,reply,revision,created_at,NULL AS snapshot,NULL AS draft_title
        FROM trial_corrections
        UNION ALL
        SELECT id,user_id,uid,NULL,NULL,published_version,location,body,source,
               state,reply,revision,created_at,snapshot,draft_title
        FROM reading_corrections""")


def record(db, case_id, actor, action, reason, intent, payload):
    db.execute("""INSERT INTO reading_correction_events
        (case_id,actor,action,reason,intent,payload_sha,created_at) VALUES (?,?,?,?,?,?,?)""",
        (case_id, actor, action, reason, intent, payload, _now()))


def review(db, request, case, actor, action, form, intent, payload):
    from site_app.trial_corrections import _conflict, _number, _text
    state = case['state']
    if state in ('received', 'reviewing') and action in ('take', 'accept', 'reject'):
        if action == 'take' and state != 'received':
            _conflict()
        target = {'take':'reviewing', 'accept':'accepted', 'reject':'rejected'}[action]
    elif state == 'accepted' and action == 'confirm':
        target = 'fixed'
    else:
        _conflict()
    reason = _text(form, 'reason', 4000)
    reply = _text(form, 'reply', 4000) if action != 'take' else ''
    version = None
    if action == 'accept':
        if case['snapshot'] != getattr(request.app.state, 'expert_snapshot', None) or not db.execute(
                'SELECT 1 FROM expert_tasks WHERE uid=? AND snapshot=?', (case['uid'], case['snapshot'])).fetchone():
            raise ApiError(409, 'snapshot_changed', '试读版本已更新，请重新核对。')
    if action == 'confirm':
        edition = current(db, case['uid'])
        if not edition or edition['review'] != 'reviewed' or edition['version'] != _number(form.get('base')):
            _conflict()
        version = edition['version']
    db.execute("""UPDATE reading_corrections SET state=?,reply=?,revision=revision+1,published_version=?
                  WHERE id=?""", (target,reply,version,case['id']))
    record(db, case['id'], actor, action, reason, intent, payload)
    if reply and case['user_id']:
        _notify(db, case['user_id'], '你提交的试读稿纠错有处理结果，请在「我的题卡纠错」查看。', None, None,
                event_key=f"trial-correction:{case['id']}:{target}")
