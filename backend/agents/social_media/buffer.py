"""Buffer GraphQL API & optional Meta Instagram adapters (Part H0 & H2).

Official docs checked: 2026-12-30
- Buffer GraphQL API: https://developers.buffer.com/ (`POST https://api.buffer.com`, Bearer key)
  Limits: Free 150 req/15m (600/day), Essentials 450/15m, Team 1500/15m.
- Meta Graph API: https://developers.facebook.com/docs/instagram-api/guides/content-publishing
  Limits: 100 API-published posts per rolling 24h window.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

BUFFER_GRAPHQL_URL = "https://api.buffer.com"
META_GRAPH_BASE = "https://graph.facebook.com/v21.0"


@dataclass(frozen=True)
class DraftReceipt:
    post_id: str
    url: str
    provider: str


class BufferAdapter:
    """Official Buffer GraphQL API adapter for creating draft/scheduled social posts."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = (
            access_token
            if access_token is not None
            else os.getenv("BUFFER_ACCESS_TOKEN", "").strip()
        )
        self._transport = transport

    @property
    def status(self) -> str:
        return "READY" if self._token else "AWAITING_CONFIGURATION"

    def create_draft_post(
        self,
        *,
        channel_id: str,
        text: str,
        timeout_seconds: float = 15.0,
    ) -> DraftReceipt:
        if not self._token:
            raise RuntimeError("BUFFER_ACCESS_TOKEN is not configured (AWAITING_CONFIGURATION).")
        gql: dict[str, Any] = {
            "query": (
                "mutation CreatePost($input: CreatePostInput!) { "
                "createPost(input: $input) { post { id externalLink status } } }"
            ),
            "variables": {
                "input": {
                    "channelId": channel_id,
                    "text": text,
                    "mode": "addToQueue",
                    "saveToDraft": True,
                }
            },
        }
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
            resp = client.post(BUFFER_GRAPHQL_URL, json=gql, headers=headers)
            resp.raise_for_status()
            payload = resp.json()

        post = ((payload.get("data") or {}).get("createPost") or {}).get("post") or {}
        post_id = str(post.get("id") or "")
        if not post_id:
            raise RuntimeError("Buffer API did not return a post ID.")
        return DraftReceipt(
            post_id=post_id,
            url=str(post.get("externalLink") or ""),
            provider="buffer",
        )


class MetaInstagramAdapter:
    """Optional Meta Instagram Publishing adapter (AWAITING_CONFIGURATION by default)."""

    def __init__(self, *, access_token: str | None = None, ig_user_id: str | None = None) -> None:
        self._token = (
            access_token
            if access_token is not None
            else os.getenv("META_IG_ACCESS_TOKEN", "").strip()
        )
        self._ig_user_id = (
            ig_user_id if ig_user_id is not None else os.getenv("META_IG_USER_ID", "").strip()
        )

    @property
    def status(self) -> str:
        return "READY" if (self._token and self._ig_user_id) else "AWAITING_CONFIGURATION"
