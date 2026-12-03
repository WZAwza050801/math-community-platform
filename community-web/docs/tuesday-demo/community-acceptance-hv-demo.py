"""HV local browser acceptance: synthetic identities and fresh temporary data only."""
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
HOST, PORT = '127.0.0.8', 18974
ORIGIN = f'http://{HOST}:{PORT}'
PEOPLE = {'author': 'HV虚拟作者', 'reader': 'HV虚拟读者甲',
          'reviewer': 'HV虚拟读者乙', 'staff': 'HV虚拟站务'}


def main():
    for name in list(os.environ):
        if name.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_', 'PUBLIC_RESEARCH_',
                            'PUBLIC_CATALOG_', 'RESEARCH_')):
            os.environ.pop(name, None)
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix='community-acceptance-hv-') as directory:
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
                           (f'hv-{key}', f'hv-{key}', f'hv-{key}@example.invalid',
                            'disabled-no-password-login', nickname, roles))
            db.execute("INSERT INTO communities (id,slug,group_name,name,description,forum_category_id,visibility,topic_premod,reply_premod) VALUES ('hv','hv-synthetic','HV','HV社区功能验收','仅用于虚拟账户及数学编辑器验收',774,'public',0,0)")
        app = create_app(Settings('test', db_path, False, secrets.token_urlsafe(40), ORIGIN))

        @app.get('/hv-demo', response_class=HTMLResponse)
        def home():
            identities = ''.join(f'<li><a href="/hv-demo/as/{key}">{html.escape(name)}</a></li>' for key, name in PEOPLE.items())
            return HTMLResponse(f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>HV 虚拟账户社区验收</title>
<link rel="stylesheet" href="/static/site.css"></head><body><main><h1>HV 虚拟账户社区验收</h1>
<p>仅本机合成数据。身份入口只用于此隔离样品，无密码；切换身份后从专题进入真实发帖、回复和治理表单。</p>
<ul>{identities}</ul><p><a href="/communities/hv-synthetic">查看验收专题</a></p>
<p><a href="/staff/moderation">站务举报处理</a> · <a href="/account/reports">我的举报</a> · <a href="/account/notifications">通知</a></p>
<p>Ctrl+C 正常停止会清理临时数据库及其附件。此入口不部署、不连接真实账号或研究库。</p></main></body></html>''', headers={'Cache-Control': 'no-store'})

        @app.get('/hv-demo/as/{identity}')
        def switch(identity: str):
            if identity not in PEOPLE:
                raise HTTPException(status_code=404)
            token = secrets.token_urlsafe(40)
            expiry = (datetime.now(timezone.utc) + timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
            with closing(sqlite3.connect(db_path)) as db, db:
                db.execute('INSERT INTO sessions (token,forum_user_id,generation,csrf,expires_at) VALUES (?,?,1,?,?)',
                           (token, f'hv-{identity}', secrets.token_urlsafe(32), expiry))
            response = RedirectResponse('/communities/hv-synthetic', status_code=303)
            response.set_cookie('session', token, httponly=True, samesite='lax', max_age=43200)
            response.headers['Cache-Control'] = 'no-store'
            return response

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((HOST, PORT))
            listener.listen(128)
            print(f'HV synthetic acceptance: {ORIGIN}/hv-demo', flush=True)
            print('Fresh temporary synthetic data. Ctrl+C stops and removes the database.', flush=True)
            uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level='warning',
                                         access_log=False, proxy_headers=False, ws='none')).run(sockets=[listener])
        finally:
            listener.close()


if __name__ == '__main__':
    main()
