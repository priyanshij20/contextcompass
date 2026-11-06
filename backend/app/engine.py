from __future__ import annotations

import re
import logging
import sqlite3
from time import perf_counter
from functools import wraps
from threading import RLock
from uuid import uuid4

from .intelligence import Intelligence
from .intelligence.provider import IntelligenceError
from .models import (
    AppState,
    ContextItem,
    ContextKind,
    ContextStatus,
    Dependency,
    DriftEvent,
    Message,
    StudyCondition,
)
from .storage import StorageConflict, timestamp


def uid(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:8]}"


class WorkflowError(ValueError):
    pass


def atomic_action(method):
    """Serialize this single-session prototype and commit complete actions only."""
    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            previous, turn = self.state, self.turn
            confidence = self._proposal_confidence.copy()
            started, clock = timestamp(), perf_counter()
            if self._recorder:
                self._recorder.calls.clear()
            self.state = previous.model_copy(deep=True)
            try:
                result = method(self, *args, **kwargs)
                self._record(method.__name__, "noop" if self.state == previous else "success",
                             started, clock, args, kwargs)
                return result
            except Exception as exc:
                self.state, self.turn = previous, turn
                self._proposal_confidence = confidence
                # Storage failures must not create a second conflicting write.
                if self._store and not isinstance(exc, (StorageConflict, sqlite3.Error)):
                    try:
                        self._record(method.__name__, "error", started, clock, args, kwargs,
                                     error_type=type(exc).__name__)
                    except Exception:
                        logging.getLogger(__name__).warning("Could not record failed session action")
                raise
    return run


