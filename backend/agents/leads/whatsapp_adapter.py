"""Official WhatsApp Business Cloud API adapter (Part H0 & H7).

Official docs checked 2026-12-30:
- Cloud API Messages endpoint: https://developers.facebook.com/docs/whatsapp/cloud-api/messages
- Business Messaging Policy: https://business.whatsapp.com/policy

Only sends to contacts with recorded explicit opt-in (`whatsapp_opt_in=True`).
When `WHATSAPP_ACCESS_TOKEN` or `WHATSAPP_PHONE_NUMBER_ID` is absent, reports
`AWAITING_CONFIGURATION` without making any network request.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx

from backend.core.errors import LedgerError


@dataclass(frozen=True)
class WhatsAppStatus:
    configured: bool
    status: str
    missing_env: list[str]


def get_whatsapp_status() -> WhatsAppStatus:
    missing: list[str] = []
    if not os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip():
        missing.append("WHATSAPP_ACCESS_TOKEN")
    if not os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip():
        missing.append("WHATSAPP_PHONE_NUMBER_ID")
    return WhatsAppStatus(
        configured=len(missing) == 0,
        status="CONFIGURED" if len(missing) == 0 else "AWAITING_CONFIGURATION",
        missing_env=missing,
    )


class WhatsAppCloudAdapter:
    """Thin adapter for Meta's official WhatsApp Business Cloud API."""

    def __init__(
        self,
        *,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        api_version: str = "v21.0",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._token = (
            access_token if access_token is not None else os.getenv("WHATSAPP_ACCESS_TOKEN", "")
        ).strip()
        self._phone_number_id = (
            phone_number_id
            if phone_number_id is not None
            else os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
        ).strip()
        self._api_version = api_version
        self._transport = transport

    @property
    def is_configured(self) -> bool:
        return bool(self._token and self._phone_number_id)

    def send_text_message(
        self,
        *,
        to_e164: str,
        body: str,
        whatsapp_opt_in: bool,
        idempotency_key: str,
    ) -> dict[str, Any]:
        """Send one approved WhatsApp text message via Cloud API (opt-in mandatory)."""
        if not whatsapp_opt_in:
            raise LedgerError("WhatsApp Cloud API refused: whatsapp_opt_in is False.")
        if not self.is_configured:
            return {
                "status": "AWAITING_CONFIGURATION",
                "message": "Set WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID.",
            }
        url = (
            f"https://graph.facebook.com/{self._api_version}"
            f"/{self._phone_number_id}/messages"
        )
        payload = {
            "messaging_product": "whatsapp",
            "to": to_e164.lstrip("+"),
            "type": "text",
            "text": {"body": body},
        }
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "X-Idempotency-Key": idempotency_key,
        }
        with httpx.Client(timeout=15.0, transport=self._transport) as client:
            resp = client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        messages = data.get("messages") or []
        msg_id = str(messages[0].get("id", "")) if messages else ""
        return {"receipt_id": msg_id, "raw": data}
