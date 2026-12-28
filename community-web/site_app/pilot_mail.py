"""Campus mail verification for a private trial. SMTP credentials stay in the service environment."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
from urllib.parse import urlsplit

from site_app.errors import ApiError

EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_\x7b\x7c\x7d~-]{1,64}@[a-z0-9][a-z0-9.-]{0,252}", re.ASCII)
HANDLE = re.compile(r"[a-z0-9-]{3,32}", re.ASCII)
PURPOSE = "pilot-email-verify"
RECOVERY_PURPOSE = "pilot-password-reset"
RECOVERY_TTL_SECONDS = 900
RECOVERY_RESEND_SECONDS = 60
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CampusMail:
    host: str
    port: int
    sender: str
    authorization: str = field(repr=False)
    domains: frozenset[str]
    secret: str = field(repr=False)
    allow_any_email: bool = False

    @classmethod
    def from_settings(cls, settings):
        origin = urlsplit(settings.public_origin)
        host = os.environ.get("PILOT_SMTP_HOST", "").strip()
        sender = os.environ.get("PILOT_SMTP_FROM", "").strip()
        authorization = os.environ.get("PILOT_SMTP_AUTHORIZATION", "")
        domains = frozenset(d.strip().lower() for d in os.environ.get("PILOT_EMAIL_DOMAINS", "").split(",") if d.strip())
        port = os.environ.get("PILOT_SMTP_PORT", "465")
        if (origin.scheme != "https" or not origin.hostname or len(settings.session_secret) < 32
                or not host or not EMAIL.fullmatch(sender.lower()) or not authorization
                or (not domains and not settings.allow_any_email)
                or not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535):
            raise ApiError(503, "registration_unavailable", "试用账号登记暂未开放。")
        return cls(host, int(port), sender, authorization, domains, settings.session_secret, settings.allow_any_email)

    def email(self, value) -> str:
        email = value.strip().lower() if isinstance(value, str) else ""
        if len(email) > 254 or not EMAIL.fullmatch(email) or (not self.allow_any_email and email.rsplit("@", 1)[-1] not in self.domains):
            raise ApiError(422, "invalid_field", "请填写有效的邮箱地址。" if self.allow_any_email else "请填写本次试用允许的校园邮箱。")
        return email

    def issue(self, conn, user_id: str, now: datetime) -> str | None:
        recent = (now + timedelta(minutes=29)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if conn.execute(
            "SELECT 1 FROM email_tokens WHERE forum_user_id=? AND purpose=? AND expires_at>?",
            (user_id, PURPOSE, recent),
        ).fetchone():
            return None
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(10))
        digest = self.digest(user_id, code)
        expires = (now + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute("DELETE FROM email_tokens WHERE forum_user_id=? AND purpose=?", (user_id, PURPOSE))
        conn.execute(
            "INSERT INTO email_tokens (token, forum_user_id, purpose, expires_at, consumed) VALUES (?, ?, ?, ?, 0)",
            (digest, user_id, PURPOSE, expires),
        )
        return code

    def digest(self, user_id: str, code: str) -> str:
        message = f"{PURPOSE}:{user_id}:{code}".encode()
        return hmac.digest(self.secret.encode(), message, "sha256").hex()

    def recovery_digest(self, user_id: str, code: str) -> str:
        message = f"{RECOVERY_PURPOSE}:{user_id}:{code}".encode()
        return hmac.digest(self.secret.encode(), message, "sha256").hex()

    def issue_recovery(self, conn, user_id: str, now: datetime) -> str | None:
        recent = (now + timedelta(seconds=RECOVERY_TTL_SECONDS - RECOVERY_RESEND_SECONDS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        if conn.execute(
            "SELECT 1 FROM email_tokens WHERE forum_user_id=? AND purpose=? AND expires_at>?",
            (user_id, RECOVERY_PURPOSE, recent),
        ).fetchone():
            return None
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(10))
        conn.execute("DELETE FROM email_tokens WHERE forum_user_id=? AND purpose=?", (user_id, RECOVERY_PURPOSE))
        conn.execute(
            "INSERT INTO email_tokens(token,forum_user_id,purpose,expires_at,consumed) VALUES(?,?,?,?,0)",
            (self.recovery_digest(user_id, code), user_id, RECOVERY_PURPOSE,
             (now + timedelta(seconds=RECOVERY_TTL_SECONDS)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        )
        return code

    def send(self, to: str, code: str) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = to
        message["Subject"] = "数学研究平台 · 验证邮箱" if self.allow_any_email else "数学研究平台 · 验证校园邮箱"
        message.set_content(f"你的验证代码是 {code}，30 分钟内有效。请在数学研究平台的邮箱验证页输入。\n")
        self._deliver(message, "暂时没能发出验证码。请稍后在验证页重新发送。")

    def send_recovery(self, to: str, code: str) -> None:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = to
        message["Subject"] = "数学研究平台 · 重置密码"
        message.set_content(f"你的密码恢复代码是 {code}，15 分钟内有效。请在数学研究平台的 /recovery 页面手动输入。\n"
                            "如果不是你申请的，请忽略此邮件。不要向他人提供恢复代码。\n")
        self._deliver(message, "暂时没能发出恢复代码，请至少等待一分钟后重试。")

    @contextmanager
    def connection(self):
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        with smtplib.SMTP_SSL(self.host, self.port, timeout=8, context=context) as smtp:
            smtp.login(self.sender, self.authorization)
            yield smtp

    def _deliver(self, message: EmailMessage, failure_message: str) -> None:
        try:
            with self.connection() as smtp:
                if smtp.send_message(message):
                    raise smtplib.SMTPException("recipient refused")
        except (OSError, smtplib.SMTPException) as exc:
            log.warning("campus mail delivery error: %s", type(exc).__name__)
            raise ApiError(503, "mail_unavailable", failure_message) from None


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3,
                          maxmem=64 * 1024**2, dklen=32).hex()


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt)}"


def password_matches(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), digest)
    except (ValueError, UnicodeError):
        return False


def audit(conn, user_id: str, action: str) -> None:
    conn.execute(
        "INSERT INTO campus_auth_events(actor_id,action,occurred_at) VALUES (?,?,?)",
        (user_id, action, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
    )


def limit_attempt(conn, settings, value, operation) -> None:
    email = value.strip().lower() if isinstance(value, str) else ""
    if len(email) > 254 or not EMAIL.fullmatch(email):
        email = "invalid"
    scoped = hmac.digest(settings.session_secret.encode(), f"campus:{operation}:{email}".encode(), "sha256").hex()
    personal, total = {"login": (10, 500), "mail": (5, 300), "verify": (12, 800), "export": (10, 500), "role-change": (20, 200),
                       "recovery-mail": (5, 300), "recovery-reset": (12, 800)}[operation]
    window = int(datetime.now(UTC).timestamp()) // 900
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("DELETE FROM campus_login_windows WHERE window<?", (window - 4,))
    exceeds = False
    for key, limit in ((scoped, personal), (operation + ":all", total)):
        attempts = conn.execute(
            """INSERT INTO campus_login_windows(scope,window,attempts) VALUES (?,?,1)
               ON CONFLICT(scope,window) DO UPDATE SET attempts=MIN(attempts+1,?)
               RETURNING attempts""",
            (key, window, limit + 1),
        ).fetchone()[0]
        exceeds = exceeds or attempts > limit
    conn.commit()
    if exceeds:
        raise ApiError(429, "too_many_attempts", "账号操作过于频繁，请稍后再试。")


def request_recovery(conn, config: CampusMail, payload: dict) -> tuple[str, str | None]:
    email = config.email(payload.get("email"))
    conn.execute("BEGIN IMMEDIATE")
    user = conn.execute("SELECT forum_user_id FROM users WHERE email=? AND email_verified=1 AND closed=0",
                        (email,)).fetchone()
    return email, config.issue_recovery(conn, user["forum_user_id"], datetime.now(UTC)) if user else None


def reset_password(conn, config: CampusMail, payload: dict) -> dict:
    email = config.email(payload.get("email"))
    code = payload.get("token")
    code = code.strip().upper() if isinstance(code, str) else ""
    password = payload.get("password")
    if (not isinstance(password, str) or not 12 <= len(password) <= 256
            or password != payload.get("passwordConfirmation")):
        raise ApiError(422, "invalid_field", "请填写 12–256 字符的新密码，并确保两次输入一致。")
    error = ApiError(400, "invalid_token", "这个恢复代码无效、已过期或已经使用。")
    if len(code) != 10 or not all(c in CODE_ALPHABET for c in code):
        raise error
    user = conn.execute("SELECT forum_user_id,password_hash FROM users "
                        "WHERE email=? AND email_verified=1 AND closed=0", (email,)).fetchone()
    if user is None:
        raise error
    uid, old_hash = user["forum_user_id"], user["password_hash"]
    digest = config.recovery_digest(uid, code)
    if not conn.execute("SELECT 1 FROM email_tokens WHERE token=? AND forum_user_id=? AND purpose=? "
                        "AND consumed=0 AND expires_at>?",
                        (digest, uid, RECOVERY_PURPOSE, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))).fetchone():
        raise error
    # Expensive hashing stays outside the write lock. Everything below commits together in the caller.
    try:
        encoded = password_hash(password)
    except UnicodeError:
        raise ApiError(422, "invalid_field", "密码包含无效字符。") from None
    conn.execute("BEGIN IMMEDIATE")
    current = conn.execute("SELECT password_hash FROM users WHERE forum_user_id=? "
                           "AND email=? AND email_verified=1 AND closed=0", (uid, email)).fetchone()
    if current is None or current["password_hash"] != old_hash:
        raise error
    consumed = conn.execute("UPDATE email_tokens SET consumed=1 WHERE token=? AND forum_user_id=? "
                            "AND purpose=? AND consumed=0 AND expires_at>?",
                            (digest, uid, RECOVERY_PURPOSE, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")))
    if consumed.rowcount != 1:
        raise error
    updated = conn.execute("UPDATE users SET password_hash=? WHERE forum_user_id=? AND password_hash=? "
                           "AND email_verified=1 AND closed=0", (encoded, uid, old_hash))
    if updated.rowcount != 1:
        raise error
    conn.execute("DELETE FROM sessions WHERE forum_user_id=?", (uid,))
    conn.execute("DELETE FROM email_tokens WHERE forum_user_id=? AND purpose=?", (uid, RECOVERY_PURPOSE))
    audit(conn, uid, "password_reset")
    return {"ok": True, "sessionsRevoked": True}


def enroll(conn, config: CampusMail, payload: dict) -> tuple[str, str | None]:
    email = config.email(payload.get("email"))
    handle = payload.get("handle")
    password = payload.get("password")
    nickname = payload.get("nickname")
    handle = handle.strip().lower() if isinstance(handle, str) else ""
    nickname = nickname.strip() if isinstance(nickname, str) else ""
    if not HANDLE.fullmatch(handle):
        message = "用户名请用 3–32 位英文字母、数字或连字符。"
        raise ApiError(422, "invalid_field", message, {"handle": message})
    if not 1 <= len(nickname) <= 60:
        message = "请填写 1–60 字符的昵称，可以使用中文。"
        raise ApiError(422, "invalid_field", message, {"nickname": message})
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        message = "密码需要 12–256 个字符。"
        raise ApiError(422, "invalid_field", message, {"password": message})
    try:
        nickname.encode()
        encoded = password_hash(password)
    except UnicodeError:
        raise ApiError(422, "invalid_field", "昵称或密码包含无效字符。") from None
    conn.execute("BEGIN IMMEDIATE")
    if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        return email, None
    user_id = "user-" + secrets.token_hex(16)
    try:
        conn.execute(
            """INSERT INTO users (forum_user_id,handle,email,password_hash,nickname,campus_eligible,roles)
               VALUES (?,?,?,?,?,?,'["member"]')""",
            (user_id, handle, email, encoded, nickname, 0 if config.allow_any_email else 1),
        )
    except sqlite3.IntegrityError:
        raise ApiError(422, "invalid_field", "这个用户名不能使用，请换一个。") from None
    audit(conn, user_id, "registered")
    return email, config.issue(conn, user_id, datetime.now(UTC))


def resend(conn, config: CampusMail, payload: dict) -> tuple[str, str | None]:
    email = config.email(payload.get("email"))
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT forum_user_id FROM users WHERE email=? AND email_verified=0 AND closed=0",
                       (email,)).fetchone()
    return email, config.issue(conn, row["forum_user_id"], datetime.now(UTC)) if row else None


def verify(conn, config: CampusMail, payload: dict, *, welcome=False) -> dict:
    email = config.email(payload.get("email"))
    code = str(payload.get("token", "")).strip().upper()
    error = ApiError(400, "invalid_token", "这个验证代码无效、已过期或已经使用。")
    if len(code) != 10 or not all(c in CODE_ALPHABET for c in code):
        raise error
    conn.execute("BEGIN IMMEDIATE")
    user = conn.execute("SELECT forum_user_id FROM users WHERE email=? AND email_verified=0 AND closed=0",
                        (email,)).fetchone()
    if user is None:
        raise error
    uid = user["forum_user_id"]
    consumed = conn.execute(
        """UPDATE email_tokens SET consumed=1 WHERE token=? AND purpose=? AND forum_user_id=?
           AND consumed=0 AND expires_at>?""",
        (config.digest(uid, code), PURPOSE, uid, datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
    )
    if consumed.rowcount != 1:
        raise error
    conn.execute("UPDATE users SET email_verified=1 WHERE forum_user_id=?", (uid,))
    audit(conn, uid, "email_verified")
    if welcome:
        from site_app.welcome_mail import enqueue
        enqueue(conn, uid)
    return {"ok": True, "emailVerified": True}
