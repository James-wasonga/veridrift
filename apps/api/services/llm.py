"""LLM provider adapter.  Structured JSON only; no tools, no network access for the model, no secrets in prompts.

Providers
  anthropic      : Claude via the official SDK, JSON-schema structured output, prompt caching on the shared
                   evidence prefix, server-side refusal fallback, bounded timeout + SDK retries
  openai_compat  : any OpenAI-compatible endpoint (e.g. a local open-weight model server)
  mock           : deterministic test double — accepted ONLY when APP_ENV=test
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from app.config import Settings, get_settings

log = logging.getLogger("veridrift.llm")

# USD per million tokens (input, output) — Anthropic first-party list prices; override via env.
KNOWN_PRICES = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


class LLMError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass
class LLMResult:
    data: dict
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    latency_ms: int = 0
    raw_text: str = ""
    meta: dict = field(default_factory=dict)


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, s: Settings | None = None) -> float | None:
    s = s or get_settings()
    pin, pout = KNOWN_PRICES.get(model, (None, None))
    if s.llm_price_input_per_mtok is not None:
        pin = s.llm_price_input_per_mtok
    if s.llm_price_output_per_mtok is not None:
        pout = s.llm_price_output_per_mtok
    if pin is None or pout is None:
        return None
    # cache reads bill at 10% of the input rate; input_tokens from the API excludes cached reads
    return round((input_tokens * pin + cache_read * pin * 0.1 + output_tokens * pout) / 1e6, 6)


class Provider:
    name = "base"
    model = ""

    def complete_json(self, system: str, shared_context: str, task: str, schema: dict, max_tokens: int) -> LLMResult:
        raise NotImplementedError


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, s: Settings):
        import anthropic

        self._anthropic = anthropic
        self.model = s.llm_model
        self.effort = s.llm_effort
        self.fallbacks = s.llm_fallbacks
        self.client = anthropic.Anthropic(api_key=s.anthropic_api_key, timeout=s.llm_timeout_seconds, max_retries=2)

    def complete_json(self, system, shared_context, task, schema, max_tokens):
        a = self._anthropic
        params = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": [
                # identical across roles for one company -> cached prefix
                {"type": "text", "text": shared_context, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": task},
            ]}],
            output_config={"format": {"type": "json_schema", "schema": schema}, "effort": self.effort},
        )
        t0 = time.perf_counter()
        try:
            if self.fallbacks and self.model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-opus-5"):
                resp = self.client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
            else:
                resp = self.client.messages.create(**params)
        except a.AuthenticationError as e:
            raise LLMError("auth", "LLM provider rejected the credentials") from e
        except a.RateLimitError as e:
            raise LLMError("rate_limit", "LLM provider rate limit after retries") from e
        except a.APITimeoutError as e:
            raise LLMError("timeout", "LLM request timed out") from e
        except a.BadRequestError as e:
            raise LLMError("bad_request", f"LLM request rejected: {e.message}") from e
        except a.APIStatusError as e:
            raise LLMError("provider_error", f"LLM provider error {e.status_code}") from e
        except a.APIConnectionError as e:
            raise LLMError("connection", "Cannot reach LLM provider") from e
        latency = int((time.perf_counter() - t0) * 1000)
        if resp.stop_reason == "refusal":
            raise LLMError("refusal", "Model declined the request")
        if resp.stop_reason == "max_tokens":
            raise LLMError("truncated", "Model output hit max_tokens")
        text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError("invalid_json", "Model returned invalid JSON") from e
        u = resp.usage
        return LLMResult(data=data, provider=self.name, model=getattr(resp, "model", self.model), input_tokens=u.input_tokens or 0,
                         output_tokens=u.output_tokens or 0, cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                         latency_ms=latency, raw_text=text, meta={"request_id": getattr(resp, "_request_id", None)})


class OpenAICompatProvider(Provider):
    """Open-weight / local models behind an OpenAI-compatible /chat/completions endpoint."""
    name = "openai_compat"

    def __init__(self, s: Settings):
        import httpx

        self.model = s.llm_model
        self.http = httpx.Client(base_url=s.openai_base_url.rstrip("/"), timeout=s.llm_timeout_seconds,
                                 headers={"Authorization": f"Bearer {s.openai_api_key}"} if s.openai_api_key else {})

    def complete_json(self, system, shared_context, task, schema, max_tokens):
        import httpx

        body = {"model": self.model, "max_tokens": max_tokens, "temperature": 0,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": shared_context + "\n\n" + task}],
                "response_format": {"type": "json_schema", "json_schema": {"name": "output", "schema": schema}}}
        t0 = time.perf_counter()
        try:
            r = self.http.post("/chat/completions", json=body)
        except httpx.TimeoutException as e:
            raise LLMError("timeout", "LLM request timed out") from e
        except httpx.HTTPError as e:
            raise LLMError("connection", "Cannot reach LLM endpoint") from e
        if r.status_code >= 400:
            raise LLMError("provider_error", f"LLM endpoint error {r.status_code}")
        j = r.json()
        text = j["choices"][0]["message"].get("content") or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise LLMError("invalid_json", "Model returned invalid JSON") from e
        u = j.get("usage", {})
        return LLMResult(data=data, provider=self.name, model=self.model, input_tokens=u.get("prompt_tokens", 0), output_tokens=u.get("completion_tokens", 0),
                         latency_ms=int((time.perf_counter() - t0) * 1000), raw_text=text)


class MockProvider(Provider):
    """Test-only double. `responder(system, context, task, schema)` returns a dict or raises LLMError."""
    name = "mock"
    model = "mock-model"

    def __init__(self, responder: Callable[[str, str, str, dict], dict]):
        self.responder = responder
        self.calls = 0

    def complete_json(self, system, shared_context, task, schema, max_tokens):
        self.calls += 1
        data = self.responder(system, shared_context, task, schema)
        return LLMResult(data=data, provider=self.name, model=self.model, input_tokens=len(shared_context) // 4, output_tokens=200, latency_ms=1)


_override: Provider | None = None


def set_provider_override(p: Provider | None) -> None:
    """Tests only."""
    if p is not None and get_settings().app_env != "test":
        raise RuntimeError("provider override is only allowed in tests")
    global _override
    _override = p


def get_provider() -> Provider | None:
    if _override is not None:
        return _override
    s = get_settings()
    if not s.llm_configured:
        return None
    if s.llm_provider == "anthropic":
        return AnthropicProvider(s)
    if s.llm_provider == "openai_compat":
        return OpenAICompatProvider(s)
    return None
