"""BrainGateway — single entry point for every model call in NOVAOS (Parts E & D5).

Enforces:
- Data-class policy (`SECRET` blocked, `PERSONAL` restricted or placeholder-redacted)
- Cheapest-method routing (`local` Ollama first -> cloud backup -> mid -> strong)
- Deterministic response caching (DB-only for `PERSONAL`, never Redis/memory)
- Token & USD budgets (80% warning -> prefer cheaper tier; 100% -> pause/raise)
- Transient retries (exponential backoff + jitter, max 3 attempts)
- Rate-limit 429 cooldowns & quota failover with compact handoff
- Invalid JSON repair (1 repair attempt, then 1 stronger-model escalation)
- Full call telemetry in `llm_calls`
"""

from __future__ import annotations

import json
import logging
import os
import random
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session

from backend.brains.adapters.base import BrainAdapter
from backend.brains.adapters.ollama import OllamaAdapter
from backend.brains.adapters.openai_compat import OpenAICompatAdapter
from backend.brains.budgets import (
    check_budgets_before_call,
    estimate_tokens,
    record_budget_usage,
)
from backend.brains.cache_policy import (
    build_cache_key,
    get_cached_response,
    store_cached_response,
)
from backend.brains.privacy import assert_not_secret, redact_pii, restore_pii
from backend.brains.registry import ModelCandidate, list_candidates, load_models_config
from backend.brains.types import (
    TIER_ORDER,
    BrainRequest,
    BrainResponse,
    BudgetExceededError,
    DataClass,
    DataClassPolicyError,
    FailoverHandoff,
    InvalidModelOutputError,
    NoEligibleProviderError,
    ProviderQuotaExhaustedError,
    ProviderRateLimitError,
    ProviderTransientError,
    RouteLevel,
)
from backend.cache.base import CacheBackend
from backend.database.models import LLMCall, Provider
from backend.database.session import utcnow

logger = logging.getLogger(__name__)


def build_default_adapters() -> dict[str, BrainAdapter]:
    """Instantiate adapters for all configured providers in `config/models.yaml`."""
    cfg = load_models_config()
    adapters: dict[str, BrainAdapter] = {}
    for spec in cfg.get("providers") or []:
        pid = str(spec["id"])
        kind = str(spec.get("kind", ""))
        base_url_env = spec.get("base_url_env")
        default_url = str(spec.get("default_base_url", ""))
        base_url = (os.getenv(str(base_url_env), "").strip() if base_url_env else "") or default_url
        api_key_env = spec.get("api_key_env")
        api_key = os.getenv(str(api_key_env), "").strip() if api_key_env else ""

        if kind == "ollama_local":
            adapters[pid] = OllamaAdapter(provider_id=pid, base_url=base_url)
        elif kind == "ollama_cloud" and api_key:
            adapters[pid] = OllamaAdapter(provider_id=pid, base_url=base_url, api_key=api_key)
        elif kind == "openai_compat" and api_key:
            adapters[pid] = OpenAICompatAdapter(
                provider_id=pid, base_url=base_url, api_key=api_key
            )
    return adapters


def _estimate_cost(candidate: ModelCandidate, prompt_tokens: int, completion_tokens: int) -> float:
    if candidate.input_cost_per_1k is None or candidate.output_cost_per_1k is None:
        # Unknown cost is never guessed; free local models explicitly carry 0.0.
        return 0.0
    return (
        (prompt_tokens / 1000.0) * candidate.input_cost_per_1k
        + (completion_tokens / 1000.0) * candidate.output_cost_per_1k
    )


def _record_llm_call(
    db: Session,
    *,
    task_id: str | None,
    provider_id: str,
    model_id: str,
    route_level: str,
    prompt_tokens: int,
    completion_tokens: int,
    cost_usd: float,
    cache_hit: bool,
    status: str,
    error_text: str | None = None,
) -> None:
    db.add(
        LLMCall(
            task_id=task_id,
            provider_id=provider_id,
            model_id=model_id,
            route_level=route_level,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
            cache_hit=cache_hit,
            status=status,
            error_text=error_text,
        )
    )
    db.flush()


