"""Path-safe file tool restricted to `storage/` and approved roots (Part G1).

Blocks directory traversal (`..`) and symlink escape. Deletes move files to trash.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from backend.core.config import PROJECT_ROOT
from backend.core.errors import NovaOSError

DEFAULT_STORAGE_ROOT = (PROJECT_ROOT / "storage").resolve()


class PathSecurityError(NovaOSError):
    """Raised when a file path escapes allowed roots via traversal or symlink."""


class SafeFileTool:
    def __init__(self, allowed_roots: list[Path] | None = None) -> None:
        roots = allowed_roots if allowed_roots is not None else [DEFAULT_STORAGE_ROOT]
        self.allowed_roots = [r.expanduser().resolve() for r in roots]
        self.trash_dir = self.allowed_roots[0] / "trash"

    def resolve_safe(self, raw_path: str | Path) -> Path:
        """Resolve `raw_path` and verify it remains strictly inside an allowed root."""
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = self.allowed_roots[0] / candidate
        resolved = candidate.expanduser().resolve()

        for root in self.allowed_roots:
            try:
                resolved.relative_to(root)
                return resolved
            except ValueError:
                continue

        raise PathSecurityError(f"Path '{raw_path}' escapes allowed storage roots.")

    def read_text(self, raw_path: str | Path, *, max_bytes: int = 512_000) -> str:
        target = self.resolve_safe(raw_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {target.name}")
        size = target.stat().st_size
        if size > max_bytes:
            raise PathSecurityError(f"File too large ({size} > {max_bytes} bytes).")
        return target.read_text(encoding="utf-8")

    def write_text(self, raw_path: str | Path, content: str) -> Path:
        target = self.resolve_safe(raw_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Re-verify parent wasn't redirected via symlink
        self.resolve_safe(target)
        target.write_text(content, encoding="utf-8")
        return target

    def soft_delete(self, raw_path: str | Path) -> Path:
        """Move file into `storage/trash/` instead of permanently deleting it."""
        target = self.resolve_safe(raw_path)
        if not target.exists():
            raise FileNotFoundError(f"Path not found: {target.name}")
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        dest = self.trash_dir / f"{stamp}_{target.name}"
        shutil.move(str(target), str(dest))
        return dest
