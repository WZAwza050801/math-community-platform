"""Persistent expert queue and the admission boundary for the pinned campus snapshot."""
from site_app.trial_editions import content_digest

SCHEMA = """
CREATE TABLE IF NOT EXISTS expert_tasks(
 uid TEXT PRIMARY KEY, snapshot TEXT NOT NULL, owner TEXT, state TEXT NOT NULL DEFAULT 'open'
 CHECK(state IN ('open','editing','returned','review','ready','released')),
 revision INTEGER NOT NULL DEFAULT 1, draft INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS expert_drafts(
 uid TEXT REFERENCES expert_tasks(uid), number INTEGER NOT NULL, author TEXT NOT NULL,
 base INTEGER NOT NULL, title TEXT NOT NULL, markdown TEXT NOT NULL, source TEXT NOT NULL,
 digest TEXT NOT NULL, checked INTEGER NOT NULL, created TEXT NOT NULL, PRIMARY KEY(uid,number)
);
CREATE TRIGGER IF NOT EXISTS expert_draft_immutable BEFORE UPDATE ON expert_drafts
 BEGIN SELECT RAISE(ABORT,'Immutable expert draft'); END;
CREATE TABLE IF NOT EXISTS expert_votes(
 uid TEXT NOT NULL, number INTEGER NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL,
 PRIMARY KEY(uid,number,actor), FOREIGN KEY(uid,number) REFERENCES expert_drafts(uid,number)
);
CREATE TABLE IF NOT EXISTS expert_events(
 id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES expert_tasks(uid), actor TEXT NOT NULL,
 action TEXT NOT NULL, target TEXT, number INTEGER NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL,
 intent TEXT NOT NULL, payload TEXT NOT NULL, UNIQUE(actor,intent)
);
CREATE INDEX IF NOT EXISTS expert_events_by_uid ON expert_events(uid,id);
CREATE TABLE IF NOT EXISTS expert_admissions(
 uid TEXT PRIMARY KEY, number INTEGER NOT NULL, version INTEGER NOT NULL, publisher TEXT NOT NULL,
 created TEXT NOT NULL, FOREIGN KEY(uid,number) REFERENCES expert_drafts(uid,number),
 FOREIGN KEY(uid,version) REFERENCES trial_editions(uid,version)
);
CREATE TABLE IF NOT EXISTS expert_rollbacks(
 uid TEXT NOT NULL, version INTEGER NOT NULL, target INTEGER NOT NULL CHECK(target<version),
 actor TEXT NOT NULL, intent TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(uid,version), UNIQUE(actor,intent),
 FOREIGN KEY(uid,version) REFERENCES trial_release_events(uid,version),
 FOREIGN KEY(uid,target) REFERENCES trial_release_events(uid,version)
);
CREATE TABLE IF NOT EXISTS expert_schedule_events(
 id INTEGER PRIMARY KEY, uid TEXT NOT NULL REFERENCES expert_tasks(uid), cycle INTEGER NOT NULL REFERENCES expert_events(id),
 owner TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('deadline','clear_due','remind')),
 due TEXT, day TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS expert_schedule_task ON expert_schedule_events(uid,owner,id);
CREATE UNIQUE INDEX IF NOT EXISTS expert_reminder_day ON expert_schedule_events(uid,owner,day) WHERE action='remind';
"""


def initialize(db, index, snapshot):
    db.executescript(SCHEMA)
    db.executemany('INSERT INTO expert_tasks(uid,snapshot) VALUES(?,?) ON CONFLICT(uid) DO NOTHING',
                   ((uid, snapshot) for uid in index))
    if {row[0] for row in db.execute('SELECT uid FROM expert_tasks WHERE snapshot=?', (snapshot,))} != set(index):
        raise RuntimeError('Expert snapshot changed; explicitly reconcile old work before upgrading')


def admitted(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='expert_admissions' AND type='table'").fetchone():
        return set()
    return {r[0] for r in db.execute('SELECT uid FROM expert_admissions')}


def edition_sources(db, uid):
    """Attribute sources only to the admission and editions derived from it."""
    rows = db.execute("""WITH RECURSIVE lineage(v,source,version) AS (
        SELECT a.version,d.source,a.version FROM expert_admissions a
        JOIN expert_drafts d USING(uid,number) WHERE a.uid=?
        UNION
        SELECT e.version,l.source,l.version FROM trial_editions e
        LEFT JOIN expert_rollbacks b USING(uid,version)
        JOIN lineage l ON COALESCE(b.target,e.base_version)=l.v WHERE e.uid=?
    ) SELECT v,source,version FROM lineage""",(uid,uid))
    return {row['v']:row for row in rows}


def extensions(db, baseline, index, snapshot, *, verify=False):
    """Only a signed-off, exact, independently reviewed version may extend the original manifest."""
    extra = set()
    rows = db.execute("""SELECT a.uid,d.base,d.title,d.markdown,d.digest,p.statement,e.source_sha
        FROM expert_admissions a JOIN expert_tasks t ON t.uid=a.uid AND t.draft=a.number
        JOIN expert_drafts d ON d.uid=a.uid AND d.number=a.number
        JOIN trial_editions e ON e.uid=a.uid AND e.version=a.version
        JOIN problems p ON p.problem_uid=a.uid
        JOIN trial_approvals v ON v.uid=e.uid AND v.version=e.version AND v.content_sha=e.content_sha
        JOIN trial_release_events ev ON ev.uid=e.uid AND ev.version=e.version
        JOIN trial_releases r ON r.uid=a.uid AND r.review='reviewed'
        WHERE t.snapshot=? AND t.state='released' AND d.checked=1 AND d.author=t.owner
        AND d.author=e.created_by AND a.publisher=ev.actor AND d.author<>a.publisher
        AND d.digest=e.content_sha AND d.title=e.title AND d.markdown=e.markdown
        AND v.actor IN (SELECT actor FROM expert_votes WHERE uid=a.uid AND number=a.number)
        AND (SELECT COUNT(*) FROM expert_votes b WHERE b.uid=a.uid AND b.number=a.number
              AND b.actor NOT IN (d.author,a.publisher))=2""", (snapshot,))
    for uid, base, title, body, checksum, original, source in rows:
        if uid in baseline or uid not in index or index[uid]['kind'] not in ('added','candidate') or base:
            continue
        if verify:
            from site_app.problem_editorial_store import digest
            if content_digest(title, body) != checksum or body != original or digest(original) != source:
                raise ValueError('Inconsistent expert admission')
        extra.add(uid)
    return extra


def validated_extensions(db, baseline, path):
    from site_app import campus_audit_reading as audit
    expected = admitted(db) - baseline
    if not expected:
        return set()
    index = audit._load(path.with_name(audit.SNAPSHOT), baseline)
    extra = extensions(db, baseline, index, audit.SHA256, verify=True)
    if extra != expected:
        raise ValueError('Expert admission does not match the pinned catalog')
    return extra
