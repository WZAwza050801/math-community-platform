from contextlib import closing
from datetime import datetime

from fastapi.testclient import TestClient

from site_app.config import Settings
from site_app.db import connect
from site_app.main import create_app
from site_app.pilot_mail import CampusMail


def test_campus_signup_needs_verified_address_and_records_actions(tmp_path, monkeypatch):
    for key, value in {
        "PILOT_SMTP_HOST": "smtp.example.test", "PILOT_SMTP_FROM": "sender@example.test",
        "PILOT_SMTP_AUTHORIZATION": "only-for-local-test", "PILOT_EMAIL_DOMAINS": "campus.test",
    }.items():
        monkeypatch.setenv(key, value)
    sent = []
    monkeypatch.setattr(CampusMail, "send", lambda self, to, code: sent.append((to, code)))
    database = tmp_path / "campus.sqlite"
    settings = Settings("staging", database, False, "test-secret" * 4, "https://pilot.example.test")
    payload = {"email": "abc@campus.test", "password": "test-password-for-pilot",
               "nickname": "同学", "handle": "abc"}
    with TestClient(create_app(settings), base_url=settings.public_origin) as client:
        assert client.post("/api/v1/auth/register", json={**payload, "email": "abc@outside.test"}).status_code == 422
        assert client.post("/register", data=payload, follow_redirects=False).headers["location"] == "/verify"
        assert [email for email, code in sent] == [payload["email"]]
        code = sent[0][1]
        assert client.post("/api/v1/auth/login", json=payload).status_code == 403
        assert client.post("/api/v1/auth/resend-verification", json=payload).status_code == 200
        assert len(sent) == 1
        assert client.get("/verify", params={"token": code}).status_code == 200
        assert client.post("/api/v1/auth/login", json=payload).status_code == 403
        assert client.post("/api/v1/auth/verify", json={**payload, "token": code + "9"}).status_code == 400
        assert "验证完成" in client.post("/verify", data={"email": payload["email"], "token": code}).text
        assert client.post("/api/v1/auth/verify", json={**payload, "token": code}).status_code == 400
        assert client.post("/api/v1/auth/login", json=payload).json()["user"]["emailVerified"]
        assert client.get("/api/v1/demo/mailbox").status_code == 404
    with closing(connect(database)) as db:
        assert db.execute("SELECT token FROM email_tokens").fetchone()[0] != code
        assert db.execute("SELECT password_hash FROM users").fetchone()[0].startswith("scrypt$")
        assert [r[0] for r in db.execute("SELECT action FROM campus_auth_events ORDER BY id")] == [
            "registered", "email_verified", "login_success",
        ]


def test_campus_registration_deactivates_without_https(tmp_path, monkeypatch):
    monkeypatch.delenv("PILOT_SMTP_AUTHORIZATION", raising=False)
    settings = Settings("staging", tmp_path / "campus.sqlite", False, "test-secret" * 4, "http://127.0.0.1:18640")
    with TestClient(create_app(settings)) as client:
        assert client.post("/register", data={"email": "test@campus.test"}).status_code == 503


def test_campus_login_limit_survives_restart(tmp_path, monkeypatch):
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 28, tzinfo=tz)

    monkeypatch.setattr("site_app.pilot_mail.datetime", FixedDatetime)
    settings = Settings("staging", tmp_path / "campus.sqlite", False, "test-secret" * 4, "https://pilot.example.test")
    payload = {"email": "someone@campus.test", "password": "invalid"}
    with TestClient(create_app(settings)) as client:
        for _ in range(10):
            assert client.post("/api/v1/auth/login", json=payload).status_code == 401
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/v1/auth/login", json=payload).status_code == 429
