"""Application configuration for NOVAOS.

Supports two profiles: `local` (default, 127.0.0.1 only) and `production`.
Enforces the multi-process Redis rule from Part C2.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_YAML = PROJECT_ROOT / "config" / "settings.yaml"
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


def load_env_file(env_path: Path | None = None, *, override: bool = False) -> int:
    """Load ALL `KEY=VALUE` pairs from `.env` into `os.environ` (not just `NOVAOS_*`).

    Zero extra dependencies. Existing environment variables are preserved unless
    `override=True`. Never prints or logs secret values.
    """
    path = env_path or DEFAULT_ENV_FILE
    if not path.is_file():
        return 0
    loaded = 0
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if override or key not in os.environ or not os.environ[key].strip():
            os.environ[key] = val
            loaded += 1
    return loaded


def _load_yaml_defaults() -> dict[str, object]:
    if not DEFAULT_SETTINGS_YAML.is_file():
        return {}
    raw = yaml.safe_load(DEFAULT_SETTINGS_YAML.read_text(encoding="utf-8"))
    return raw if isinstance(raw, dict) else {}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_prefix="NOVAOS_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "NOVAOS"
    version: str = "1.0.0"
    profile: Literal["local", "production"] = "local"
    env: str = "development"
    timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    frontend_url: str = "http://127.0.0.1:5173"

    # Database & Redis
    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'storage' / 'novaos.db').as_posix()}"
    redis_url: str = ""
    worker_processes: int = Field(default=1, ge=1)

    # Concurrency limits (Part D1)
    global_concurrency_limit: int = Field(default=4, ge=1)
    per_agent_concurrency_limit: int = Field(default=2, ge=1)
    per_website_concurrency_limit: int = Field(default=1, ge=1)
    lease_seconds: int = Field(default=60, ge=1)
    approval_expiry_hours: int = Field(default=48, ge=1)

    # Security & budgets
    secret_key: str = ""
    session_ttl_hours: int = Field(default=24, ge=1)
    cookie_secure: bool = False
    backup_dir: str = str((PROJECT_ROOT / "storage" / "backups").as_posix())
    backup_key_path: str = str((PROJECT_ROOT / "config" / ".backup.key").as_posix())
    daily_paid_limit_usd: float = Field(default=0.0, ge=0.0)
    phase: int = 15

    @field_validator("host")
    @classmethod
    def _strip_host(cls, value: str) -> str:
        return value.strip()

    @field_validator("redis_url")
    @classmethod
    def _strip_redis_url(cls, value: str) -> str:
        return value.strip()

    def validate_startup(self) -> None:
        """Enforce Part C2 safety invariants before starting the runtime."""
        if self.profile == "local" and self.host not in {"127.0.0.1", "localhost", "::1"}:
            msg = (
                f"Refusing to start in local profile on non-loopback host '{self.host}'. "
                "Use 127.0.0.1 or switch to production profile."
            )
            raise RuntimeError(msg)

        if self.worker_processes > 1 and not self.redis_url:
            msg = (
                f"Refusing to start with NOVAOS_WORKER_PROCESSES={self.worker_processes} "
                "without NOVAOS_REDIS_URL. Multi-process mode requires Redis for "
                "distributed locks, cooldowns, and coordination (Part C2)."
            )
            raise RuntimeError(msg)

        if self.profile == "production" and not self.redis_url:
            msg = (
                "Refusing to start in production profile without NOVAOS_REDIS_URL. "
                "Redis is required in production (Part C2)."
            )
            raise RuntimeError(msg)

    def allowed_origins(self) -> list[str]:
        origins = [self.frontend_url]
        if self.profile == "local":
            localhost_alt = self.frontend_url.replace("127.0.0.1", "localhost")
            if localhost_alt not in origins:
                origins.append(localhost_alt)
        return origins

    @property
    def redis_key_prefix(self) -> str:
        return f"novaos:{self.env}:"

    @property
    def is_loopback_local(self) -> bool:
        return self.profile == "local" and self.host in {"127.0.0.1", "localhost", "::1"}

    @property
    def auth_required(self) -> bool:
        """Local loopback mode opens without login; non-local/production requires login."""
        return not self.is_loopback_local


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings, applying YAML defaults beneath env vars."""
    yaml_cfg = _load_yaml_defaults()
    app_cfg = yaml_cfg.get("app") if isinstance(yaml_cfg.get("app"), dict) else {}
    server_cfg = yaml_cfg.get("server") if isinstance(yaml_cfg.get("server"), dict) else {}
    conc_cfg = yaml_cfg.get("concurrency") if isinstance(yaml_cfg.get("concurrency"), dict) else {}
    budgets_cfg = yaml_cfg.get("budgets") if isinstance(yaml_cfg.get("budgets"), dict) else {}

    kwargs: dict[str, object] = {}
    if isinstance(app_cfg, dict):
        for yaml_key, field_key in [
            ("name", "app_name"),
            ("profile", "profile"),
            ("timezone", "timezone"),
        ]:
            if yaml_key in app_cfg:
                kwargs[field_key] = app_cfg[yaml_key]
    if isinstance(server_cfg, dict):
        for yaml_key, field_key in [
            ("host", "host"),
            ("port", "port"),
            ("frontend_origin", "frontend_url"),
        ]:
            if yaml_key in server_cfg:
                kwargs[field_key] = server_cfg[yaml_key]
    if isinstance(conc_cfg, dict):
        for yaml_key, field_key in [
            ("global_limit", "global_concurrency_limit"),
            ("per_agent_limit", "per_agent_concurrency_limit"),
            ("per_website_limit", "per_website_concurrency_limit"),
        ]:
            if yaml_key in conc_cfg:
                kwargs[field_key] = conc_cfg[yaml_key]
    if isinstance(budgets_cfg, dict) and "daily_paid_limit_usd" in budgets_cfg:
        kwargs["daily_paid_limit_usd"] = budgets_cfg["daily_paid_limit_usd"]

    return Settings(**kwargs)  # type: ignore[arg-type]
