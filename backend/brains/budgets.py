"""Token and USD budget tracking with 80% warning and 100% hard pause (Part E5)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.brains.types import BudgetExceededError
from backend.database.models import Budget


@dataclass(frozen=True)
class BudgetCheckResult:
    warning_80pct: bool
    scopes_checked: list[str]


def estimate_tokens(text: str) -> int:
    """Rough conservative token estimate (~4 chars/token) used for pre-call reservations."""
    return max(1, (len(text) + 3) // 4)


def upsert_budget(
    db: Session,
    *,
    scope: str,
    scope_key: str,
    token_limit: int,
    usd_limit: float = 0.0,
) -> Budget:
    row = db.scalar(
        select(Budget).where(Budget.scope == scope, Budget.scope_key == scope_key)
    )
    if row is None:
        row = Budget(
            scope=scope,
            scope_key=scope_key,
            token_limit=token_limit,
            usd_limit=usd_limit,
            tokens_used=0,
            usd_used=0.0,
        )
        db.add(row)
    else:
        row.token_limit = token_limit
        row.usd_limit = usd_limit
    db.flush()
    return row


def check_budgets_before_call(
    db: Session,
    *,
    estimated_tokens: int,
    estimated_cost_usd: float,
    task_id: str | None,
    agent_id: str,
    provider_id: str,
    daily_paid_limit_usd: float,
) -> BudgetCheckResult:
    """Verify call fits within per-call, task, agent, day, and provider budgets."""
    if estimated_cost_usd > 0.0 and daily_paid_limit_usd <= 0.0:
        raise BudgetExceededError(
            "Paid model call blocked because NOVAOS_DAILY_PAID_LIMIT_USD is 0 (Part B3)."
        )

    scopes_to_check: list[tuple[str, str]] = [
        ("day", "today"),
        ("agent", agent_id),
        ("provider", provider_id),
    ]
    if task_id:
        scopes_to_check.append(("task", task_id))

    warning = False
    checked: list[str] = []
    for scope, key in scopes_to_check:
        row = db.scalar(select(Budget).where(Budget.scope == scope, Budget.scope_key == key))
        if row is None:
            continue
        checked.append(f"{scope}:{key}")
        if row.token_limit > 0:
            projected = row.tokens_used + estimated_tokens
            if projected > row.token_limit:
                raise BudgetExceededError(
                    f"Budget '{scope}:{key}' exceeded: {projected}/{row.token_limit} tokens."
                )
            if projected >= int(row.token_limit * 0.8):
                warning = True
        if row.usd_limit > 0.0:
            projected_usd = row.usd_used + estimated_cost_usd
            if projected_usd > row.usd_limit:
                raise BudgetExceededError(
                    f"Budget '{scope}:{key}' USD exceeded: "
                    f"${projected_usd:.4f}/${row.usd_limit:.4f}."
                )
            if projected_usd >= row.usd_limit * 0.8:
                warning = True

    return BudgetCheckResult(warning_80pct=warning, scopes_checked=checked)


def record_budget_usage(
    db: Session,
    *,
    tokens: int,
    cost_usd: float,
    task_id: str | None,
    agent_id: str,
    provider_id: str,
) -> None:
    """Reconcile actual token/cost usage across matching budget rows."""
    scopes: list[tuple[str, str]] = [
        ("day", "today"),
        ("agent", agent_id),
        ("provider", provider_id),
    ]
    if task_id:
        scopes.append(("task", task_id))
    for scope, key in scopes:
        row = db.scalar(select(Budget).where(Budget.scope == scope, Budget.scope_key == key))
        if row is not None:
            row.tokens_used += tokens
            row.usd_used += cost_usd
    db.flush()