class BrainGateway:
    """Central gateway routing, caching, redacting, and failing over across brain adapters."""

    def __init__(
        self,
        *,
        adapters: dict[str, BrainAdapter] | None = None,
        daily_paid_limit_usd: float = 0.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.adapters: dict[str, BrainAdapter] = (
            adapters if adapters is not None else build_default_adapters()
        )
        self.daily_paid_limit_usd = daily_paid_limit_usd
        self._sleep = sleep_fn
        self.timeout_seconds = timeout_seconds

    def _select_candidates(
        self,
        db: Session,
        cache: CacheBackend,
        *,
        request: BrainRequest,
        prefer_cheaper: bool,
    ) -> tuple[list[ModelCandidate], bool]:
        """Filter and rank candidates matching capabilities, data class, and health."""
        all_candidates = list_candidates(db)
        req_caps = set(request.required_capabilities)
        capable = [
            c
            for c in all_candidates
            if c.provider_id in self.adapters
            and req_caps.issubset(set(c.capabilities))
            and not cache.is_cooling_down(c.provider_id)
        ]

        if not capable:
            return [], False

        if request.data_class == DataClass.PERSONAL:
            cleared = [c for c in capable if c.allows_personal_data]
            if not cleared:
                if request.allow_pii_redaction:
                    return self._rank(capable, request.preferred_tier, prefer_cheaper), True
                raise DataClassPolicyError(
                    "PERSONAL data refused: no enabled provider is cleared for training-free "
                    "processing. Use a local model or enable reversible PII redaction (Part E7)."
                )
            return self._rank(cleared, request.preferred_tier, prefer_cheaper), False

        return self._rank(capable, request.preferred_tier, prefer_cheaper), False

    @staticmethod
    def _rank(
        candidates: list[ModelCandidate],
        preferred_tier: str,
        prefer_cheaper: bool,
    ) -> list[ModelCandidate]:
        pref_rank = TIER_ORDER.get(preferred_tier, 0)

        def _sort_key(c: ModelCandidate) -> tuple[int, int, int]:
            c_rank = TIER_ORDER.get(c.tier, 99)
            if prefer_cheaper:
                return (0, c_rank, c.provider_priority)
            meets = 0 if c_rank >= pref_rank else 1
            return (meets, abs(c_rank - pref_rank), c.provider_priority)

        return sorted(candidates, key=_sort_key)

    def _validate_json_output(self, text: str) -> None:
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise InvalidModelOutputError(f"Invalid JSON output: {exc}") from exc

    def _update_provider_health(
        self,
        db: Session,
        cache: CacheBackend,
        *,
        provider_id: str,
        success: bool,
        error_text: str | None = None,
        cooldown_seconds: int = 0,
    ) -> None:
        row = db.get(Provider, provider_id)
        if row is not None:
            if success:
                row.last_success_at = utcnow()
                row.last_error = None
            else:
                row.last_error = error_text
                if cooldown_seconds > 0:
                    row.cooldown_until = utcnow() + timedelta(seconds=cooldown_seconds)
            db.flush()
        if cooldown_seconds > 0:
            cache.set_cooldown(provider_id, cooldown_seconds)

    def generate(
        self,
        db: Session,
        cache: CacheBackend,
        request: BrainRequest,
        *,
        handoff: FailoverHandoff | None = None,
    ) -> BrainResponse:
        """Execute a model call with policy enforcement, caching, budgets, and failover."""
        assert_not_secret(request.data_class, request.system_prefix, request.user_content)

        # Apply compact handoff if caller resumed after an earlier failure.
        effective_user = request.user_content
        if handoff is not None:
            effective_user = (
                "Resuming task from verified checkpoint (no prior chat history shared):\n"
                f"{handoff.render_prompt()}\n\nCurrent step:\n{request.user_content}"
            )
        working_req = BrainRequest(
            user_content=effective_user,
            system_prefix=request.system_prefix,
            prompt_version=request.prompt_version,
            context_version=request.context_version,
            task_id=request.task_id,
            agent_id=request.agent_id,
            required_capabilities=request.required_capabilities,
            preferred_tier=request.preferred_tier,
            data_class=request.data_class,
            deterministic=request.deterministic,
            json_mode=request.json_mode,
            max_output_tokens=request.max_output_tokens,
            temperature=request.temperature,
            allow_pii_redaction=request.allow_pii_redaction,
            estimated_input_tokens=request.estimated_input_tokens,
            metadata=request.metadata,
        )

        # Check budgets upfront (soft 80% warning switches routing to cheaper tiers).
        est_in = request.estimated_input_tokens or estimate_tokens(
            f"{working_req.system_prefix}\n{working_req.user_content}"
        )
        budget_warning = False
        prelim = check_budgets_before_call(
            db,
            estimated_tokens=est_in + working_req.max_output_tokens,
            estimated_cost_usd=0.0,
            task_id=working_req.task_id,
            agent_id=working_req.agent_id,
            provider_id="any",
            daily_paid_limit_usd=self.daily_paid_limit_usd,
        )
        budget_warning = prelim.warning_80pct

        candidates, needs_redaction = self._select_candidates(
            db,
            cache,
            request=working_req,
            prefer_cheaper=budget_warning,
        )
        if not candidates:
            raise NoEligibleProviderError(
                "No enabled, healthy provider matches required capabilities and data class."
            )

        # Cache lookup before calling any provider (deterministic calls only).
        if working_req.deterministic:
            for cand in candidates:
                ckey = build_cache_key(working_req, model_id=cand.model_id)
                cached = get_cached_response(
                    db, cache, cache_key=ckey, data_class=working_req.data_class
                )
                if cached is not None:
                    p_tok = int(cached.get("prompt_tokens", 0))
                    c_tok = int(cached.get("completion_tokens", 0))
                    _record_llm_call(
                        db,
                        task_id=working_req.task_id,
                        provider_id=cand.provider_id,
                        model_id=cand.model_id,
                        route_level=RouteLevel.CACHE.value,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        cost_usd=0.0,
                        cache_hit=True,
                        status="ok",
                    )
                    return BrainResponse(
                        text=str(cached["text"]),
                        provider_id=cand.provider_id,
                        model_id=cand.model_id,
                        route_level=RouteLevel.CACHE.value,
                        prompt_tokens=p_tok,
                        completion_tokens=c_tok,
                        cost_usd=0.0,
                        cache_hit=True,
                        budget_warning=budget_warning,
                    )

        # Optional reversible PII redaction when only non-cleared free providers are available.
        redaction_map: dict[str, str] = {}
        outbound_user = working_req.user_content
        if needs_redaction:
            red = redact_pii(outbound_user)
            outbound_user = red.text
            redaction_map = red.mapping

        last_error: Exception | None = None
        failover_used = False
        repair_attempts = 0

        for idx, cand in enumerate(candidates):
            if idx > 0:
                failover_used = True
            adapter = self.adapters[cand.provider_id]
            est_cost = _estimate_cost(cand, est_in, working_req.max_output_tokens)
            try:
                bcheck = check_budgets_before_call(
                    db,
                    estimated_tokens=est_in + working_req.max_output_tokens,
                    estimated_cost_usd=est_cost,
                    task_id=working_req.task_id,
                    agent_id=working_req.agent_id,
                    provider_id=cand.provider_id,
                    daily_paid_limit_usd=self.daily_paid_limit_usd,
                )
                budget_warning = budget_warning or bcheck.warning_80pct
            except BudgetExceededError:
                raise

            call_req = BrainRequest(
                user_content=outbound_user,
                system_prefix=working_req.system_prefix,
                prompt_version=working_req.prompt_version,
                context_version=working_req.context_version,
                task_id=working_req.task_id,
                agent_id=working_req.agent_id,
                required_capabilities=working_req.required_capabilities,
                preferred_tier=cand.tier,
                data_class=working_req.data_class,
                deterministic=working_req.deterministic,
                json_mode=working_req.json_mode,
                max_output_tokens=working_req.max_output_tokens,
                temperature=working_req.temperature,
                allow_pii_redaction=working_req.allow_pii_redaction,
            )

            try:
                result = self._call_with_retry(adapter, cand.model_name, call_req)
                text_out = result.text

                if working_req.json_mode:
                    try:
                        self._validate_json_output(text_out)
                    except InvalidModelOutputError as val_exc:
                        # One repair attempt on same model with the validation error (Part D5).
                        repair_attempts += 1
                        repair_req = BrainRequest(
                            user_content=(
                                f"{outbound_user}\n\n"
                                f"Your previous output failed JSON validation: {val_exc}\n"
                                "Return valid JSON only."
                            ),
                            system_prefix=working_req.system_prefix,
                            prompt_version=working_req.prompt_version,
                            context_version=working_req.context_version,
                            task_id=working_req.task_id,
                            agent_id=working_req.agent_id,
                            required_capabilities=working_req.required_capabilities,
                            preferred_tier=cand.tier,
                            data_class=working_req.data_class,
                            deterministic=working_req.deterministic,
                            json_mode=True,
                            max_output_tokens=working_req.max_output_tokens,
                            temperature=0.0,
                        )
                        result = self._call_with_retry(adapter, cand.model_name, repair_req)
                        text_out = result.text
                        self._validate_json_output(text_out)

                final_text = restore_pii(text_out, redaction_map) if redaction_map else text_out
                actual_cost = _estimate_cost(cand, result.prompt_tokens, result.completion_tokens)
                self._update_provider_health(db, cache, provider_id=cand.provider_id, success=True)
                record_budget_usage(
                    db,
                    tokens=result.prompt_tokens + result.completion_tokens,
                    cost_usd=actual_cost,
                    task_id=working_req.task_id,
                    agent_id=working_req.agent_id,
                    provider_id=cand.provider_id,
                )
                _record_llm_call(
                    db,
                    task_id=working_req.task_id,
                    provider_id=cand.provider_id,
                    model_id=cand.model_id,
                    route_level=cand.tier,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    cost_usd=actual_cost,
                    cache_hit=False,
                    status="ok",
                )
                if working_req.deterministic:
                    ckey = build_cache_key(working_req, model_id=cand.model_id)
                    store_cached_response(
                        db,
                        cache,
                        cache_key=ckey,
                        data_class=working_req.data_class,
                        value={
                            "text": final_text,
                            "prompt_tokens": result.prompt_tokens,
                            "completion_tokens": result.completion_tokens,
                        },
                        tokens_saved_per_hit=result.prompt_tokens + result.completion_tokens,
                    )
                return BrainResponse(
                    text=final_text,
                    provider_id=cand.provider_id,
                    model_id=cand.model_id,
                    route_level=cand.tier,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    cost_usd=actual_cost,
                    cache_hit=False,
                    budget_warning=budget_warning,
                    failover_used=failover_used,
                    repair_attempts=repair_attempts,
                    redacted_count=len(redaction_map),
                )

            except ProviderQuotaExhaustedError as exc:
                last_error = exc
                self._update_provider_health(
                    db,
                    cache,
                    provider_id=cand.provider_id,
                    success=False,
                    error_text=str(exc),
                    cooldown_seconds=3600,
                )
                _record_llm_call(
                    db,
                    task_id=working_req.task_id,
                    provider_id=cand.provider_id,
                    model_id=cand.model_id,
                    route_level=cand.tier,
                    prompt_tokens=0,
                    completion_tokens=0,
                    cost_usd=0.0,
                    cache_hit=False,
                    status="quota_exhausted",
                    error_text=str(exc),
                )
                continue

            except ProviderRateLimitError as exc:
                last_error = exc
                self._update_provider_health(
                    db,
                    cache,
                    provider_id=cand.provider_id,
                    success=False,
                    error_text=str(exc),
                    cooldown_seconds=exc.retry_after_seconds,
                )
                _record_llm_call(
                    db,
                    task_id=working_req.task_id,
                    provider_id=cand.provider_id,
                    model_id=cand.model_id,
                    route_level=cand.tier,
                    prompt_tokens=0,
                    completion_tokens=0,
                    cost_usd=0.0,
                    cache_hit=False,
                    status="rate_limited",
                    error_text=str(exc),
                )
                continue

            except (ProviderTransientError, InvalidModelOutputError) as exc:
                last_error = exc
                self._update_provider_health(
                    db,
                    cache,
                    provider_id=cand.provider_id,
                    success=False,
                    error_text=str(exc),
                )
                _record_llm_call(
                    db,
                    task_id=working_req.task_id,
                    provider_id=cand.provider_id,
                    model_id=cand.model_id,
                    route_level=cand.tier,
                    prompt_tokens=0,
                    completion_tokens=0,
                    cost_usd=0.0,
                    cache_hit=False,
                    status="error",
                    error_text=str(exc),
                )
                continue

        raise NoEligibleProviderError(
            f"All eligible providers failed. Last error: {last_error}"
        )

    def _call_with_retry(
        self,
        adapter: BrainAdapter,
        model_name: str,
        request: BrainRequest,
        max_attempts: int = 3,
    ) -> Any:
        """Retry transient network/5xx errors with exponential backoff and jitter (Part D5)."""
        last_exc: Exception | None = None
        for attempt in range(max_attempts):
            try:
                return adapter.generate(
                    model_name=model_name,
                    request=request,
                    timeout_seconds=self.timeout_seconds,
                )
            except ProviderTransientError as exc:
                last_exc = exc
                if attempt + 1 < max_attempts:
                    delay = (0.25 * (2**attempt)) + random.uniform(0.0, 0.1)  # noqa: S311
                    self._sleep(delay)
        assert last_exc is not None
        raise last_exc
