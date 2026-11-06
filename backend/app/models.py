from __future__ import annotations

from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


class StudyCondition(str, Enum):
    chat = "chat"
    ledger = "ledger"
    full = "full"


class ContextKind(str, Enum):
    goal = "goal"
    constraint = "constraint"
    preference = "preference"
    assumption = "assumption"
    decision = "decision"


class ContextStatus(str, Enum):
    active = "active"
    questionable = "questionable"
    superseded = "superseded"


class Message(BaseModel):
    id: str
    turn: int
    role: Literal["user", "assistant"]
    text: str


class ContextItem(BaseModel):
    id: str
    kind: ContextKind
    statement: str
    source_turn: int
    origin: Literal["user", "ai"]
    status: ContextStatus = ContextStatus.active
    confidence: float = Field(default=1.0, ge=0, le=1)


class Dependency(BaseModel):
    id: str
    context_id: str
    message_id: str
    label: str
    strength: Literal["strong", "possible"] = "possible"
    rationale: str
    repaired: bool = False


class DriftEvent(BaseModel):
    id: str
    context_id: str
    old_statement: str
    proposed_statement: str
    trigger_turn: int
    trigger_text: str
    status: Literal["pending", "accepted", "dismissed"] = "pending"


class AppState(BaseModel):
    messages: list[Message] = []
    context: list[ContextItem] = []
    dependencies: list[Dependency] = []
    drift_events: list[DriftEvent] = []


class MessageRequest(BaseModel):
    text: str


class ActionResponse(BaseModel):
    state: AppState
