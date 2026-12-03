"""Capture v6 projections after real moderation actions on a disposable database."""

import json
import os
from io import BytesIO
from pathlib import Path
import sqlite3
import sys

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "_scratch/l184-web-frozen-v6/community-web"))
for name in list(os.environ):
    if name.startswith(("PUBLIC_RESEARCH_", "PROBLEM_", "PILOT_", "EDITORIAL_")):
        os.environ.pop(name, None)

from PIL import Image
from fastapi.testclient import TestClient
from site_app.config import Settings
from site_app.db import reindex
from site_app.main import create_app

out = Path(sys.argv[1]).resolve()
assert out.is_dir()
db_path = out / "hg-fixture.sqlite"
output = out / "fixtures.json"
if db_path.exists() or output.exists():
    raise RuntimeError("Refusing to overwrite existing fixture")

source = (
    "中文行内 \\(x+1\\) 和金额 $100。 :emoji[compass-cat-wave]:\n\n"
    "$$\\frac{1}{2}$$\n\n原楼 :floor[102:3:1]:\n\n"
    "[replyview]HG-SECRET-MARKER[/replyview]"
)
png = BytesIO()
Image.new("RGB", (16, 16), "blue").save(png, "PNG")
pdf = BytesIO()
Image.new("RGB", (64, 64), "white").save(pdf, "PDF")
large_pdf = pdf.getvalue() + b" " * (3 * 1024 * 1024 - len(pdf.getvalue()))
settings = Settings("test", db_path, True, "hg-synthetic-session-secret", "http://127.0.0.1:8000")
with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as client:
    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row
        db.execute("UPDATE posts SET author_id='user-a' WHERE topic_id=105 AND author_id='user-b'")
        updated = db.execute("UPDATE posts SET author_id='user-a',source_markdown=? WHERE topic_id=105 AND post_number=1", (source,))
        assert updated.rowcount == 1
        for ident, name, media, content in (
            ("hg-small", "small.png", "image/png", png.getvalue()),
            ("hg-large", "large.pdf", "application/pdf", large_pdf),
            ("hg-tex", "proof.tex", "text/plain", b"\\begin{proof} synthetic \\end{proof}"),
        ):
            db.execute(
                "INSERT INTO attachments(id,topic_id,post_number,name,media_type,content,state) "
                "VALUES (?,105,1,?,?,?,'published')",
                (ident, name, media, content),
            )
        reindex(db)

    def login(email):
        response = client.post("/api/v1/auth/login", json={"email": email, "password": "fixture-password"})
        assert response.status_code == 200, response.text
        client.cookies.clear()
        return {"Authorization": "Bearer " + response.json()["token"]}

    reader = login("qiao.bei@outside.example")
    staff = login("s1@campus.example")
    stages = {}

    def capture(stage, visible):
        response = client.get("/api/v1/discussions/105?postNumber=1", headers=reader)
        assert response.status_code == 200, response.text
        payload = response.json()
        payload["posts"] = [post for post in payload["posts"] if post["postNumber"] == 1]
        assert len(payload["posts"]) == 1
        post = payload["posts"][0]
        assert ("HG-SECRET-MARKER" in json.dumps(post, ensure_ascii=False)) == visible
        assert len(post["attachments"]) == (3 if visible else 0)
        for ident in ("hg-small", "hg-large", "hg-tex"):
            assert client.get(f"/api/v1/attachments/{ident}/content", headers=reader).status_code == (200 if visible else 404)
        stages[stage] = payload

    capture("unreplied", False)
    reply_response = client.post("/api/v1/discussions/105/replies", headers=reader, json={
        "sourceMarkdown": "合成待审回复", "intentId": "hg-pending-reply-001",
    })
    assert reply_response.status_code == 200, reply_response.text
    reply = reply_response.json()
    assert reply["state"] == "pending"
    capture("pending", False)
    approved = client.post(f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/approve", headers=staff, json={
        "expectedPostVersion": reply["version"], "intentId": "hg-approve-reply-001", "reason": "合成测试批准",
    })
    assert approved.status_code == 200 and approved.json()["state"] == "published", approved.text
    capture("approved", True)
    with sqlite3.connect(db_path) as db:
        topic_version = db.execute("SELECT version FROM topics WHERE id=105").fetchone()[0]
        post_version = db.execute("SELECT version FROM posts WHERE topic_id=105 AND post_number=?", (reply["postNumber"],)).fetchone()[0]
    actions = f"/api/v1/staff/discussions/105/posts/{reply['postNumber']}/actions"
    removed = client.post(actions, headers=staff, json={
        "action": "withdraw", "reason": "合成测试撤下", "expectedVersion": topic_version,
        "expectedPostVersion": post_version, "intentId": "hg-withdraw-reply-001",
    })
    assert removed.status_code == 200, removed.text
    capture("withdrawn", False)
    restored = client.post(actions, headers=staff, json={
        "action": "restore", "reason": "合成测试恢复", "expectedVersion": removed.json()["version"],
        "expectedPostVersion": removed.json()["postVersion"], "intentId": "hg-restore-reply-001",
    })
    assert restored.status_code == 200, restored.text
    capture("restored", True)

output.write_text(json.dumps(stages, ensure_ascii=False, indent=2), encoding="utf-8")
print("v6 moderation projections: unreplied, pending, approved, withdrawn, restored")
