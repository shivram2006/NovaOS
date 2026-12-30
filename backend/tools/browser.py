"""Domain-restricted Playwright browser tool saving verified screenshots as evidence (Part G1)."""

from __future__ import annotations

import hashlib
import importlib.util
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from backend.core.config import PROJECT_ROOT
from backend.core.errors import NovaOSError
from backend.tools.files import SafeFileTool
from backend.tools.network import validate_safe_url

PROFILES_ROOT = (PROJECT_ROOT / "storage" / "browser_profiles").resolve()
ARTIFACTS_ROOT = (PROJECT_ROOT / "storage" / "artifacts").resolve()


class BrowserUnavailableError(NovaOSError):
    """Raised when Playwright runtime is not installed."""


@dataclass(frozen=True)
class BrowserEvidence:
    url: str
    title: str
    text_excerpt: str
    screenshot_path: Path
    screenshot_sha256: str
    profile_dir: Path
    captured_at_utc: str


class BrowserDriver(Protocol):
    def fetch_and_screenshot(
        self,
        *,
        url: str,
        profile_dir: Path,
        screenshot_path: Path,
        headed: bool,
        timeout_ms: int,
    ) -> tuple[str, str]: ...


def playwright_installed() -> bool:
    return importlib.util.find_spec("playwright") is not None


class _RealPlaywrightDriver:
    """Uses installed Playwright Python package and cached Chromium binary."""

    def fetch_and_screenshot(
        self,
        *,
        url: str,
        profile_dir: Path,
        screenshot_path: Path,
        headed: bool,
        timeout_ms: int,
    ) -> tuple[str, str]:
        if not playwright_installed():
            raise BrowserUnavailableError(
                "Python package 'playwright' is not installed in .venv."
            )
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]

        profile_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=not headed,
            )
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                title = str(page.title())
                text = str(page.inner_text("body"))[:4000]
                page.screenshot(path=str(screenshot_path), full_page=False)
                return title, text
            finally:
                ctx.close()


class BrowserTool:
    """Enforces domain allowlists, SSRF checks, per-site profiles, and screenshot evidence."""

    def __init__(
        self,
        *,
        driver: BrowserDriver | None = None,
        profiles_root: Path = PROFILES_ROOT,
        artifacts_root: Path = ARTIFACTS_ROOT,
    ) -> None:
        self._driver: BrowserDriver = driver or _RealPlaywrightDriver()
        self.profiles_root = profiles_root.expanduser().resolve()
        self.artifacts_root = artifacts_root.expanduser().resolve()
        self._safe_files = SafeFileTool(allowed_roots=[self.artifacts_root])

    def site_profile_dir(self, site_key: str) -> Path:
        clean = (
            "".join(ch for ch in site_key.lower() if ch.isalnum() or ch in {"-", "_"}) or "default"
        )
        return (self.profiles_root / clean).resolve()

    def capture(
        self,
        *,
        url: str,
        allowed_domains: set[str],
        task_id: str,
        headed: bool = False,
        timeout_ms: int = 15000,
    ) -> BrowserEvidence:
        # Strict SSRF + domain allowlist verification before browser navigation
        validate_safe_url(url, allowed_domains=allowed_domains)
        host = (urlparse(url).hostname or "site").lower()
        profile_dir = self.site_profile_dir(host.replace(".", "_"))
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        screenshot_path = self._safe_files.resolve_safe(
            self.artifacts_root / f"{task_id}_{host.replace('.', '_')}_{stamp}.png"
        )
        title, text = self._driver.fetch_and_screenshot(
            url=url,
            profile_dir=profile_dir,
            screenshot_path=screenshot_path,
            headed=headed,
            timeout_ms=timeout_ms,
        )
        if not screenshot_path.is_file() or screenshot_path.stat().st_size == 0:
            raise NovaOSError("Browser capture did not produce verified screenshot evidence.")
        digest = hashlib.sha256(screenshot_path.read_bytes()).hexdigest()
        return BrowserEvidence(
            url=url,
            title=title,
            text_excerpt=text,
            screenshot_path=screenshot_path,
            screenshot_sha256=digest,
            profile_dir=profile_dir,
            captured_at_utc=datetime.now(UTC).isoformat(),
        )
