"""Attach persistence to the existing engine without changing its public state."""
from __future__ import annotations

import hashlib
import json
from importlib.metadata import PackageNotFoundError, version
from threading import RLock
from time import perf_counter

from .intelligence import Intelligence
from .intelligence import assistant, dependencies, drift, extraction
from .intelligence.provider import DATA_BOUNDARY
from .intelligence.schemas import ExtractionResult, DriftResult, TraceResult, AssistantReply
from .models import AppState, StudyCondition
from .storage import SessionStore


def prompt_version() -> str:
    content = {"prompts": [m.INSTRUCTIONS for m in [assistant, dependencies, drift, extraction]] +
               [assistant.REPAIR_INSTRUCTIONS, assistant.ORDINARY_CHAT_INSTRUCTIONS],
               "boundary": DATA_BOUNDARY,
               "schemas": [m.model_json_schema() for m in [ExtractionResult, DriftResult, TraceResult, AssistantReply]]}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


class RecordingLLM:
    def __init__(self, delegate):
        self.delegate = delegate
        self.calls: list[dict] = []

    def generate(self, *, task, instructions, payload, response_model):
        started = perf_counter()
        call = {"task": task, "schema": response_model.__name__}
        try:
            result = self.delegate.generate(task=task, instructions=instructions,
                                           payload=payload, response_model=response_model)
            call.update(outcome="success", result=result.model_dump(mode="json"))
            return result
        except Exception as exc:
            call.update(outcome="error", error_type=type(exc).__name__)
            raise
        finally:
            call["duration_ms"] = (perf_counter() - started) * 1000
            self.calls.append(call)


def engine_metadata(engine) -> dict:
    if engine.intelligence is None:
        provider, model = "deterministic", None
    else:
        llm = engine.intelligence.extractor.llm
        if isinstance(llm, RecordingLLM):
            llm = llm.delegate
        provider, model = type(llm).__name__, getattr(llm, "model", None)
    package = {"AnthropicStructuredLLM": "anthropic", "OpenAIStructuredLLM": "openai"}.get(provider)
    try:
        sdk_version = version(package) if package else None
    except PackageNotFoundError:
        sdk_version = None
    return {"condition": engine.condition.value, "scenario_id": engine._scenario_id,
            "reply_policy": "review_aware" if engine.condition == StudyCondition.full else "ordinary_chat",
            "provider": provider, "model": model, "sdk_version": sdk_version,
            "prompt_version": prompt_version()}


class SessionRegistry:
    def __init__(self, store: SessionStore, engine_factory):
        self.store, self.engine_factory = store, engine_factory
        self.engines = {}
        self.lock = RLock()

    def initialize(self, default_engine):
        self.store.initialize()
        with self.lock:
            try:
                saved = self.store.load("default")
            except KeyError:
                saved = self.store.create(engine_metadata(default_engine), session_id="default")
            self._attach(default_engine, saved)
            self.engines["default"] = default_engine

    def _attach(self, engine, saved):
        engine._condition = StudyCondition(saved["metadata"].get("condition", "full"))
        engine._scenario_id = saved["metadata"].get("scenario_id")
        engine.state = AppState.model_validate(saved["state"])
        engine.turn = saved["internal"]["turn"]
        engine._proposal_confidence = saved["internal"]["proposal_confidence"]
        engine.session_id = saved["id"]
        engine._store, engine._version = self.store, saved["version"]
        engine._metadata = engine_metadata(engine)
        if engine.intelligence is not None:
            llm = engine.intelligence.extractor.llm
            engine._recorder = RecordingLLM(llm.delegate if isinstance(llm, RecordingLLM) else llm)
            engine.intelligence = Intelligence(engine._recorder)

    def create(self, participant_id=None, condition=StudyCondition.full, scenario_id=None):
        with self.lock:
            engine = self.engine_factory()
            engine._condition = StudyCondition(condition)
            engine._scenario_id = scenario_id
            saved = self.store.create(engine_metadata(engine), participant_id=participant_id)
            self._attach(engine, saved)
            self.engines[saved["id"]] = engine
            return self.info(saved["id"])

    def get(self, session_id):
        with self.lock:
            if session_id not in self.engines:
                saved = self.store.load(session_id)
                self._attach(engine := self.engine_factory(), saved)
                self.engines[session_id] = engine
            engine = self.engines[session_id]
        # Waiting for this conversation must not block unrelated sessions.
        with engine._lock:
            saved = self.store.load(session_id)
            if saved["version"] != engine._version:
                self._attach(engine, saved)
        return engine

    def info(self, session_id):
        saved = self.store.load(session_id)
        saved["metadata"].setdefault("condition", "full")
        saved["metadata"].setdefault("scenario_id", None)
        return {key: saved[key] for key in ["id", "participant_id", "created_at", "updated_at", "version", "metadata"]}
