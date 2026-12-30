"""Server-Sent Events (SSE) endpoint with reconnect and missed-event catch-up (Part I)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from backend.api.deps import get_current_principal
from backend.database.models import TaskEvent
from backend.database.session import Database
from backend.security.auth import AuthenticatedPrincipal

router = APIRouter(prefix="/api/events", tags=["events"])


def _format_sse(event_id: int, event_name: str, payload: dict[str, object]) -> str:
    return f"id: {event_id}\nevent: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"


@router.get("/stream")
async def stream_events(
    request: Request,
    last_event_id: int | None = Query(default=None),
    max_events: int | None = Query(default=None, ge=1, le=100),
    _principal: AuthenticatedPrincipal = Depends(get_current_principal),
) -> StreamingResponse:
    """Stream durable `task_events` via SSE with `Last-Event-ID` catch-up."""
    header_id = request.headers.get("Last-Event-ID")
    cursor = 0
    if last_event_id is not None:
        cursor = last_event_id
    elif header_id and header_id.isdigit():
        cursor = int(header_id)

    db: Database = request.app.state.db

    async def event_gen() -> AsyncIterator[str]:
        nonlocal cursor
        sent = 0
        idle_ticks = 0
        while True:
            if await request.is_disconnected():
                break
            rows_data: list[tuple[int, dict[str, object]]] = []
            with db.session() as session:
                rows = session.scalars(
                    select(TaskEvent)
                    .where(TaskEvent.id > cursor)
                    .order_by(TaskEvent.id.asc())
                    .limit(50)
                ).all()
                for row in rows:
                    rows_data.append(
                        (
                            row.id,
                            {
                                "id": row.id,
                                "task_id": row.task_id,
                                "event_type": row.event_type,
                                "from_status": row.from_status,
                                "to_status": row.to_status,
                                "actor": row.actor,
                                "message": row.message,
                                "created_at": row.created_at.isoformat(),
                            },
                        )
                    )

            for eid, payload in rows_data:
                cursor = eid
                sent += 1
                idle_ticks = 0
                yield _format_sse(eid, "task_event", payload)
                if max_events is not None and sent >= max_events:
                    return

            if not rows_data:
                idle_ticks += 1
                if max_events is not None and idle_ticks >= 2:
                    return
                if idle_ticks % 10 == 1:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.5)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
