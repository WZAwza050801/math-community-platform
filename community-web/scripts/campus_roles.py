"""Local operator tool for a verified campus account. Dry run unless --apply is set."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

ROLES = ('staff', 'news_editor', 'archive_editor', 'archive_publisher')


def change(db, handle, action, roles, apply=False):
    if action not in ('grant','revoke') or not roles or not set(roles).issubset(ROLES):
        raise ValueError('无效操作或角色。')
    with db:
        db.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
        db.execute('SELECT uid FROM trial_releases LIMIT 0')
        row = db.execute('SELECT forum_user_id, roles FROM users WHERE handle=? COLLATE BINARY '
                         'AND email_verified=1 AND closed=0', (handle,)).fetchone()
        if row is None:
            raise ValueError('没有找到该用户名对应的有效已验证账号。')
        uid, raw = row
        before = json.loads(raw)
        if not isinstance(before, list) or not all(isinstance(r, str) for r in before):
            raise ValueError('原角色配置异常。')
        after = sorted(set(before).union(roles) if action=='grant' else set(before).difference(roles))
        if apply and set(before)!=set(after):
            db.execute('UPDATE users SET roles=? WHERE forum_user_id=?',(json.dumps(after), uid))
            db.execute('DELETE FROM sessions WHERE forum_user_id=?',(uid,))
        return dict(handle=handle, before=before, after=after, applied=apply)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('handle')
    parser.add_argument('action',choices=('grant','revoke'))
    parser.add_argument('roles',nargs='+',choices=ROLES)
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    path = args.database.resolve(strict=True)
    mode = 'rw' if args.apply else 'ro'
    with closing(sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        print(json.dumps(change(db,args.handle,args.action,args.roles,args.apply),ensure_ascii=False))


if __name__=='__main__':
    main()
