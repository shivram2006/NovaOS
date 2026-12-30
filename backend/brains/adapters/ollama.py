"""Ollama adapter supporting both local server and Ollama Cloud backup.

Official docs checked: 2026-12-30
- Local API: https://github.com/ollama/ollama/blob/main/docs/api.md (`POST /api/chat`)
- Cloud API: https://ollama.com/blog/cloud-models (`POST https://ollama.com/api/chat`, Bearer key)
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


class OllamaAdapter:
    """Adapter for local Ollama (`127.0.0.1:11434`) or Ollama Cloud (`ollama.com`)."""

    def __init__(
        self,
        *,
        provider_id: str,
        base_url: str,
        api_key: str | None = None,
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
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": request.system_prefix},
                {"role": "user", "content": request.user_content},
            ],
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_output_tokens,
            },
        }
        if request.json_mode:
            payload["format"] = "json"

        url = f"{self.base_url}/api/chat"
        try:
            with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
                resp = client.post(url, json=payload, headers=headers)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise ProviderTransientError(f"{self.provider_id} network error: {exc}") from exc

        if resp.status_code == 429:
            raise ProviderRateLimitError(
                f"{self.provider_id} rate limited (HTTP 429).",
                retry_after_seconds=_parse_retry_after(resp.headers),
            )
        if resp.status_code == 402 or "quota" in resp.text.lower():
            raise ProviderQuotaExhaustedError(
                f"{self.provider_id} quota exhausted (HTTP {resp.status_code})."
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
        msg = data.get("message") if isinstance(data, dict) else {}
        text = str(msg.get("content", "")) if isinstance(msg, dict) else ""
        prompt_tokens = int(data.get("prompt_eval_count") or 0)
        completion_tokens = int(data.get("eval_count") or 0)
        return AdapterResult(
            text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw_metadata={"done_reason": data.get("done_reason")},
        )
