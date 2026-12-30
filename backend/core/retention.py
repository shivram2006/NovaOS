"""Retention cleanup for old logs and temporary media (Part J3).

Safety guarantee:
- NEVER touches operator files (`storage/uploads/`), database files, or encrypted backups.
- Only deletes files inside explicitly designated temp/log directories older than `max_age_days`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RetentionResult:
    deleted_files: list[str]
    skipped_protected: list[str]
    bytes_reclaimed: int


_PROTECTED_DIR_NAMES = frozenset({"uploads", "backups", "config"})


def cleanup_old_temp_files(
    target_dir: Path,
    *,
    max_age_days: int = 14,
    allowed_root: Path,
    dry_run: bool = False,
    now_ts: float | None = None,
) -> RetentionResult:
    """Remove stale temp/log files inside `target_dir` while strictly protecting operator data."""
    root = allowed_root.resolve()
    target = target_dir.resolve()
    deleted: list[str] = []
    skipped: list[str] = []
    reclaimed = 0

    if not target.is_relative_to(root):
        skipped.append(f"{target}: outside allowed root {root}")
        return RetentionResult(deleted, skipped, 0)

    if any(part.lower() in _PROTECTED_DIR_NAMES for part in target.relative_to(root).parts):
        skipped.append(f"{target}: protected operator directory")
        return RetentionResult(deleted, skipped, 0)

    if not target.is_dir():
        return RetentionResult(deleted, skipped, 0)

    cutoff = (now_ts if now_ts is not None else time.time()) - (max_age_days * 86400)
    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            skipped.append(f"{resolved}: symlink escape blocked")
            continue
        if resolved.suffix.lower() in {".db", ".sqlite", ".enc", ".key"}:
            skipped.append(f"{resolved}: protected database/backup/key extension")
            continue
        if resolved.stat().st_mtime < cutoff:
            size = resolved.stat().st_size
            deleted.append(str(resolved))
            reclaimed += size
            if not dry_run:
                resolved.unlink(missing_ok=True)
    return RetentionResult(deleted, skipped, reclaimed)
