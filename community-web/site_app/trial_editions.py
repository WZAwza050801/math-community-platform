"""Versioned member editions of an explicitly selected, isolated trial corpus."""

from contextlib import closing
import hashlib
import json
from pathlib import Path

from site_app.db import normalize_query
from site_app.problem_editorial_store import digest, readonly


SCHEMA = """
CREATE TABLE trial_editions (
    uid TEXT NOT NULL REFERENCES problems(problem_uid), version INTEGER NOT NULL,
    base_version INTEGER, title TEXT NOT NULL, markdown TEXT NOT NULL,
    source_sha TEXT NOT NULL, content_sha TEXT NOT NULL, created_by TEXT, created_at TEXT NOT NULL,
    PRIMARY KEY(uid, version)
);
CREATE TRIGGER trial_editions_immutable BEFORE UPDATE ON trial_editions
BEGIN SELECT RAISE(ABORT, 'trial edition is immutable'); END;
CREATE TABLE trial_approvals (
    uid TEXT NOT NULL, version INTEGER NOT NULL, content_sha TEXT NOT NULL,
    actor TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(uid, version), FOREIGN KEY(uid, version) REFERENCES trial_editions(uid, version)
);
CREATE TABLE trial_releases (
    uid TEXT PRIMARY KEY, version INTEGER NOT NULL, review TEXT NOT NULL CHECK(review IN ('pending','reviewed')),
    FOREIGN KEY(uid, version) REFERENCES trial_editions(uid, version)
);
CREATE TABLE trial_release_events (
    uid TEXT NOT NULL, version INTEGER NOT NULL, actor TEXT, reason TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY(uid,version), FOREIGN KEY(uid, version) REFERENCES trial_editions(uid,version)
);
CREATE TABLE trial_release_config (id INTEGER PRIMARY KEY CHECK(id=1), selection_sha TEXT NOT NULL);
CREATE TABLE trial_corrections (
    id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(forum_user_id), uid TEXT NOT NULL,
    seen_version INTEGER NOT NULL, proposal_version INTEGER, published_version INTEGER,
    location TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('received','reviewing','awaiting_release','rejected','fixed','withdrawn')),
    reply TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 1, assignee TEXT,
    contact_id TEXT UNIQUE, created_at TEXT NOT NULL,
    FOREIGN KEY(uid, seen_version) REFERENCES trial_editions(uid,version),
    FOREIGN KEY(uid, proposal_version) REFERENCES trial_editions(uid,version),
    FOREIGN KEY(uid, published_version) REFERENCES trial_editions(uid,version)
);
CREATE INDEX trial_corrections_user ON trial_corrections(user_id, created_at, id);
CREATE INDEX trial_corrections_state ON trial_corrections(state, created_at, id);
CREATE TABLE trial_correction_events (
    id INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES trial_corrections(id), actor TEXT NOT NULL,
    action TEXT NOT NULL, from_state TEXT, to_state TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE trial_correction_intents (
    actor TEXT NOT NULL, intent TEXT NOT NULL, payload_sha TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES trial_corrections(id), PRIMARY KEY(actor,intent)
);
"""


