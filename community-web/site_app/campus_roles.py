"""Shared persistence for the campus operator CLI and the role-management UI."""
import json


MANAGER = 'role_admin'
MANAGED = {'staff':'站务', 'archive_editor':'审校员', 'archive_publisher':'发布员'}
LABELS = {**MANAGED, MANAGER:'权限管理员', 'news_editor':'新闻编辑', 'member':'成员'}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS campus_role_changes (
        id INTEGER PRIMARY KEY, actor TEXT, target TEXT NOT NULL,
        granted TEXT NOT NULL, revoked TEXT NOT NULL, reason TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS campus_role_changes_target
                  ON campus_role_changes(target,id)""")


def parse(raw):
    roles = json.loads(raw)
    if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
        raise ValueError('原角色配置异常。')
    return set(roles)


def save(db, target, before, after, *, actor, reason):
    """Caller holds the IMMEDIATE transaction and has authorized the exact role delta."""
    if before == after:
        return None
    db.execute("UPDATE users SET roles=? WHERE forum_user_id=?", (json.dumps(sorted(after)),target))
    db.execute("DELETE FROM sessions WHERE forum_user_id=?", (target,))
    return db.execute("""INSERT INTO campus_role_changes(actor,target,granted,revoked,reason)
        VALUES(?,?,?,?,?)""", (actor,target,json.dumps(sorted(after-before)),
                                json.dumps(sorted(before-after)),reason)).lastrowid
