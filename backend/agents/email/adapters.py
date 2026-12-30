"""Official Gmail (first) and Outlook Graph Mail API adapters (Parts H0 & H8).

Official docs checked 2026-12-30:
- Gmail REST API: https://developers.google.com/workspace/gmail/api/reference/rest
- Gmail OAuth scopes: https://developers.google.com/workspace/gmail/api/auth/scopes
- Microsoft Graph Mail API: https://learn.microsoft.com/en-us/graph/api/resources/mail-api-overview

Least-privilege scope policy (Part H8):
- Request read & draft scopes first (`gmail.readonly` + `gmail.compose` / `Mail.Read` +
  `Mail.ReadWrite`).
- Request send scope (`gmail.send` / `Mail.Send`) ONLY when an approved send executes.
- Missing credentials mark the adapter `AWAITING_CONFIGURATION` without network calls.
"""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from typing import Any

import httpx

GMAIL_READ_DRAFT_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
)
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"

OUTLOOK_READ_DRAFT_SCOPES: tuple[str, ...] = ("Mail.Read", "Mail.ReadWrite")
OUTLOOK_SEND_SCOPE = "Mail.Send"


@dataclass(frozen=True)
class EmailProviderStatus:
    provider: str
    configured: bool
    status: str
    missing_env: list[str]
    default_scopes: list[str]
    send_scope: str


def get_email_providers_status() -> list[EmailProviderStatus]:
    gmail_missing = [
        k for k in ("GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET") if not os.getenv(k, "").strip()
    ]
    outlook_missing = [
        k for k in ("OUTLOOK_CLIENT_ID", "OUTLOOK_CLIENT_SECRET") if not os.getenv(k, "").strip()
    ]
    return [
        EmailProviderStatus(
            provider="gmail",
            configured=len(gmail_missing) == 0,
            status="CONFIGURED" if not gmail_missing else "AWAITING_CONFIGURATION",
            missing_env=gmail_missing,
            default_scopes=list(GMAIL_READ_DRAFT_SCOPES),
            send_scope=GMAIL_SEND_SCOPE,
        ),
        EmailProviderStatus(
            provider="outlook",
            configured=len(outlook_missing) == 0,
            status="CONFIGURED" if not outlook_missing else "AWAITING_CONFIGURATION",
            missing_env=outlook_missing,
            default_scopes=list(OUTLOOK_READ_DRAFT_SCOPES),
            send_scope=OUTLOOK_SEND_SCOPE,
        ),
    ]


def _build_rfc2822_raw(to: str, subject: str, body: str, idempotency_key: str = "") -> str:
    msg = StdEmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if idempotency_key:
        msg["X-NovaOS-Idempotency-Key"] = idempotency_key
    msg.set_content(body)
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


class GmailAdapter:
    """Thin adapter for the official Gmail REST API (`gmail.googleapis.com`)."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = (
            access_token if access_token is not None else os.getenv("GMAIL_ACCESS_TOKEN", "")
        ).strip()
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._token)

    @staticmethod
    def requested_scopes(*, include_send: bool = False) -> list[str]:
        scopes = list(GMAIL_READ_DRAFT_SCOPES)
        if include_send:
            scopes.append(GMAIL_SEND_SCOPE)
        return scopes

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        if not self.is_configured:
            return {"status": "AWAITING_CONFIGURATION", "provider": "gmail"}
        raw = _build_rfc2822_raw(to, subject, body)
        with httpx.Client(timeout=15.0, transport=self._transport) as client:
            resp = client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/drafts",
                headers={"Authorization": f"Bearer {self._token}"},
                json={"message": {"raw": raw}},
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        return {"draft_id": str(data.get("id", "")), "raw": data}

    def send_message(
        self, *, to: str, subject: str, body: str, idempotency_key: str
    ) -> dict[str, Any]:
        if not self.is_configured:
            return {"status": "AWAITING_CONFIGURATION", "provider": "gmail"}
        raw = _build_rfc2822_raw(to, subject, body, idempotency_key=idempotency_key)
        with httpx.Client(timeout=15.0, transport=self._transport) as client:
            resp = client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers={"Authorization": f"Bearer {self._token}"},
                json={"raw": raw},
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        return {"receipt_id": str(data.get("id", "")), "raw": data}


class OutlookAdapter:
    """Thin adapter for the official Microsoft Graph Mail API."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = (
            access_token if access_token is not None else os.getenv("OUTLOOK_ACCESS_TOKEN", "")
        ).strip()
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._token)

    @staticmethod
    def requested_scopes(*, include_send: bool = False) -> list[str]:
        scopes = list(OUTLOOK_READ_DRAFT_SCOPES)
        if include_send:
            scopes.append(OUTLOOK_SEND_SCOPE)
        return scopes

    def create_draft(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        if not self.is_configured:
            return {"status": "AWAITING_CONFIGURATION", "provider": "outlook"}
        with httpx.Client(timeout=15.0, transport=self._transport) as client:
            resp = client.post(
                "https://graph.microsoft.com/v1.0/me/messages",
                headers={"Authorization": f"Bearer {self._token}"},
                json={
                    "subject": subject,
                    "body": {"contentType": "Text", "content": body},
                    "toRecipients": [{"emailAddress": {"address": to}}],
                },
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        return {"draft_id": str(data.get("id", "")), "raw": data}

    def send_message(
        self, *, to: str, subject: str, body: str, idempotency_key: str
    ) -> dict[str, Any]:
        if not self.is_configured:
            return {"status": "AWAITING_CONFIGURATION", "provider": "outlook"}
        with httpx.Client(timeout=15.0, transport=self._transport) as client:
            resp = client.post(
                "https://graph.microsoft.com/v1.0/me/sendMail",
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "X-Idempotency-Key": idempotency_key,
                },
                json={
                    "message": {
                        "subject": subject,
                        "body": {"contentType": "Text", "content": body},
                        "toRecipients": [{"emailAddress": {"address": to}}],
                    },
                    "saveToSentItems": True,
                },
            )
            resp.raise_for_status()
        return {"receipt_id": f"outlook:{idempotency_key[:16]}", "status": "accepted"}