class ContextEngine:
    """Owns ledger transitions and user actions in demo and LLM modes."""

    def __init__(self, intelligence: Intelligence | None = None,
                 condition: StudyCondition = StudyCondition.full) -> None:
        self.state = AppState()
        self.turn = 0
        self.intelligence = intelligence
        self._lock = RLock()
        self._proposal_confidence: dict[str, float] = {}
        self._store = self._recorder = None
        self.session_id = None
        self._version = 0
        self._metadata = {}
        self._condition = StudyCondition(condition)
        self._scenario_id: str | None = None

    @property
    def condition(self) -> StudyCondition:
        return self._condition

    def _record(self, action, outcome, started, clock, args, kwargs, **details):
        if self._store:
            self._version = self._store.record(self.session_id, self._version,
                action=action, outcome=outcome, started_at=started,
                duration_ms=(perf_counter() - clock) * 1000,
                arguments={"args": args, "kwargs": kwargs},
                details={**details, "inference": list(self._recorder.calls) if self._recorder else []},
                state=self.state, internal={"turn": self.turn, "proposal_confidence": self._proposal_confidence},
                metadata=self._metadata)

    def snapshot(self) -> AppState:
        with self._lock:
            return self.state.model_copy(deep=True)

    @atomic_action
    def reset(self) -> AppState:
        self.state = AppState()
        self.turn = 0
        self._proposal_confidence.clear()
        return self.state

    def _add_message(self, role: str, text: str) -> Message:
        self.turn += 1
        msg = Message(id=uid("msg"), turn=self.turn, role=role, text=text)
        self.state.messages.append(msg)
        return msg

    def _active_context(self, kind: ContextKind, contains: str | None = None):
        for item in reversed(self.state.context):
            if item.kind != kind or item.status == ContextStatus.superseded:
                continue
            if contains and contains.lower() not in item.statement.lower():
                continue
            return item
        return None

    def _extract_context(self, msg: Message, *, detect_drift: bool = True) -> None:
        text = msg.text
        lower = text.lower()

        if any(p in lower for p in ["planning", "plan a", "want to plan"]):
            if "trip" in lower and not self._active_context(ContextKind.goal, "trip"):
                self.state.context.append(ContextItem(
                    id=uid("ctx"), kind=ContextKind.goal,
                    statement="Plan a trip that satisfies the user's constraints",
                    source_turn=msg.turn, origin="user", confidence=.93,
                ))

        money = re.search(r"\$\s?([0-9][0-9,]*)", text)
        if money and "budget" in lower:
            amount = "$" + money.group(1).replace(",", "")
            include_hotel = "including" in lower and "hotel" in lower
            statement = f"Total trip budget is {amount}"
            if include_hotel:
                statement += " including accommodation"
            self.state.context.append(ContextItem(
                id=uid("ctx"), kind=ContextKind.constraint,
                statement=statement, source_turn=msg.turn, origin="user", confidence=.99,
            ))

        days = re.search(r"(\d+)\s*[- ]?day", lower)
        if days and "trip" in lower:
            self.state.context.append(ContextItem(
                id=uid("ctx"), kind=ContextKind.preference,
                statement=f"Initial trip length is {days.group(1)} days",
                source_turn=msg.turn, origin="user", confidence=.96,
            ))

        # Implicit invalidation: employer covers accommodation separately.
        if detect_drift and ("reimburse" in lower or "cover" in lower or "paid by" in lower) and any(
            word in lower for word in ["hotel", "accommodation", "lodging"]
        ):
            prior = self._active_context(ContextKind.constraint, "including accommodation")
            if prior and not any(e.context_id == prior.id and e.status == "pending" for e in self.state.drift_events):
                new_statement = prior.statement.replace(" including accommodation", " excluding accommodation")
                prior.status = ContextStatus.questionable
                self.state.drift_events.append(DriftEvent(
                    id=uid("drift"), context_id=prior.id,
                    old_statement=prior.statement,
                    proposed_statement=new_statement,
                    trigger_turn=msg.turn, trigger_text=text,
                ))

    def _assistant_reply(self, user_msg: Message) -> str:
        lower = user_msg.text.lower()
        budget = self._active_context(ContextKind.constraint, "budget")

        if "hotel" in lower and any(x in lower for x in ["choose", "recommend", "kind", "stay"]):
            if budget:
                reply = (
                    "Given the current total-budget constraint, I would prioritize a well-rated "
                    "budget or mid-range hotel and keep accommodation around $100–$140 per night "
                    "so the rest of the budget remains available for transportation, food, and activities."
                )
            else:
                reply = "I would choose based on location, comfort, and cancellation flexibility rather than price alone."
            ai = self._add_message("assistant", reply)
            if budget:
                self.state.dependencies.append(Dependency(
                    id=uid("dep"), context_id=budget.id, message_id=ai.id,
                    label="Hotel recommendation", strength="strong",
                    rationale="The recommended hotel price band was chosen to preserve the stated total trip budget.",
                ))
            return reply

        if any(x in lower for x in ["how long", "how many days", "trip length"]):
            reply = (
                "Four days is reasonable. If keeping the current total budget comfortable is important, "
                "I would avoid extending the trip unless lodging costs can be reduced."
            )
            ai = self._add_message("assistant", reply)
            if budget:
                self.state.dependencies.append(Dependency(
                    id=uid("dep"), context_id=budget.id, message_id=ai.id,
                    label="Trip-duration advice", strength="possible",
                    rationale="The advice against extending the trip partially depends on accommodation consuming the total budget.",
                ))
            return reply

        if ("reimburse" in lower or "cover" in lower) and "hotel" in lower:
            reply = (
                "That changes an earlier constraint: accommodation may no longer need to come from your original total budget. "
                "I flagged the change so you can review which earlier recommendations depended on that assumption."
            )
            self._add_message("assistant", reply)
            return reply

        reply = (
            "I can help with that. As we continue, ContextCompass will keep track of goals, constraints, "
            "and assumptions that may affect later recommendations."
        )
        self._add_message("assistant", reply)
        return reply

    def _ordinary_demo_reply(self, msg: Message) -> str:
        text = msg.text.lower()
        # Use conversation history, not the visible ledger, in both baselines.
        history = " ".join(m.text.lower() for m in self.state.messages if m.role == "user")
        reimbursed = "reimburse the hotel separately" in history
        if "hotel" in text and any(word in text for word in ["choose", "recommend", "kind"]):
            return ("Choose a hotel near public transit with a flexible cancellation policy. "
                    + ("Check your employer's reimbursement limits when comparing options." if reimbursed
                       else "Compare the total cost against your trip budget, leaving room for food and activities."))
        if any(word in text for word in ["how long", "how many days"]):
            return "Four days is a reasonable starting point. Consider the number of hotel nights, daily spending, and the activities you want to fit in."
        if "reimburse" in text and "hotel" in text:
            return "With the hotel reimbursed separately, you can plan your personal spending separately from lodging. Check whether your employer has a nightly reimbursement limit."
        return "I can help plan around your requirements. Tell me what you would like to work on next."

    def _extract_llm_context(self, msg: Message, *, detect_drift: bool = True) -> None:
        assert self.intelligence is not None
        candidates = self.intelligence.extractor.extract(
            msg, [m for m in self.state.messages if m.turn < msg.turn], self.state.context,
        ).items
        consumed: set[int] = set()
        if msg.role == "user" and detect_drift:
            result = self.intelligence.drift_detector.detect(msg, candidates, self.state.context)
            consumed = {m.candidate_index for m in [*result.matches, *result.proposals]}
            for proposal in result.proposals:
                old = next(c for c in self.state.context if c.id == proposal.context_id)
                if any(e.context_id == old.id and e.status == "pending" for e in self.state.drift_events):
                    continue
                event = DriftEvent(
                    id=uid("drift"), context_id=old.id, old_statement=old.statement,
                    proposed_statement=proposal.proposed_statement,
                    trigger_turn=msg.turn, trigger_text=msg.text,
                )
                old.status = ContextStatus.questionable
                self.state.drift_events.append(event)
                self._proposal_confidence[event.id] = proposal.confidence
        for index, candidate in enumerate(candidates):
            if index in consumed:
                continue
            if any((c.status != ContextStatus.superseded or msg.role == "assistant") and
                   c.statement.casefold() == candidate.statement.casefold() for c in self.state.context):
                continue
            self.state.context.append(ContextItem(
                id=uid("ctx"), kind=candidate.kind, statement=candidate.statement,
                source_turn=msg.turn, origin="user" if msg.role == "user" else "ai",
                confidence=candidate.confidence,
            ))

    @atomic_action
    def send(self, text: str) -> AppState:
        if not text.strip():
            raise WorkflowError("Message cannot be empty")
        user_msg = self._add_message("user", text.strip())
        if self.condition != StudyCondition.full:
            if self.condition == StudyCondition.ledger:
                if self.intelligence:
                    self._extract_llm_context(user_msg, detect_drift=False)
                else:
                    self._extract_context(user_msg, detect_drift=False)
            reply_text = (self.intelligence.assistant.reply_chat(self.state.messages)
                          if self.intelligence else self._ordinary_demo_reply(user_msg))
            reply = self._add_message("assistant", reply_text)
            if self.condition == StudyCondition.ledger and self.intelligence:
                self._extract_llm_context(reply, detect_drift=False)
            return self.state
        if self.intelligence is None:
            self._extract_context(user_msg)
            self._assistant_reply(user_msg)
        else:
            self._extract_llm_context(user_msg)
            reply = self._add_message("assistant", self.intelligence.assistant.reply(self.state))
            self._extract_llm_context(reply)
            self.state.dependencies.extend(self.intelligence.dependency_tracer.trace(reply, self.state))
        return self.state

    @atomic_action
    def accept_drift(self, event_id: str) -> AppState:
        self._require_full_condition()
        event = next((e for e in self.state.drift_events if e.id == event_id), None)
        if not event or event.status != "pending":
            return self.state
        event.status = "accepted"
        old = next((c for c in self.state.context if c.id == event.context_id), None)
        if old:
            old.status = ContextStatus.superseded
            self.state.context.append(ContextItem(
                id=uid("ctx"), kind=old.kind,
                statement=event.proposed_statement,
                # The trigger is evidence for this revision; accepting it does
                # not change who authored the original context.
                source_turn=event.trigger_turn, origin=old.origin,
                confidence=self._proposal_confidence.get(event.id, .95),
            ))
        return self.state

    @atomic_action
    def dismiss_drift(self, event_id: str) -> AppState:
        self._require_full_condition()
        event = next((e for e in self.state.drift_events if e.id == event_id), None)
        if event and event.status == "pending":
            event.status = "dismissed"
            old = next((c for c in self.state.context if c.id == event.context_id), None)
            if old:
                old.status = ContextStatus.active
        return self.state

    @atomic_action
    def repair_dependency(self, dep_id: str) -> AppState:
        self._require_full_condition()
        dep = next((d for d in self.state.dependencies if d.id == dep_id), None)
        if not dep or dep.repaired:
            return self.state
        accepted = {e.context_id for e in self.state.drift_events if e.status == "accepted"}
        original = next((m for m in self.state.messages if m.id == dep.message_id), None)
        eligible_context_ids = {e.context_id for e in self.state.drift_events
                                if e.status == "accepted" and original
                                and original.role == "assistant" and original.turn < e.trigger_turn}
        if dep.context_id not in eligible_context_ids:
            raise WorkflowError("Repair requires an earlier answer affected by an accepted context update")
        if self.intelligence is not None:
            text = self.intelligence.assistant.repair(self.state, dep)
            reply = self._add_message("assistant", text)
            self._extract_llm_context(reply)
            traced = self.intelligence.dependency_tracer.trace(reply, self.state)
            if any(d.context_id in accepted for d in traced):
                raise IntelligenceError("The regenerated answer still relies on outdated context. Please retry.")
            self.state.dependencies.extend(traced)
            # One regenerated output addresses its accepted stale assumptions.
            for affected in self.state.dependencies:
                if affected.message_id == dep.message_id and affected.context_id in eligible_context_ids:
                    affected.repaired = True
            return self.state
        dep.repaired = True
        if dep.label == "Hotel recommendation":
            text = (
                "Updated hotel recommendation: because accommodation is reimbursed separately, prioritize location, "
                "comfort, commute, and cancellation policy. The original $100–$140/night cap is no longer necessary."
            )
        else:
            text = (
                "Updated trip-duration advice: with lodging reimbursed separately, the original total budget is less restrictive, "
                "so extending the trip may be feasible if transportation and daily spending still fit your remaining budget."
            )
        self._add_message("assistant", text)
        return self.state

    def _require_full_condition(self) -> None:
        if self.condition != StudyCondition.full:
            raise WorkflowError("Context review and selective repair are available only in full ContextCompass sessions")