def installed(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trial_release_config'").fetchone() is not None


def content_digest(title, markdown):
    return digest(json.dumps([title, markdown], ensure_ascii=False, separators=(',', ':')))


def roles_of(user):
    try:
        roles = json.loads(user['roles']) if user else None
    except (TypeError, ValueError):
        return ()
    return roles if isinstance(roles, list) else ()


def is_member(user):
    return bool(user and user['email_verified'] and not user['closed'])


def current(conn, uid):
    if not installed(conn):
        return None
    row = conn.execute('''SELECT e.*,r.review,p.statement FROM trial_releases r
        JOIN trial_editions e USING(uid,version) JOIN problems p ON p.problem_uid=e.uid
        LEFT JOIN trial_approvals a ON a.uid=e.uid AND a.version=e.version
        WHERE e.uid=? AND (r.review='pending' OR a.content_sha=e.content_sha)''', (uid,)).fetchone()
    if (row and row['source_sha'] == digest(row['statement'])
            and row['content_sha'] == content_digest(row['title'], row['markdown'])):
        return row
    return None


def reindex_edition(conn, uid, title, markdown, *, update_fts=True):
    key = f'problem:{uid}'
    aliases = ' '.join(row[0] for row in conn.execute(
        'SELECT alias FROM problem_aliases WHERE problem_uid=? ORDER BY alias', (uid,)))
    old = conn.execute('SELECT published_at FROM search_doc WHERE doc_key=?', (key,)).fetchone()
    assumptions = conn.execute('SELECT assumptions FROM problems WHERE problem_uid=?', (uid,)).fetchone()[0]
    body = normalize_query(' '.join((markdown, assumptions or '', aliases)))
    normalized = normalize_query(title)
    conn.execute('DELETE FROM search_doc WHERE doc_key=?', (key,))
    conn.execute('INSERT INTO search_doc VALUES (?,?,?,?,?,?,?)',
                 (key, 'problem', uid, title, normalized, body, old[0] if old else ''))
    if update_fts:
        conn.execute('DELETE FROM search_fts WHERE doc_key=?', (key,))
        conn.execute('INSERT INTO search_fts(doc_key,title,body) VALUES(?,?,?)', (key, normalized, body))


def _refresh_search_fts(conn):
    conn.execute('DELETE FROM search_fts')
    conn.execute('INSERT INTO search_fts(doc_key,title,body) SELECT doc_key,normalized_title,body FROM search_doc')


def initialize(conn, uids, selection_path, editorial_path, *, extra=()):
    """Install only on the already-validated, physically trimmed trial index."""
    from site_app.writes import _now

    raw = Path(selection_path).read_bytes()
    selection = json.loads(raw)
    if not isinstance(selection, dict) or set(selection) != set(uids):
        raise RuntimeError('Trial release selection must enumerate exactly the isolated candidate set')
    from site_app import campus_roles
    campus_roles.initialize(conn)
    selection_sha = hashlib.sha256(raw).hexdigest()
    if installed(conn):
        saved = conn.execute('SELECT selection_sha FROM trial_release_config WHERE id=1').fetchone()
        if not saved or saved[0] != selection_sha:
            raise RuntimeError('Trial release selection changed after initialization')
        expected = set(uids).union(extra)
        if {r[0] for r in conn.execute('SELECT uid FROM trial_releases')} != expected or any(
                current(conn, uid) is None for uid in expected):
            raise RuntimeError('Trial release pointers do not match the isolated candidate set')
        for row in conn.execute('SELECT r.uid,e.title,e.markdown FROM trial_releases r JOIN trial_editions e USING(uid,version)'):
            reindex_edition(conn, row['uid'], row['title'], row['markdown'], update_fts=False)
        _refresh_search_fts(conn)
        return

    # Include the schema and all seed rows in one transaction.
    conn.executescript('BEGIN IMMEDIATE;\n' + SCHEMA)
    with closing(readonly(Path(editorial_path))) as editorial:
        editorial.row_factory = conn.row_factory
        for uid, decision in selection.items():
            if not isinstance(decision, dict) or decision.get('mode') not in ('pending', 'reviewed'):
                raise RuntimeError('Specify pending or reviewed for every selected problem')
            mode, reason = decision['mode'], decision.get('reason')
            keys = {'mode', 'reason', 'version', 'content_sha256'}
            if (not isinstance(reason, str) or not reason.strip() or len(reason) > 4000
                    or set(decision) != (keys | {'reviewer'} if mode == 'reviewed' else keys)):
                raise RuntimeError('Every trial release requires its selection reason and review attribution if reviewed')
            reviewer = decision.get('reviewer')
            if mode == 'reviewed':
                user = conn.execute('SELECT * FROM users WHERE forum_user_id=?',
                                    (reviewer if isinstance(reviewer, str) else None,)).fetchone()
                if not is_member(user) or 'archive_editor' not in roles_of(user):
                    raise RuntimeError('Initial human review requires a named, authorized reviewer')
            draft = editorial.execute('SELECT * FROM editorial WHERE uid=?', (uid,)).fetchone()
            original = conn.execute('SELECT statement FROM problems WHERE problem_uid=?', (uid,)).fetchone()
            if not draft or not original or draft['source_hash'] != digest(original[0]):
                raise RuntimeError('Trial seed source no longer matches')
            version, title, markdown = draft['revision'], draft['title'], draft['markdown']
            checksum, now = content_digest(title, markdown), _now()
            if type(decision['version']) is not int or version != decision['version'] or checksum != decision['content_sha256']:
                raise RuntimeError('Trial selection must bind the exact version, title and Markdown')
            conn.execute('INSERT INTO trial_editions VALUES (?,?,NULL,?,?,?,?,?,?)',
                         (uid, version, title, markdown, draft['source_hash'], checksum, reviewer, now))
            if mode == 'reviewed':
                conn.execute('INSERT INTO trial_approvals VALUES(?,?,?,?,?,?)',
                             (uid, version, checksum, reviewer, reason, now))
            conn.execute('INSERT INTO trial_releases VALUES(?,?,?)', (uid, version, mode))
            conn.execute('INSERT INTO trial_release_events VALUES(?,?,?,?,?)', (uid, version, reviewer, reason, now))
            reindex_edition(conn, uid, title, markdown, update_fts=False)
    _refresh_search_fts(conn)
    conn.execute('INSERT INTO trial_release_config VALUES(1,?)', (selection_sha,))
