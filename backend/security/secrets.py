"""Secret masking and encrypted-value helpers (Part G3)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet


def mask_secret(value: str | None) -> str:
    """Return a masked representation showing only the last 4 characters."""
    if not value:
        return ""
    if len(value) <= 4:
        return "*" * len(value)
    return f"{'*' * 8}{value[-4:]}"


def canonical_payload_hash(payload: dict[str, Any] | list[Any] | str) -> str:
    """Compute a deterministic SHA-256 hex digest of a JSON payload."""
    if isinstance(payload, str):
        raw = payload.encode("utf-8")
    else:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
            "utf-8"
        )
    return hashlib.sha256(raw).hexdigest()


def load_or_create_fernet_key(key_path: Path) -> bytes:
    """Load a Fernet key stored outside backup/data folders, creating it if absent."""
    resolved = key_path.expanduser().resolve()
    if resolved.is_file():
        return resolved.read_bytes().strip()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    key = Fernet.generate_key()
    resolved.write_bytes(key)
    return key
