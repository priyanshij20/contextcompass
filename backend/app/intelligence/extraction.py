"""Extract atomic context with evidence bound to the actual source message."""
from __future__ import annotations

from ..models import ContextItem, ContextKind, Message
from .provider import IntelligenceError, StructuredLLM
from .schemas import ExtractionResult

INSTRUCTIONS = """
Extract durable conversational context from source_message only. Use history to
resolve references, but quote evidence verbatim from source_message. Split goals,
constraints, preferences, assumptions, and decisions into atomic statements.
Preserve scope, amounts, units, negation, and uncertainty. A question, hypothetical,
quoted claim, or rejected suggestion is not a new commitment. Do not invent facts.
For a user message extract stated context and clearly implied assumptions, with
lower confidence for inference. For an assistant message extract only NEW AI
assumptions or decisions; never turn AI suggestions into user constraints or
repeat facts already in the ledger. Return an empty items list when appropriate.
Do not assign IDs, source turns, origin, or status: the application owns those.
"""


class ContextExtractor:
    def __init__(self, llm: StructuredLLM) -> None:
        self.llm = llm

    def extract(self, message: Message, history: list[Message],
                context: list[ContextItem]) -> ExtractionResult:
        result = self.llm.generate(
            task="context_extraction", instructions=INSTRUCTIONS,
            payload={"source_message": message.model_dump(mode="json"),
                     "history": [m.model_dump(mode="json") for m in history],
                     "ledger": [c.model_dump(mode="json") for c in context]},
            response_model=ExtractionResult,
        )
        for item in result.items:
            if item.evidence not in message.text:
                raise IntelligenceError("The extracted context could not be verified against this message. Please retry.")
            if message.role == "assistant" and item.kind not in (
                ContextKind.assumption, ContextKind.decision,
            ):
                raise IntelligenceError("The assistant's context was not classified correctly. Please retry.")
        return result
