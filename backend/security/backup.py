"""Encrypted SQLite backup, retention (7 daily / 4 weekly), and verified restore (Part G3)."""

from __future__ import annotations

import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.engine import make_url

from backend.core.errors import BackupError
from backend.security.secrets import load_or_create_fernet_key


@dataclass(frozen=True)
class BackupResult:
    path: Path
    kind: str
    size_bytes: int
    created_at_utc: str


def _sqlite_file_from_url(database_url: str) -> Path:
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise BackupError("SQLite online backup supports file-backed SQLite URLs only.")
    path = Path(url.database).expanduser().resolve()
    if not path.is_file():
        raise BackupError(f"Database file does not exist: {path}")
    return path


def create_encrypted_backup(
    database_url: str,
    *,
    backup_dir: Path,
    key_path: Path,
    now: datetime | None = None,
    keep_daily: int = 7,
    keep_weekly: int = 4,
) -> BackupResult:
    """Create an encrypted SQLite backup and enforce daily/weekly retention."""
    db_path = _sqlite_file_from_url(database_url)
    resolved_dir = backup_dir.expanduser().resolve()
    resolved_key = key_path.expanduser().resolve()
    if resolved_key.parent == resolved_dir:
        raise BackupError("Backup encryption key must not be stored beside backups (Part G3).")

    resolved_dir.mkdir(parents=True, exist_ok=True)
    ts = (now or datetime.now(UTC)).astimezone(UTC)
    kind = "weekly" if ts.weekday() == 6 else "daily"
    filename = f"novaos-{kind}-{ts.strftime('%Y%m%dT%H%M%SZ')}.db.enc"
    out_path = resolved_dir / filename

    fernet = Fernet(load_or_create_fernet_key(resolved_key))

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        src = sqlite3.connect(str(db_path))
        dst = sqlite3.connect(str(tmp_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        encrypted = fernet.encrypt(tmp_path.read_bytes())
        out_path.write_bytes(encrypted)
    finally:
        tmp_path.unlink(missing_ok=True)

    _prune_backups(resolved_dir, "daily", keep_daily)
    _prune_backups(resolved_dir, "weekly", keep_weekly)

    return BackupResult(
        path=out_path,
        kind=kind,
        size_bytes=out_path.stat().st_size,
        created_at_utc=ts.isoformat(),
    )


def _prune_backups(backup_dir: Path, kind: str, keep: int) -> None:
    files = sorted(backup_dir.glob(f"novaos-{kind}-*.db.enc"), key=lambda p: p.name, reverse=True)
    for stale in files[keep:]:
        stale.unlink(missing_ok=True)


def restore_encrypted_backup(
    backup_path: Path,
    *,
    target_db_path: Path,
    key_path: Path,
) -> Path:
    """Decrypt and restore a backup, verifying SQLite integrity check passes."""
    if not backup_path.is_file():
        raise BackupError(f"Backup file not found: {backup_path}")
    fernet = Fernet(load_or_create_fernet_key(key_path))
    try:
        plaintext = fernet.decrypt(backup_path.read_bytes())
    except InvalidToken as exc:
        raise BackupError("Failed to decrypt backup: invalid key or corrupted file.") from exc

    target = target_db_path.expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(plaintext)

    conn = sqlite3.connect(str(target))
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        if not row or row[0] != "ok":
            raise BackupError(f"Restored DB failed integrity check: {row}")
    finally:
        conn.close()
    return target
