"""Private staging entry point and request logs without user identifiers or URL parameters."""

from contextlib import asynccontextmanager, closing
import json
import logging
import sqlite3
import time

from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders

from site_app.config import Settings
from site_app.main import create_app

settings = Settings.from_env()
if settings.env != "staging" or settings.demo_fixtures:
    raise RuntimeError("Staging service must start with SITE_ENV=staging and DEMO_FIXTURES=0")
if settings.session_secret == "dev-only-secret" or len(settings.session_secret) < 32:
    raise RuntimeError("Staging service requires its own SESSION_SECRET")
if not settings.db_path.is_absolute() or not settings.db_path.parent.is_dir():
    raise RuntimeError("Staging service requires a dedicated database directory")

app = create_app(settings)
log = logging.getLogger("uvicorn.error")
use_https = settings.public_origin.startswith("https://")
site_lifespan = app.router.lifespan_context


@asynccontextmanager
async def staging_lifespan(application):
    with closing(sqlite3.connect(settings.db_path, timeout=5)) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise RuntimeError("Staging requires SQLite WAL")
    async with site_lifespan(application):
        yield


app.router.lifespan_context = staging_lifespan


@app.get("/health/ready", include_in_schema=False)
def readiness():
    try:
        with closing(sqlite3.connect(settings.db_path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.execute("SELECT 1 FROM problems LIMIT 1").fetchone()
            db.execute("SELECT 1 FROM posts LIMIT 1").fetchone()
    except sqlite3.Error:
        return JSONResponse({"status": "unavailable"}, status_code=503,
                            headers={"Cache-Control": "no-store"})
    return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})


async def application(scope, receive, send):
    if scope["type"] != "http":
        await app(scope, receive, send)
        return
    started = time.perf_counter()
    status = 500

    async def send_headers(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
            headers = MutableHeaders(scope=message)
            headers["X-Content-Type-Options"] = "nosniff"
            headers["X-Frame-Options"] = "DENY"
            headers["Referrer-Policy"] = "no-referrer"
            if not scope.get("path", "").startswith("/static/"):
                headers["Cache-Control"] = "no-store"
            if use_https:
                cookies = headers.getlist("set-cookie")
                if cookies:
                    del headers["set-cookie"]
                    for cookie in cookies:
                        if cookie.lower().startswith("session=") and "; secure" not in cookie.lower():
                            cookie += "; Secure"
                        headers.append("set-cookie", cookie)
        await send(message)

    try:
        origin = dict(scope["headers"]).get(b"origin")
        if (use_https and scope["method"] not in {"GET", "HEAD", "OPTIONS"}
                and origin is not None and origin != settings.public_origin.encode("ascii")):
            refused = JSONResponse({"message": "请从试用网站重新提交。"}, status_code=403)
            await refused(scope, receive, send_headers)
        else:
            await app(scope, receive, send_headers)
    finally:
        route = scope.get("route")
        log.info("%s", json.dumps({
            "method": scope["method"],
            "route": getattr(route, "path", "unmatched"),
            "status": status,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }, separators=(",", ":")))
