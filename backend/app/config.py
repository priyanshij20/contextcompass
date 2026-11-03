"""Explicit opt-in keeps deterministic HCI pilots reproducible."""
from __future__ import annotations

import math
import os

from .engine import ContextEngine
from .intelligence import Intelligence
from .intelligence.provider import OpenAIStructuredLLM


def create_engine() -> ContextEngine:
    mode = os.getenv("CONTEXTCOMPASS_ENGINE", "deterministic").strip().lower()
    if mode == "deterministic":
        return ContextEngine()
    if mode != "llm":
        raise ValueError("CONTEXTCOMPASS_ENGINE must be deterministic or llm")
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "").strip()
    if not key or not model:
        raise ValueError("LLM mode requires OPENAI_API_KEY and OPENAI_MODEL")
    timeout = float(os.getenv("CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS", "60"))
    tokens = int(os.getenv("CONTEXTCOMPASS_LLM_MAX_OUTPUT_TOKENS", "4096"))
    if not math.isfinite(timeout) or timeout <= 0 or tokens <= 0:
        raise ValueError("LLM timeout and output-token limit must be positive finite numbers")
    return ContextEngine(Intelligence(OpenAIStructuredLLM(
        model=model, api_key=key, timeout=timeout, max_output_tokens=tokens,
    )))
