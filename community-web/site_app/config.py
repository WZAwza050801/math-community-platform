"""运行配置。生产环境拒绝演示夹具和空密钥。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class ConfigError(RuntimeError):
    """启动配置不满足当前环境。"""


@dataclass(frozen=True)
class Settings:
    env: str
    db_path: Path
    demo_fixtures: bool
    session_secret: str
    public_origin: str
    allow_any_email: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ.get("SITE_ENV", "dev")
        raw_db = os.environ.get("COMMUNITY_DB", "var/community.sqlite")
        demo = os.environ.get("DEMO_FIXTURES", "1" if env in {"dev", "test"} else "0")
        return cls(
            env=env,
            db_path=Path(raw_db),
            demo_fixtures=demo == "1",
            session_secret=os.environ.get("SESSION_SECRET", "dev-only-secret"),
            public_origin=os.environ.get("PUBLIC_ORIGIN", "http://127.0.0.1:8000").rstrip("/"),
        )

    def check(self) -> None:
        if self.env not in {"dev", "test", "staging", "production"}:
            raise ConfigError(f"未知 SITE_ENV：{self.env}")
        if self.env == "production":
            if self.demo_fixtures:
                raise ConfigError("生产配置拒绝启用演示登录与夹具")
            if len(self.session_secret) < 24 or self.session_secret == "dev-only-secret":
                raise ConfigError("生产配置缺少 SESSION_SECRET")
