"""Application configuration for NOVAOS.

Supports two profiles: `local` (default, 127.0.0.1 only) and `production`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_YAML = PROJECT_ROOT / "config" / "settings.yaml"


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
    version: str = "0.1.0"
    profile: Literal["local", "production"] = "local"
    env: str = "development"
    timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    frontend_url: str = "http://127.0.0.1:5173"

    daily_paid_limit_usd: float = Field(default=0.0, ge=0.0)
    phase: int = 0

    @field_validator("host")
    @classmethod
    def _enforce_local_binding(cls, value: str) -> str:
        return value.strip()

    def allowed_origins(self) -> list[str]:
        origins = [self.frontend_url]
        if self.profile == "local":
            localhost_alt = self.frontend_url.replace("127.0.0.1", "localhost")
            if localhost_alt not in origins:
                origins.append(localhost_alt)
        return origins


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings, applying YAML defaults beneath env vars."""
    yaml_cfg = _load_yaml_defaults()
    app_cfg = yaml_cfg.get("app") if isinstance(yaml_cfg.get("app"), dict) else {}
    server_cfg = yaml_cfg.get("server") if isinstance(yaml_cfg.get("server"), dict) else {}
    budgets_cfg = yaml_cfg.get("budgets") if isinstance(yaml_cfg.get("budgets"), dict) else {}

    kwargs: dict[str, object] = {}
    if isinstance(app_cfg, dict):
        for yaml_key, field_key in [
            ("name", "app_name"),
            ("version", "version"),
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
    if isinstance(budgets_cfg, dict) and "daily_paid_limit_usd" in budgets_cfg:
        kwargs["daily_paid_limit_usd"] = budgets_cfg["daily_paid_limit_usd"]

    return Settings(**kwargs)  # type: ignore[arg-type]
