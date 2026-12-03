"""HW local math editor acceptance, with a fresh synthetic database."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import html
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import sys
import tempfile

WEB = Path(__file__).resolve().parents[2]
HOST, PORT = '127.0.0.9', 18975
ORIGIN = f'http://{HOST}:{PORT}'
PEOPLE = {'author': 'HW虚拟作者', 'reader': 'HW虚拟读者', 'staff': 'HW虚拟站务'}


def main():
    for name in list(os.environ):
        if name.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_', 'PUBLIC_RESEARCH_',
                            'PUBLIC_CATALOG_', 'RESEARCH_')):
            os.environ.pop(name, None)
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix='editor-hw-') as directory:
        db_path = Path(directory) / 'synthetic.sqlite'
        os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(db_path),
                          SESSION_SECRET=secrets.token_urlsafe(40), PUBLIC_ORIGIN=ORIGIN)
        sys.path.insert(0, str(WEB))
        from fastapi import HTTPException
        from fastapi.responses import HTMLResponse, RedirectResponse
        import uvicorn
        from site_app.config import Settings
        from site_app.db import init_db
        from site_app.main import create_app
        init_db(db_path)
        with closing(sqlite3.connect(db_path)) as db, db:
            for key, nickname in PEOPLE.items():
                roles = '["member","staff"]' if key == 'staff' else '["member"]'
                db.execute('INSERT INTO users (forum_user_id,handle,email,password_hash,nickname,campus_eligible,email_verified,roles) VALUES (?,?,?,?,?,1,1,?)',
                           (f'hw-{key}', f'hw-{key}', f'hw-{key}@example.invalid',
                            'disabled-no-password-login', nickname, roles))
            db.execute("INSERT INTO communities (id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod) VALUES ('hw','hw-synthetic','HW','HW数学编辑验收','仅用于隔离合成编辑与交互验收',775,'public',0,0)")
        app = create_app(Settings('test', db_path, False, secrets.token_urlsafe(40), ORIGIN))

        @app.get('/hw-demo', response_class=HTMLResponse)
        def home():
            identities = ''.join(f'<li><a href="/hw-demo/as/{key}">{html.escape(name)}</a></li>' for key, name in PEOPLE.items())
            return HTMLResponse(f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>HW数学编辑验收</title>
<link rel="stylesheet" href="/static/site.css"></head><body><main><h1>HW数学编辑验收</h1>
<p>仅本机合成数据，使用真实编辑、预览、发表和通知控件。正常停止会清理临时库。</p>
<ul>{identities}</ul><p><a href="/communities/hw-synthetic">查看验收专题</a> · <a href="/account/notifications">通知</a></p>
</main></body></html>''', headers={'Cache-Control': 'no-store'})

        @app.get('/hw-demo/as/{identity}')
        def switch(identity: str):
            if identity not in PEOPLE:
                raise HTTPException(status_code=404)
            token = secrets.token_urlsafe(40)
            expiry = (datetime.now(timezone.utc) + timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
            with closing(sqlite3.connect(db_path)) as db, db:
                db.execute('INSERT INTO sessions (token,forum_user_id,generation,csrf,expires_at) VALUES (?,?,1,?,?)',
                           (token, f'hw-{identity}', secrets.token_urlsafe(32), expiry))
            response = RedirectResponse('/communities/hw-synthetic', status_code=303)
            response.set_cookie('session', token, httponly=True, samesite='lax', max_age=43200)
            response.headers['Cache-Control'] = 'no-store'
            return response

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind((HOST, PORT))
            listener.listen(128)
            print(f'HW synthetic acceptance: {ORIGIN}/hw-demo', flush=True)
            uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level='warning',
                                         access_log=False, proxy_headers=False, ws='none')).run(sockets=[listener])


if __name__ == '__main__':
    main()
