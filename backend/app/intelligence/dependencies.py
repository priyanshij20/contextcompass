"""Model-assisted direct edges plus deterministic transitive impact propagation."""
from __future__ import annotations

from uuid import uuid4

from ..models import AppState, Dependency, Message
from .provider import IntelligenceError, StructuredLLM
from .schemas import TraceResult

INSTRUCTIONS = """
Trace what target_output actually relies on. A context link means changing that
ledger item could materially change the output's reasoning, advice, or result.
A message link means the output reuses a conclusion or recommendation from a
PRIOR assistant output. Classify EVERY link as relies_on, discusses, or revises:
- relies_on: the output actually uses this premise to make an actionable
  recommendation or reach a conclusion; changing it would change that advice.
- discusses: acknowledges, quotes, questions, or conditionally explores context
  without adopting it. Describing a pending budget update is discussion.
- revises: rejects or replaces an earlier premise or recommendation. Saying a
  prior hotel cap no longer applies revises it; it does not rely on that cap.
Topic overlap and statements about the review workflow are not reliance.
Cite a verbatim evidence excerpt from target_output for every link. Return only
supplied context IDs and earlier assistant message IDs. For a message link,
dependency_ids must select only the supplied prior_dependencies for THAT parent
message which are actually reused. Reusing budget advice must not inherit an
unrelated location or amenities assumption from the same earlier answer. Use an
empty dependency_ids list when none of the parent's known premises is reused.
Use strong for necessary or explicit reliance, possible for plausible partial
reliance. Give a short output label and a concrete rationale. Record all material
dependencies, including AI assumptions and indirect reliance on earlier outputs.
An empty result is correct for greetings or outputs with no material dependency.
"""


class DependencyTracer:
    def __init__(self, llm: StructuredLLM) -> None:
        self.llm = llm

    def trace(self, target: Message, state: AppState) -> list[Dependency]:
        context = {c.id: c for c in state.context if c.source_turn <= target.turn}
        prior = {m.id: m for m in state.messages
                 if m.role == "assistant" and m.turn < target.turn}
        parent_dependencies = {d.id: d for d in state.dependencies
                               if d.message_id in prior and d.context_id in context}
        if not context and not prior:
            return []
        result = self.llm.generate(
            task="dependency_tracing", instructions=INSTRUCTIONS,
            payload={"target_output": target.model_dump(mode="json"),
                     "ledger": [c.model_dump(mode="json") for c in context.values()],
                     "prior_outputs": [m.model_dump(mode="json") for m in prior.values()],
                     "prior_dependencies": [d.model_dump(mode="json") for d in parent_dependencies.values()],
                     "context_changes": [e.model_dump(mode="json") for e in state.drift_events
                                         if e.trigger_turn < target.turn]},
            response_model=TraceResult,
        )
        edges: dict[str, Dependency] = {}

        def add(context_id: str, label: str, strength: str, rationale: str) -> None:
            old = edges.get(context_id)
            if old is None or (old.strength == "possible" and strength == "strong"):
                edges[context_id] = Dependency(
                    id=f"dep_{uuid4().hex[:8]}", context_id=context_id,
                    message_id=target.id, label=label, strength=strength, rationale=rationale,
                )

        for link in result.context_links:
            if link.context_id not in context or link.evidence not in target.text:
                raise IntelligenceError("The affected-output analysis could not be verified. Please retry.")
            if link.relation == "relies_on":
                add(link.context_id, link.label, link.strength, link.rationale)
        for link in result.message_links:
            if link.message_id not in prior or link.evidence not in target.text:
                raise IntelligenceError("The link to an earlier answer could not be verified. Please retry.")
            for dependency_id in link.dependency_ids:
                parent = parent_dependencies.get(dependency_id)
                if parent is None or parent.message_id != link.message_id:
                    raise IntelligenceError("The reused assumptions from an earlier answer could not be verified. Please retry.")
                if link.relation != "relies_on":
                    continue
                # Inherit only selected premises, preserving the weakest strength.
                strength = "strong" if parent.strength == link.strength == "strong" else "possible"
                add(parent.context_id, link.label, strength,
                    f"Via turn {prior[link.message_id].turn}: {link.rationale} {parent.rationale}")
        return list(edges.values())
