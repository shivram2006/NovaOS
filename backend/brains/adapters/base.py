"""Provider adapter interface for BrainGateway."""

from __future__ import annotations

from typing import Protocol

from backend.brains.types import AdapterResult, BrainRequest


class BrainAdapter(Protocol):
    provider_id: str

    def generate(
        self,
        *,
        model_name: str,
        request: BrainRequest,
        timeout_seconds: float = 30.0,
    ) -> AdapterResult: ...
