"""Generate ordinary answers and selective repairs using the reviewed ledger."""
from __future__ import annotations

from ..models import AppState, Dependency, Message
from .provider import StructuredLLM
from .schemas import AssistantReply

INSTRUCTIONS = """
You are the conversational assistant inside ContextCompass. Answer the latest
user request using the conversation and context ledger. The ledger's active
items and explicit user review decisions govern the working context. Superseded
items are historical; questionable items are unresolved. Discuss pending changes
conditionally and invite review; never claim the user has accepted one. A
dismissed change means the user chose to retain the old context even if the
trigger message suggests otherwise. Distinguish AI assumptions from user facts.
Do not invent user preferences, numerical constraints, or prior decisions.
"""

REPAIR_INSTRUCTIONS = """
Regenerate only the selected original output using accepted context updates and
the current ledger. State briefly what changed. Preserve still-valid advice and
unrelated decisions. This repair is appended to history; do not rewrite other
answers. If another assumption remains questionable, qualify it rather than
treating its proposal as accepted. Return the repaired answer itself.
"""

ORDINARY_CHAT_INSTRUCTIONS = """
Help the user with their latest request using the supplied conversation history.
Respect explicit corrections and changes, preserve still-valid requirements,
and ask for clarification when necessary. Distinguish user facts from your own
assumptions. Do not invent user preferences, numerical constraints, or decisions.
The user has an ordinary chat interface. Do not refer to a context ledger,
automated drift alerts, context review dialogs, impact cards, or repair controls.
Respond directly to the user's task without describing internal analysis.
"""


class ConversationAssistant:
    def __init__(self, llm: StructuredLLM) -> None:
        self.llm = llm

    def reply(self, state: AppState) -> str:
        return self.llm.generate(
            task="assistant_reply", instructions=INSTRUCTIONS,
            payload=state.model_dump(mode="json"), response_model=AssistantReply,
        ).text

    def reply_chat(self, messages: list[Message]) -> str:
        # Identical generation inputs for chat and ledger baselines. Extracted
        # ledger items never feed back into this reply policy.
        return self.llm.generate(
            task="assistant_reply", instructions=ORDINARY_CHAT_INSTRUCTIONS,
            payload={"messages": [{"role": m.role, "text": m.text} for m in messages]},
            response_model=AssistantReply,
        ).text

    def repair(self, state: AppState, dependency: Dependency) -> str:
        original = next(m for m in state.messages if m.id == dependency.message_id)
        return self.llm.generate(
            task="selective_repair",
            instructions=INSTRUCTIONS + REPAIR_INSTRUCTIONS,
            payload={"state": state.model_dump(mode="json"),
                     "selected_output": original.model_dump(mode="json"),
                     "selected_dependency": dependency.model_dump(mode="json")},
            response_model=AssistantReply,
        ).text
