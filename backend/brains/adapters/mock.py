"""Deterministic mock adapter for offline tests, chaos drills, and evals."""

from __future__ import annotations

from collections.abc import Callable

from backend.brains.types import AdapterResult, BrainRequest

MockResponder = Callable[[str, BrainRequest, int], AdapterResult]


class MockAdapter:
    """In-memory mock provider adapter that tracks call count and never uses network/quota."""

    def __init__(self, provider_id: str, responder: MockResponder) -> None:
        self.provider_id = provider_id
        self._responder = responder
        self.call_count = 0
        self.received_prompts: list[str] = []

    def generate(
        self,
        *,
        model_name: str,
        request: BrainRequest,
        timeout_seconds: float = 30.0,
    ) -> AdapterResult:
        del timeout_seconds
        self.call_count += 1
        self.received_prompts.append(request.user_content)
        return self._responder(model_name, request, self.call_count)
