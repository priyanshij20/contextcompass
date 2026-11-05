"""Internal model contracts. The public HCI/API models remain in app.models."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..models import ContextKind

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Confidence = Annotated[float, Field(ge=0, le=1)]
Relation = Literal["relies_on", "discusses", "revises"]


class StructuredModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContextCandidate(StructuredModel):
    kind: ContextKind
    statement: Text
    evidence: Text
    confidence: Confidence


class ExtractionResult(StructuredModel):
    items: list[ContextCandidate]


class ContextMatch(StructuredModel):
    candidate_index: int = Field(ge=0)
    context_id: Text


class DriftProposal(ContextMatch):
    proposed_statement: Text
    rationale: Text
    confidence: Confidence


class DriftResult(StructuredModel):
    matches: list[ContextMatch]
    proposals: list[DriftProposal]


class ContextLink(StructuredModel):
    context_id: Text
    relation: Relation
    label: Text
    strength: Literal["strong", "possible"]
    rationale: Text
    evidence: Text


class MessageLink(StructuredModel):
    message_id: Text
    relation: Relation
    dependency_ids: list[Text]
    label: Text
    strength: Literal["strong", "possible"]
    rationale: Text
    evidence: Text


class TraceResult(StructuredModel):
    context_links: list[ContextLink]
    message_links: list[MessageLink]


class AssistantReply(StructuredModel):
    text: Text
