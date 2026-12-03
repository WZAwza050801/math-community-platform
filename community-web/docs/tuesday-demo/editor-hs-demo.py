"""Restartable HS frontend sample: fresh synthetic data, loopback only.

Run with community-web/.venv/Scripts/python.exe. Ctrl+C stops the sample and
removes its temporary database. Never points at an existing database.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import importlib.util
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile

WEB = Path(__file__).resolve().parents[2]
HOST = '127.0.0.7'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18973)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('port must be between 1024 and 65535')
    for name in list(os.environ):
        if name.startswith(('PILOT_', 'PROBLEM_', 'EDITORIAL_', 'PUBLIC_RESEARCH_',
                            'PUBLIC_CATALOG_', 'RESEARCH_')):
            os.environ.pop(name, None)
    sys.dont_write_bytecode = True
    origin = f'http://{HOST}:{args.port}'
    with tempfile.TemporaryDirectory(prefix='editor-hs-demo-') as directory:
        db_path = Path(directory) / 'synthetic.sqlite'
        os.environ.update(SITE_ENV='test', DEMO_FIXTURES='0', COMMUNITY_DB=str(db_path),
                          SESSION_SECRET=secrets.token_urlsafe(40), PUBLIC_ORIGIN=origin)
        sys.path.insert(0, str(WEB))
        from fastapi.responses import HTMLResponse, RedirectResponse
        import uvicorn
        from site_app.config import Settings
        from site_app.db import init_db
        from site_app.main import create_app

        # Reuse the acceptance fixture rather than seed any existing demo DB.
        spec = importlib.util.spec_from_file_location(
            'hs_mixed_fixture', Path(__file__).with_name('editor-hs-mixed-run.py'))
        fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture)
        init_db(db_path)
        token = secrets.token_urlsafe(40)
        fixture.seed(db_path, token)
        app = create_app(Settings('test', db_path, False, secrets.token_urlsafe(40), origin))

        @app.get('/hs-demo', response_class=HTMLResponse)
        def sample_home():
            return HTMLResponse('''<!doctype html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HS 写作样品 · 数学社区</title><link rel="stylesheet" href="/static/site.css">
<link rel="stylesheet" href="/static/editor-workspace.css?v=l184-hs1"></head>
<body><main class="editor-page"><h1>数学社区 · 写作样品</h1>
<p>本机合成数据 · HS 当前工作区 · 2026-12-01</p>
<p>本入口使用独立临时数据库。请在启动窗口按 Ctrl+C 正常停止，帖子、附件和登录会话随临时库清理；
强行结束进程可能留下临时文件。浏览器中的本机草稿可能保留，重新启动后请核对或删除旧草稿。</p>
<p><a href="/hs-demo/start">以合成作者进入编辑器</a></p>
<p>建议演示：输入中文 → 选区格式 → 插入公式和表情 → 添加合成附件 →
整篇预览 → 返回编辑 → 刷新恢复 → 提交主题 → 普通回复或引用回复。</p>
<p>这次样品未加载活动 v6、暂停的 v7 或研究库。真实身份、正式 HTTPS、
实体微信设备、A0 完整授权及 W7 安全回退仍待验。</p></main></body></html>''', headers={'Cache-Control': 'no-store'})

        @app.get('/hs-demo/start')
        def sample_start():
            # Only this isolated loopback sample provides password-free entry.
            from contextlib import closing
            import sqlite3
            expiry = (datetime.now(timezone.utc) + timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
            with closing(sqlite3.connect(db_path)) as db, db:
                db.execute('UPDATE sessions SET expires_at=? WHERE token=?', (expiry, token))
            response = RedirectResponse('/communities/hs-synthetic/compose', status_code=303)
            response.set_cookie('session', token, httponly=True, samesite='lax', max_age=43200)
            response.headers['Cache-Control'] = 'no-store'
            return response

        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((HOST, args.port))
            listener.listen(128)
            print(f'HS frontend sample: {origin}/hs-demo', flush=True)
            print('Synthetic temporary data only. Ctrl+C stops and removes this database.', flush=True)
            config = uvicorn.Config(app, host=HOST, port=args.port, log_level='warning',
                                    access_log=False, proxy_headers=False, ws='none')
            uvicorn.Server(config).run(sockets=[listener])
        finally:
            listener.close()
    print('HS sample stopped; temporary database removed.', flush=True)


if __name__ == '__main__':
    main()
