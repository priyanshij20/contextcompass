from __future__ import annotations

import re
from pathlib import Path
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import ContextItem, ContextKind, Dependency, Message


class Label(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    kinds: list[ContextKind] = Field(min_length=1)
    groups: list[list[str]] = Field(min_length=1)


class RepairLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    updated_statement: str
    required_groups: list[list[str]] = Field(min_length=1)
    forbidden_patterns: list[str] = []


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    domain: str
    tags: list[str]
    history: list[Message]
    context: list[ContextItem]
    dependencies: list[Dependency] = []
    source: Message
    trace_target: Message
    expected_extraction: list[Label]
    expected_drift: list[str]
    expected_dependencies: list[str]
    repair: RepairLabel | None = None

    @model_validator(mode="after")
    def references_and_patterns(self):
        contexts = {c.id for c in self.context}
        messages = {m.id: m for m in self.history}
        if len(contexts) != len(self.context) or len(messages) != len(self.history):
            raise ValueError("Duplicate fixture identifiers")
        if self.source.role != "user" or self.trace_target.role != "assistant":
            raise ValueError("Invalid fixture message roles")
        if any(m.turn >= self.source.turn for m in self.history):
            raise ValueError("History must precede source")
        if self.trace_target.id not in messages or self.trace_target != messages[self.trace_target.id]:
            raise ValueError("Trace target must be an exact history message")
        if not set(self.expected_drift + self.expected_dependencies) <= contexts:
            raise ValueError("Label refers to unknown context")
        for item in self.context:
            if item.source_turn not in {m.turn for m in self.history}:
                raise ValueError("Context evidence turn missing from history")
        for dep in self.dependencies:
            if dep.context_id not in contexts or dep.message_id not in messages:
                raise ValueError("Dependency refers to unknown fixture data")
        if self.repair and len(self.expected_drift) != 1:
            raise ValueError("Repair fixtures require one accepted gold change")
        groups = [group for label in self.expected_extraction for group in label.groups]
        if self.repair:
            groups += self.repair.required_groups
        if any(not group for group in groups):
            raise ValueError("Empty concept group")
        patterns = [pattern for group in groups for pattern in group]
        patterns += self.repair.forbidden_patterns if self.repair else []
        for pattern in patterns:
            re.compile(pattern, re.IGNORECASE)
        return self


DATASET = Path(__file__).with_name("scenarios.json")


def load_scenarios(path: Path = DATASET) -> list[Scenario]:
    data = json.loads(path.read_text())
    if data.get("format_version") != 1:
        raise ValueError("Unsupported dataset format")
    scenarios = [Scenario.model_validate(case) for case in data["scenarios"]]
    if not scenarios or len({s.id for s in scenarios}) != len(scenarios):
        raise ValueError("Scenario IDs must be unique and dataset nonempty")
    return scenarios
