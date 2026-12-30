"""Approval centre enforcing payload hash binding, expiry, and hard auto-approve blocks (D3)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.core.errors import ApprovalError
from backend.database.models import Approval
from backend.database.session import utcnow
from backend.security.audit import record_audit
from backend.security.secrets import canonical_payload_hash

# Part D3: These action types can NEVER be auto-approved.
NEVER_AUTO_APPROVE: frozenset[str] = frozenset(
    {
        "payment",
        "subscription",
        "bid",
        "proposal",
        "application",
        "destructive_file_op",
    }
)


def create_approval(
    db: Session,
    *,
    task_id: str,
    action_type: str,
    payload: dict[str, Any],
    recipient: str = "",
    account: str = "",
    estimated_cost_usd: float = 0.0,
    reason: str = "",
    evidence: dict[str, Any] | None = None,
    batch_id: str | None = None,
    expiry_hours: int = 48,
    actor: str = "system",
    standing_rule_allowed: bool = False,
    standing_rule_daily_limit: int = 0,
) -> Approval:
    """Create an approval request bound to the canonical SHA-256 hash of `payload`."""
    payload_hash = canonical_payload_hash(payload)
    now = utcnow()

    auto_approved = False
    status = "PENDING"
    decided_by: str | None = None
    decided_at = None

    if standing_rule_allowed and action_type not in NEVER_AUTO_APPROVE:
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        used_today = int(
            db.scalar(
                select(func.count())
                .select_from(Approval)
                .where(
                    Approval.action_type == action_type,
                    Approval.auto_approved.is_(True),
                    Approval.created_at >= day_start,
                )
            )
            or 0
        )
        if used_today < standing_rule_daily_limit:
            auto_approved = True
            status = "APPROVED"
            decided_by = "standing_rule"
            decided_at = now

    approval = Approval(
        task_id=task_id,
        batch_id=batch_id,
        action_type=action_type,
        recipient=recipient,
        account=account,
        estimated_cost_usd=estimated_cost_usd,
        reason=reason,
        evidence_json=evidence or {},
        payload_json=payload,
        payload_hash=payload_hash,
        status=status,
        auto_approved=auto_approved,
        decided_by=decided_by,
        decided_at=decided_at,
        expires_at=now + timedelta(hours=expiry_hours),
    )
    db.add(approval)
    db.flush()
    record_audit(
        db,
        category="approval",
        action="approval_auto_approved" if auto_approved else "approval_created",
        actor=actor,
        target_type="approval",
        target_id=approval.id,
        details={
            "task_id": task_id,
            "action_type": action_type,
            "payload_hash": payload_hash,
            "recipient": recipient,
        },
    )
    return approval


def _check_not_expired(db: Session, approval: Approval) -> None:
    if approval.status == "PENDING" and approval.expires_at <= utcnow():
        approval.status = "EXPIRED"
        db.flush()
        record_audit(
            db,
            category="approval",
            action="approval_expired",
            actor="system",
            target_type="approval",
            target_id=approval.id,
        )
    if approval.status == "EXPIRED":
        raise ApprovalError("Approval has expired; expiry never means yes.")


def approve(
    db: Session,
    approval_id: str,
    *,
    operator: str,
    note: str = "",
) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise ApprovalError(f"Approval '{approval_id}' not found.")
    _check_not_expired(db, approval)
    if approval.status != "PENDING":
        raise ApprovalError(
            f"Approval '{approval_id}' is in status '{approval.status}', not PENDING."
        )
    approval.status = "APPROVED"
    approval.decided_by = operator
    approval.decision_note = note
    approval.decided_at = utcnow()
    db.flush()
    record_audit(
        db,
        category="approval",
        action="approval_approved",
        actor=operator,
        target_type="approval",
        target_id=approval.id,
        details={"payload_hash": approval.payload_hash, "note": note},
    )
    return approval


def reject(
    db: Session,
    approval_id: str,
    *,
    operator: str,
    note: str = "",
) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise ApprovalError(f"Approval '{approval_id}' not found.")
    _check_not_expired(db, approval)
    if approval.status != "PENDING":
        raise ApprovalError(
            f"Approval '{approval_id}' is in status '{approval.status}', not PENDING."
        )
    approval.status = "REJECTED"
    approval.decided_by = operator
    approval.decision_note = note
    approval.decided_at = utcnow()
    db.flush()
    record_audit(
        db,
        category="approval",
        action="approval_rejected",
        actor=operator,
        target_type="approval",
        target_id=approval.id,
        details={"note": note},
    )
    return approval


def edit_approval_payload(
    db: Session,
    approval_id: str,
    *,
    new_payload: dict[str, Any],
    operator: str,
) -> Approval:
    """Edit payload and re-bind hash; resets any prior APPROVED status back to PENDING."""
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise ApprovalError(f"Approval '{approval_id}' not found.")
    _check_not_expired(db, approval)
    if approval.status not in {"PENDING", "APPROVED"}:
        raise ApprovalError(f"Cannot edit approval in status '{approval.status}'.")

    new_hash = canonical_payload_hash(new_payload)
    if new_hash != approval.payload_hash:
        approval.payload_json = new_payload
        approval.payload_hash = new_hash
        approval.status = "PENDING"
        approval.auto_approved = False
        approval.decided_by = None
        approval.decided_at = None
        db.flush()
        record_audit(
            db,
            category="approval",
            action="approval_payload_changed_reset",
            actor=operator,
            target_type="approval",
            target_id=approval.id,
            details={"new_payload_hash": new_hash},
        )
    return approval


def approve_batch_selected(
    db: Session,
    *,
    approval_ids: list[str],
    operator: str,
    note: str = "",
) -> list[Approval]:
    """Approve only the operator-selected items of a batch."""
    results: list[Approval] = []
    for aid in approval_ids:
        results.append(approve(db, aid, operator=operator, note=note))
    return results


def verify_approval_for_payload(
    db: Session,
    *,
    approval_id: str | None,
    payload: dict[str, Any],
) -> Approval:
    """Ensure approval exists, is APPROVED, is unexpired, and matches payload hash."""
    if not approval_id:
        raise ApprovalError("Approved record is required before executing an external action.")
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise ApprovalError(f"Approval '{approval_id}' not found.")
    _check_not_expired(db, approval)
    if approval.status != "APPROVED":
        raise ApprovalError(f"Approval '{approval_id}' is '{approval.status}', not APPROVED.")
    expected_hash = canonical_payload_hash(payload)
    if approval.payload_hash != expected_hash:
        raise ApprovalError(
            "Payload hash mismatch: content changed after approval. Request a new approval."
        )
    return approval
