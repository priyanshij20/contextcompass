"""Explicit opt-in keeps deterministic HCI pilots reproducible."""
from __future__ import annotations

import math
import os

from .engine import ContextEngine
from .intelligence import Intelligence
from .intelligence.anthropic_provider import AnthropicStructuredLLM
from .intelligence.provider import OpenAIStructuredLLM


def create_engine() -> ContextEngine:
    mode = os.getenv("CONTEXTCOMPASS_ENGINE", "deterministic").strip().lower()
    if mode == "deterministic":
        return ContextEngine()
    if mode != "llm":
        raise ValueError("CONTEXTCOMPASS_ENGINE must be deterministic or llm")
    provider = os.getenv("CONTEXTCOMPASS_LLM_PROVIDER", "openai").strip().lower()
    if provider == "openai":
        adapter = OpenAIStructuredLLM
        key_name, model_name = "OPENAI_API_KEY", "OPENAI_MODEL"
    elif provider == "anthropic":
        adapter = AnthropicStructuredLLM
        key_name, model_name = "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"
    else:
        raise ValueError("CONTEXTCOMPASS_LLM_PROVIDER must be openai or anthropic")
    key = os.getenv(key_name, "").strip()
    model = os.getenv(model_name, "").strip()
    if not key or not model:
        raise ValueError(f"{provider} LLM mode requires {key_name} and {model_name}")
    timeout = float(os.getenv("CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS", "60"))
    tokens = int(os.getenv("CONTEXTCOMPASS_LLM_MAX_OUTPUT_TOKENS", "4096"))
    if not math.isfinite(timeout) or timeout <= 0 or tokens <= 0:
        raise ValueError("LLM timeout and output-token limit must be positive finite numbers")
    return ContextEngine(Intelligence(adapter(
        model=model, api_key=key, timeout=timeout, max_output_tokens=tokens,
    )))
