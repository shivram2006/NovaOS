"""API routes for Social Media Content Factory agent (Part H2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.actions.approvals import create_approval
from backend.agents.social_media.buffer import BufferAdapter, MetaInstagramAdapter
from backend.agents.social_media.engine import (
    build_7day_calendar,
    get_brand_profile,
    render_posts,
)
from backend.api.deps import get_current_principal, get_db_session, require_owner_csrf
from backend.database.models import ContentItem
from backend.orchestration.task_engine import create_task
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/social", tags=["social"])


class GenerateCalendarBody(BaseModel):
    brand: str = "CodeSarthi"
    topics: list[str] = Field(default_factory=list)
    post_count: int = Field(default=2, ge=1, le=7)


@router.get("/platforms", response_model=list[dict[str, str]])
def social_platforms(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> list[dict[str, str]]:
    return [
        {"platform": "buffer", "mode": "Official GraphQL API", "status": BufferAdapter().status},
        {
            "platform": "meta_instagram",
            "mode": "Meta Graph API (optional)",
            "status": MetaInstagramAdapter().status,
        },
    ]


@router.post("/generate", response_model=dict[str, Any])
def generate_calendar_and_posts(
    body: GenerateCalendarBody,
    principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    brand = get_brand_profile(body.brand)
    calendar = build_7day_calendar(brand, topics=body.topics)
    rendered = render_posts(calendar, brand, count=body.post_count)

    created_items: list[str] = []
    created_approvals: list[str] = []
    rendered_by_day = {r.day_index: r for r in rendered}

    for day in calendar:
        row = ContentItem(
            brand=brand.name,
            platform="instagram",
            format=day.format,
            status="AWAITING_APPROVAL" if day.day_index in rendered_by_day else "CALENDAR_DRAFT",
            title=day.topic,
            body=day.caption,
        )
        db.add(row)
        db.flush()
        created_items.append(row.id)

        if day.day_index in rendered_by_day:
            rp = rendered_by_day[day.day_index]
            task = create_task(
                db,
                description=f"Publish {brand.name} {day.format}: {day.topic}",
                assigned_agent="social_media",
                data_class="INTERNAL",
                needs_approval=True,
                actor=principal.username,
            )
            ap = create_approval(
                db,
                task_id=task.id,
                action_type="public_post",
                recipient=f"instagram:{brand.name}",
                account="buffer",
                reason="Review rendered HTML post/carousel before Buffer draft/publish",
                payload={"content_item_id": row.id, **rp.model_dump()},
                actor=principal.username,
            )
            created_approvals.append(ap.id)

    return {
        "brand": brand.name,
        "calendar_days": len(calendar),
        "rendered_posts": [r.model_dump() for r in rendered],
        "content_item_ids": created_items,
        "approval_ids": created_approvals,
    }


@router.get("/calendar", response_model=list[dict[str, Any]])
def list_calendar(
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db_session),
) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(ContentItem).order_by(ContentItem.created_at.desc()).limit(200)
    ).all()
    return [
        {
            "id": r.id,
            "brand": r.brand,
            "platform": r.platform,
            "format": r.format,
            "status": r.status,
            "title": r.title,
            "external_post_id": r.external_post_id,
            "external_url": r.external_url,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/items/{item_id}/mark-draft", response_model=dict[str, Any])
def store_external_draft_receipt(
    item_id: str,
    body: dict[str, str],
    _principal: AuthenticatedPrincipal = Depends(require_owner_csrf),
    db: Session = Depends(get_db_session),
) -> dict[str, Any]:
    row = db.get(ContentItem, item_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Content item not found.")
    row.external_post_id = body.get("post_id", "")
    row.external_url = body.get("url", "")
    row.status = "BUFFER_DRAFT"
    db.flush()
    return {
        "id": row.id,
        "status": row.status,
        "external_post_id": row.external_post_id,
        "external_url": row.external_url,
    }
