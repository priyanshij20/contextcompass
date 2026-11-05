"""Claude Messages API adapter for the shared structured-inference interface."""
from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from .provider import DATA_BOUNDARY, IntelligenceError, T


class AnthropicStructuredLLM:
    def __init__(self, *, model: str, api_key: str, timeout: float = 60,
                 max_output_tokens: int = 4096) -> None:
        from anthropic import Anthropic

        self.model = model
        self.max_output_tokens = max_output_tokens
        self.client = Anthropic(api_key=api_key, timeout=timeout, max_retries=1)

    def generate(self, *, task: str, instructions: str, payload: dict[str, Any],
                 response_model: type[T]) -> T:
        from anthropic import AnthropicError

        try:
            response = self.client.messages.parse(
                model=self.model,
                system=instructions + DATA_BOUNDARY,
                messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                output_format=response_model,
                max_tokens=self.max_output_tokens,
            )
            if response.stop_reason != "end_turn" or response.parsed_output is None:
                raise IntelligenceError("The model declined or did not finish the request. Please retry.")
            return response_model.model_validate(response.parsed_output)
        except IntelligenceError:
            raise
        except (AnthropicError, ValidationError, ValueError) as exc:
            raise IntelligenceError("The model request failed. Please retry.") from exc
