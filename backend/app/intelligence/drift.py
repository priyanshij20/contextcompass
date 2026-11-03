"""Compare new evidence with the ledger without accepting changes for the user."""
from __future__ import annotations

from ..models import ContextItem, ContextStatus, Message
from .provider import IntelligenceError, StructuredLLM
from .schemas import ContextCandidate, DriftResult

INSTRUCTIONS = """
Compare extracted candidates with the existing ledger for the same topic, entity,
time, and scope. A match means a candidate merely restates equivalent context.
A proposal means new user evidence explicitly contradicts, revises, or implicitly
invalidates an earlier item. For example, employer reimbursement can invalidate
a budget that included lodging even when the amount is unchanged. Distinguish
unrelated new facts, compatible additions, questions, hypothetical alternatives,
and negated changes from actual drift. Do not flag them as revisions.
Return existing context IDs and zero-based candidate indices only. A candidate
can revise several existing items, but cannot be both a match and a proposal.
Each old context item can have at most one proposal. Preserve unaffected parts of
the old statement in proposed_statement. Include a concrete rationale and lower
confidence when a change is only implied. This is a proposal for user review;
never silently supersede context or decide whether the user should accept it.
"""


class DriftDetector:
    def __init__(self, llm: StructuredLLM) -> None:
        self.llm = llm

    def detect(self, trigger: Message, candidates: list[ContextCandidate],
               context: list[ContextItem]) -> DriftResult:
        existing = {c.id: c for c in context if c.status != ContextStatus.superseded}
        if not candidates or not existing:
            return DriftResult(matches=[], proposals=[])
        result = self.llm.generate(
            task="drift_detection", instructions=INSTRUCTIONS,
            payload={"trigger": trigger.model_dump(mode="json"),
                     "candidates": [c.model_dump(mode="json") for c in candidates],
                     "ledger": [c.model_dump(mode="json") for c in existing.values()]},
            response_model=DriftResult,
        )
        proposed_ids: set[str] = set()
        matched_indices = {m.candidate_index for m in result.matches}
        for relation in [*result.matches, *result.proposals]:
            if relation.context_id not in existing or relation.candidate_index >= len(candidates):
                raise IntelligenceError("The proposed context change could not be verified. Please retry.")
        for proposal in result.proposals:
            if proposal.context_id in proposed_ids or proposal.candidate_index in matched_indices:
                raise IntelligenceError("The model proposed conflicting context changes. Please retry.")
            if proposal.proposed_statement.casefold() == existing[proposal.context_id].statement.casefold():
                raise IntelligenceError("The proposed update did not change the context. Please retry.")
            proposed_ids.add(proposal.context_id)
        return result
