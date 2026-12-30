"""External action ledger preventing duplicates and unsafe retries (Part D2).

State flow:
  PREPARED -> APPROVED -> SENDING -> CONFIRMED | FAILED | UNKNOWN

Every side-effecting external action goes through `execute_external_action()`.
If a worker crashes or times out during `SENDING`, state moves to `UNKNOWN` and
is NEVER retried automatically.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.actions.approvals import verify_approval_for_payload
from backend.core.errors import (
    LedgerError,
    SuppressedTargetError,
    UnknownActionRetryError,
)
from backend.database.models import ExternalAction, SuppressionEntry
from backend.database.session import utcnow
from backend.security.audit import record_audit
from backend.security.secrets import canonical_payload_hash

SenderFn = Callable[[str, dict[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ActionOutcome:
    action_id: str
    idempotency_key: str
    status: str
    receipt_id: str | None
    reused_existing: bool


def compute_idempotency_key(
    *,
    action_type: str,
    target: str,
    payload_hash: str,
    task_id: str,
) -> str:
    raw = f"{action_type}|{target}|{payload_hash}|{task_id}".encode()
    return hashlib.sha256(raw).hexdigest()


def _assert_not_suppressed(db: Session, action_type: str, target: str) -> None:
    normalized = target.strip().lower()
    channel = "email" if "email" in action_type else (
        "whatsapp" if "whatsapp" in action_type else action_type
    )
    candidates = {normalized}
    if channel == "whatsapp":
        digits = "".join(ch for ch in normalized if ch.isdigit())
        if len(digits) == 10:
            candidates.add(f"+91{digits}")
            candidates.add(digits)
        elif len(digits) == 12 and digits.startswith("91"):
            candidates.add(f"+{digits}")
            candidates.add(digits[2:])
        elif 10 <= len(digits) <= 15:
            candidates.add(f"+{digits}")
    hit = db.scalar(
        select(SuppressionEntry).where(
            SuppressionEntry.channel == channel,
            SuppressionEntry.value.in_(candidates),
        )
    )
    if hit is not None:
        raise SuppressedTargetError(
            f"Target '{target}' is on suppression list for channel '{channel}': {hit.reason}"
        )


def prepare_external_action(
    db: Session,
    *,
    task_id: str,
    action_type: str,
    target: str,
    payload: dict[str, Any],
    approval_id: str | None = None,
    actor: str = "system",
) -> ExternalAction:
    """Create (or return existing) PREPARED/APPROVED ledger row by idempotency key."""
    payload_hash = canonical_payload_hash(payload)
    key = compute_idempotency_key(
        action_type=action_type,
        target=target,
        payload_hash=payload_hash,
        task_id=task_id,
    )
    existing = db.scalar(select(ExternalAction).where(ExternalAction.idempotency_key == key))
    if existing is not None:
        return existing

    status = "PREPARED"
    if approval_id is not None:
        verify_approval_for_payload(db, approval_id=approval_id, payload=payload)
        status = "APPROVED"

    action = ExternalAction(
        task_id=task_id,
        approval_id=approval_id,
        action_type=action_type,
        target=target,
        payload_json=payload,
        payload_hash=payload_hash,
        idempotency_key=key,
        status=status,
    )
    db.add(action)
    db.flush()
    record_audit(
        db,
        category="external_action",
        action="action_prepared",
        actor=actor,
        target_type="external_action",
        target_id=action.id,
        details={
            "task_id": task_id,
            "action_type": action_type,
            "target": target,
            "status": status,
        },
    )
    return action


def recover_stuck_sending_actions(db: Session) -> list[str]:
    """Transition any action left in `SENDING` after crash/restart into `UNKNOWN`."""
    stuck = db.scalars(select(ExternalAction).where(ExternalAction.status == "SENDING")).all()
    ids: list[str] = []
    for action in stuck:
        action.status = "UNKNOWN"
        action.error_text = "Worker crashed or timed out while SENDING; manual check required."
        action.updated_at = utcnow()
        record_audit(
            db,
            category="external_action",
            action="action_marked_unknown",
            actor="recovery",
            target_type="external_action",
            target_id=action.id,
            details={"idempotency_key": action.idempotency_key},
        )
        ids.append(action.id)
    db.flush()
    return ids


def execute_external_action(
    session_factory: Any,
    *,
    action_id: str,
    sender: SenderFn,
    worker_id: str,
) -> ActionOutcome:
    """Single safe gateway for sending any external action.

    Uses separate short DB transactions so `SENDING` is durably committed on disk
    BEFORE invoking `sender(idempotency_key, payload)`.
    """
    with session_factory() as db:
        action = db.get(ExternalAction, action_id)
        if action is None:
            raise LedgerError(f"ExternalAction '{action_id}' not found.")

        if action.status == "CONFIRMED":
            db.commit()
            return ActionOutcome(
                action_id=action.id,
                idempotency_key=action.idempotency_key,
                status="CONFIRMED",
                receipt_id=action.receipt_id,
                reused_existing=True,
            )

        if action.status == "UNKNOWN":
            db.commit()
            raise UnknownActionRetryError(
                f"Action '{action.id}' is UNKNOWN after an earlier crash/timeout. "
                "Automatic retry is forbidden; verify receipt or resolve manually."
            )

        if action.status == "SENDING":
            db.commit()
            raise LedgerError(
                f"Action '{action.id}' is currently SENDING by {action.sending_owner}."
            )

        if action.status != "APPROVED":
            db.commit()
            raise LedgerError(
                f"Action '{action.id}' must be APPROVED before sending (got {action.status})."
            )

        verify_approval_for_payload(db, approval_id=action.approval_id, payload=action.payload_json)
        _assert_not_suppressed(db, action.action_type, action.target)

        # Atomic transition APPROVED -> SENDING committed BEFORE calling the external service!
        result = db.execute(
            update(ExternalAction)
            .where(ExternalAction.id == action.id, ExternalAction.status == "APPROVED")
            .values(
                status="SENDING",
                sending_owner=worker_id,
                sending_started_at=utcnow(),
                attempts=ExternalAction.attempts + 1,
                updated_at=utcnow(),
            )
        )
        if result.rowcount != 1:
            db.commit()
            raise LedgerError(f"Failed to lock ExternalAction '{action.id}' for sending.")
        idempotency_key = action.idempotency_key
        payload = dict(action.payload_json)
        record_audit(
            db,
            category="external_action",
            action="action_sending",
            actor=worker_id,
            target_type="external_action",
            target_id=action.id,
            details={"idempotency_key": idempotency_key},
        )
        db.commit()

    # Outside DB transaction: invoke external service with the idempotency key.
    try:
        receipt = sender(idempotency_key, payload)
        receipt_id = str(receipt.get("receipt_id") or receipt.get("id") or "")
        if not receipt_id:
            raise TimeoutError("External service did not return a confirmation receipt_id.")
    except TimeoutError as exc:
        with session_factory() as db:
            act = db.get(ExternalAction, action_id)
            if act is not None:
                act.status = "UNKNOWN"
                act.error_text = str(exc)
                act.updated_at = utcnow()
                record_audit(
                    db,
                    category="external_action",
                    action="action_unknown_timeout",
                    actor=worker_id,
                    target_type="external_action",
                    target_id=act.id,
                    details={"error": str(exc)},
                )
            db.commit()
        return ActionOutcome(
            action_id=action_id,
            idempotency_key=idempotency_key,
            status="UNKNOWN",
            receipt_id=None,
            reused_existing=False,
        )
    except Exception as exc:
        with session_factory() as db:
            act = db.get(ExternalAction, action_id)
            if act is not None:
                act.status = "FAILED"
                act.error_text = str(exc)
                act.updated_at = utcnow()
                record_audit(
                    db,
                    category="external_action",
                    action="action_failed",
                    actor=worker_id,
                    target_type="external_action",
                    target_id=act.id,
                    details={"error": str(exc)},
                )
            db.commit()
        return ActionOutcome(
            action_id=action_id,
            idempotency_key=idempotency_key,
            status="FAILED",
            receipt_id=None,
            reused_existing=False,
        )

    with session_factory() as db:
        act = db.get(ExternalAction, action_id)
        if act is not None:
            act.status = "CONFIRMED"
            act.receipt_id = receipt_id
            act.receipt_json = receipt
            act.confirmed_at = utcnow()
            act.error_text = None
            act.updated_at = utcnow()
            record_audit(
                db,
                category="external_action",
                action="action_confirmed",
                actor=worker_id,
                target_type="external_action",
                target_id=act.id,
                details={"receipt_id": receipt_id},
            )
        db.commit()
    return ActionOutcome(
        action_id=action_id,
        idempotency_key=idempotency_key,
        status="CONFIRMED",
        receipt_id=receipt_id,
        reused_existing=False,
    )


def resolve_unknown_action(
    db: Session,
    *,
    action_id: str,
    confirmed: bool,
    operator: str,
    receipt_id: str | None = None,
    note: str = "",
) -> ExternalAction:
    """Resolve an `UNKNOWN` action after checking external service proof."""
    action = db.get(ExternalAction, action_id)
    if action is None:
        raise LedgerError(f"ExternalAction '{action_id}' not found.")
    if action.status != "UNKNOWN":
        raise LedgerError(f"Action '{action_id}' is '{action.status}', not UNKNOWN.")

    if confirmed:
        if not receipt_id:
            raise LedgerError("Confirming an UNKNOWN action requires receipt_id evidence.")
        action.status = "CONFIRMED"
        action.receipt_id = receipt_id
        action.confirmed_at = utcnow()
        action.error_text = None
    else:
        action.status = "FAILED"
        action.error_text = note or "Verified not sent by operator."
    action.updated_at = utcnow()
    db.flush()
    record_audit(
        db,
        category="external_action",
        action="action_unknown_resolved",
        actor=operator,
        target_type="external_action",
        target_id=action.id,
        details={"confirmed": confirmed, "receipt_id": receipt_id, "note": note},
    )
    return action
