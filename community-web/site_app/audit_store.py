"""Campus operation metadata. All inserts participate in the business transaction."""


def initialize(db):
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    db.execute("""CREATE TABLE IF NOT EXISTS campus_audit_log (
        id INTEGER PRIMARY KEY, occurred_at TEXT NOT NULL, actor TEXT,
        role TEXT NOT NULL, area TEXT NOT NULL, action TEXT NOT NULL,
        object_id TEXT NOT NULL, related TEXT, version INTEGER,
        granted TEXT, revoked TEXT, source_key TEXT, historical INTEGER NOT NULL DEFAULT 0,
        UNIQUE(area,source_key)
    )""")
    for name, prefix in (('time',''), ('actor','actor,'), ('role','role,'), ('area','area,')):
        db.execute(f"""CREATE INDEX IF NOT EXISTS campus_audit_{name}
                       ON campus_audit_log({prefix}occurred_at,id)""")
    for op in ('UPDATE', 'DELETE'):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS campus_audit_no_{op.lower()}
            BEFORE {op} ON campus_audit_log BEGIN
            SELECT RAISE(ABORT,'campus audit is append-only'); END""")

    # All expressions below are fixed schema identifiers / SQL, never request data.
    # The same projection runs once for imported history and in triggers for live writes.
    def capture(table, area, action, obj, *, actor='r.actor_id', stamp='r.created_at',
                role="'staff'", key='r.id', related='NULL', version='NULL', condition='1',
                events=('INSERT',), changes='NULL,NULL'):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?",
                      ('campus_log_'+area+'_0',)).fetchone():
            return
        columns = """INSERT INTO campus_audit_log
            (area,source_key,occurred_at,actor,role,action,object_id,related,version,granted,revoked,historical)"""
        values = f"'{area}',{key},strftime('%Y-%m-%dT%H:%M:%SZ',{stamp}),{actor},{role},{action},{obj},{related},{version},{changes}"
        valid = f"({condition}) AND strftime('%s',{stamp}) IS NOT NULL"
        if area != 'roles':
            valid += f" AND {actor} IS NOT NULL"
        db.execute(f"""{columns} SELECT {values},1 FROM {table} r WHERE {valid}
                       ON CONFLICT(area,source_key) DO NOTHING""")
        for i, event in enumerate(events):
            db.execute(f"""CREATE TRIGGER campus_log_{area}_{i} AFTER {event} ON {table}
                WHEN {valid.replace('r.', 'NEW.')} BEGIN
                {columns} VALUES ({values.replace('r.', 'NEW.')},0); END""")

    capture('campus_role_changes', 'roles', "'change'", 'r.target', actor='r.actor',
            role="'role_admin'", changes='r.granted,r.revoked')
    capture('trial_correction_events', 'correction', 'r.action', 'r.case_id', actor='r.actor',
            condition="r.action IN ('transfer','take','propose','approve','reject','publish')",
            role="""CASE r.action WHEN 'transfer' THEN 'staff' WHEN 'publish' THEN 'archive_publisher'
                   ELSE 'archive_editor' END""",
            related='(SELECT uid FROM trial_corrections WHERE id=r.case_id)')
    capture('reading_correction_events', 'reading', 'r.action', 'r.case_id', actor='r.actor',
            role="'archive_editor'", condition="r.action IN ('take','accept','reject','confirm')",
            related='(SELECT uid FROM reading_corrections WHERE id=r.case_id)')
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='expert_events'").fetchone():
        capture('expert_events', 'expert', 'r.action', 'r.uid', actor='r.actor', stamp='r.created',
                related='r.target', version='r.number',
                role="""CASE WHEN r.action IN ('assign','publish') THEN 'archive_publisher'
                        WHEN r.action='return' THEN 'shared' ELSE 'archive_editor' END""")
    capture('archive_editor_topic_links', 'link', "'add'", 'r.problem_uid',
            role="'archive_editor'", key="r.problem_uid||':'||r.topic_id", related='r.topic_id')
    capture('archive_topic_link_changes', 'link_change', 'r.action', 'r.problem_uid',
            role="'archive_editor'", related='r.topic_id', version='r.version')
    capture('contact_handling', 'handling', "'start'", 'r.case_id', key='r.case_id',
            actor='r.started_by', stamp='r.started_at')
    capture('contact_cases', 'feedback', """CASE r.state WHEN 'closed' THEN 'close'
            WHEN 'replied' THEN 'reply' ELSE 'mail' END""", 'r.id',
            actor='r.replied_by', stamp='r.replied_at', events=('UPDATE OF replied_by',))
    capture('topic_moderation_actions', 'topic', 'r.action', 'r.topic_id', version='r.version_after')
    capture('floor_moderation_actions', 'floor', 'r.action', 'r.topic_id', related='r.post_number',
            version='r.post_version_after')
    # A resubmitted reply reuses the same review row. Retain every distinct version.
    capture('reply_review_actions', 'reply', "coalesce(r.action,'legacy')", 'r.topic_id', related='r.post_number',
            version='r.post_version_after', key="r.id||':'||r.post_version_after",
            events=('INSERT', 'UPDATE OF post_version_after'))
    capture('post_corrections', 'post', 'r.state', 'r.id', related='r.post_id', actor='r.reviewer_id',
            stamp='r.reviewed_at', events=('UPDATE OF reviewer_id',))
    capture('decisions', 'report', 'r.action', 'r.report_id', related='r.id')
    capture('appeals', 'appeal', 'r.outcome', 'r.id', actor='r.reviewer_id', related='r.decision_id',
            stamp='r.reviewed_at', events=('UPDATE OF reviewer_id',))
    capture('dm_reports', 'message', "'close'", 'r.id', actor='r.handled_by',
            stamp='r.handled_at', events=('UPDATE OF handled_by',))


def record(db, actor, area, action, object_id, *, role='staff', related=None, version=None):
    """For operations without a timestamped event table. Shared routes also run outside campus."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campus_audit_log'").fetchone():
        db.execute("""INSERT INTO campus_audit_log
            (occurred_at,actor,role,area,action,object_id,related,version)
            VALUES(strftime('%Y-%m-%dT%H:%M:%SZ','now'),?,?,?,?,?,?,?)""",
            (actor,role,area,action,object_id,related,version))
