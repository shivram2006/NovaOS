"""OpenAI-compatible chat completions adapter (OpenAI, Gemini AI Studio, xAI, custom).

Official docs checked: 2026-12-30
- OpenAI: https://platform.openai.com/docs/api-reference/chat (`POST /v1/chat/completions`)
  Data usage: https://openai.com/policies/api-data-usage-policies/ (API data not trained on)
- Gemini OpenAI compatibility: https://ai.google.dev/gemini-api/docs/openai
  Base URL: https://generativelanguage.googleapis.com/v1beta/openai/
  Note: Gemini free tier terms allow training & human review on unpaid requests.
"""

from __future__ import annotations

from typing import Any

import httpx

from backend.brains.types import (
    AdapterResult,
    BrainRequest,
    ProviderQuotaExhaustedError,
    ProviderRateLimitError,
    ProviderTransientError,
)


def _parse_retry_after(headers: httpx.Headers) -> int:
    raw = headers.get("Retry-After")
    if raw and raw.isdigit():
        return max(1, int(raw))
    return 60


class OpenAICompatAdapter:
    """Adapter for `/chat/completions` endpoints."""

    def __init__(
        self,
        *,
        provider_id: str,
        base_url: str,
        api_key: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider_id = provider_id
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._transport = transport

    def generate(
        self,
        *,
        model_name: str,
        request: BrainRequest,
        timeout_seconds: float = 30.0,
    ) -> AdapterResult:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": request.system_prefix},
                {"role": "user", "content": request.user_content},
            ],
            "temperature": request.temperature,
            "max_tokens": request.max_output_tokens,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        url = f"{self.base_url}/chat/completions"
        try:
            with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
                resp = client.post(url, json=payload, headers=headers)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderTransientError(f"{self.provider_id} network error: {exc}") from exc

        body_lower = resp.text.lower()
        if resp.status_code == 429:
            if "insufficient_quota" in body_lower or "quota" in body_lower:
                raise ProviderQuotaExhaustedError(
                    f"{self.provider_id} quota exhausted (HTTP 429)."
                )
            raise ProviderRateLimitError(
                f"{self.provider_id} rate limited (HTTP 429).",
                retry_after_seconds=_parse_retry_after(resp.headers),
            )
        if resp.status_code == 402:
            raise ProviderQuotaExhaustedError(
                f"{self.provider_id} payment/quota required (HTTP 402)."
            )
        if resp.status_code >= 500:
            raise ProviderTransientError(
                f"{self.provider_id} server error (HTTP {resp.status_code})."
            )
        if resp.status_code >= 400:
            raise ProviderTransientError(
                f"{self.provider_id} request failed (HTTP {resp.status_code})."
            )

        data = resp.json()
        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            message = choices[0].get("message") or {}
            text = str(message.get("content") or "")
        usage = data.get("usage") or {}
        return AdapterResult(
            text=text,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            raw_metadata={"finish_reason": choices[0].get("finish_reason") if choices else None},
        )
