"""Permission-checked Tool Registry with secret-redacted audit logging (Part G1)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from backend.core.errors import NovaOSError
from backend.security.audit import record_audit


class ToolPermission(StrEnum):
    READ = "READ"
    WRITE = "WRITE"
    EXECUTE = "EXECUTE"
    EXTERNAL_ACTION = "EXTERNAL_ACTION"
    DESTRUCTIVE_ACTION = "DESTRUCTIVE_ACTION"


class PermissionDeniedError(NovaOSError):
    """Raised when an agent attempts to call a tool above its manifest permissions."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    permission: ToolPermission
    handler: Callable[[dict[str, Any]], dict[str, Any]]


class ToolRegistry:
    """Central registry granting agents least-privilege tool access with full audit logs."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def list_tools(self) -> list[dict[str, str]]:
        return [
            {"name": t.name, "description": t.description, "permission": t.permission.value}
            for t in sorted(self._tools.values(), key=lambda x: x.name)
        ]

    def call(
        self,
        db: Session,
        *,
        tool_name: str,
        args: dict[str, Any],
        actor: str,
        granted_permissions: set[str],
    ) -> dict[str, Any]:
        spec = self._tools.get(tool_name)
        if spec is None:
            record_audit(
                db,
                category="tool",
                action="tool_unknown_rejected",
                actor=actor,
                target_type="tool",
                target_id=tool_name,
            )
            raise KeyError(f"Tool '{tool_name}' is not registered.")

        if spec.permission.value not in granted_permissions:
            record_audit(
                db,
                category="tool",
                action="tool_permission_denied",
                actor=actor,
                target_type="tool",
                target_id=tool_name,
                details={"required": spec.permission.value, "granted": sorted(granted_permissions)},
            )
            raise PermissionDeniedError(
                f"Actor '{actor}' lacks permission '{spec.permission.value}' "
                f"for tool '{tool_name}'."
            )

        result = spec.handler(args)
        record_audit(
            db,
            category="tool",
            action="tool_executed",
            actor=actor,
            target_type="tool",
            target_id=tool_name,
            details={"permission": spec.permission.value, "args": args},
        )
        return result
