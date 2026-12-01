"""Enter the campus pilot's QQ SMTP settings without echoing the authorization code."""

import getpass
import os
from pathlib import Path
import re
import tempfile

HOST = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+"
KEYS = ("PUBLIC_ORIGIN", "PILOT_SMTP_HOST", "PILOT_SMTP_PORT", "PILOT_SMTP_FROM",
        "PILOT_SMTP_AUTHORIZATION", "PILOT_EMAIL_DOMAINS")


def main():
    if not os.isatty(0) or not os.isatty(2):
        raise SystemExit("Use an interactive Termius terminal.")
    env = Path.home() / "Wholeworks/wanganan/math-research-platform/deploy/staging.env"
    if not env.is_file() or env.is_symlink() or env.stat().st_mode & 0o077:
        raise SystemExit("The staging environment file must already exist and have mode 0600.")
    origin = input("Campus HTTPS origin: ").strip().lower().rstrip("/")
    if not re.fullmatch(rf"https://{HOST}(?::[0-9]{{1,5}})?", origin):
        raise SystemExit("Enter an HTTPS origin without a path or query.")
    domains = [s.strip().lower() for s in input("Allowed campus email domains (comma separated): ").split(",")]
    if not all(re.fullmatch(HOST, s) for s in domains):
        raise SystemExit("Enter at least one valid campus email domain.")
    sender = input("QQ SMTP sender address: ").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]+@(?:qq.com|foxmail.com|vip.qq.com)", sender):
        raise SystemExit("Enter an authorized QQ, Foxmail or QQ VIP email address.")
    authorization = getpass.getpass("QQ SMTP authorization code: ").strip()
    if not re.fullmatch(r"[A-Za-z0-9]{16}", authorization):
        raise SystemExit("Enter the 16-character SMTP authorization code.")
    values = (origin, "smtp.qq.com", "465", sender, authorization, ",".join(dict.fromkeys(domains)))
    previous = env.read_text(encoding="utf-8").splitlines()
    retained = [line for line in previous if line.partition("=")[0] not in KEYS]
    config = "\n".join(retained + [f"{k}={v}" for k, v in zip(KEYS, values, strict=True)]) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=env.parent,
                                     prefix=".staging-env-", delete=False) as target:
        temporary = Path(target.name)
        try:
            target.write(config)
            target.flush()
            os.fsync(target.fileno())
            os.replace(temporary, env)
        finally:
            temporary.unlink(missing_ok=True)
    print("Configuration saved privately. Activate it after the campus HTTPS route is ready.")


if __name__ == "__main__":
    main()
