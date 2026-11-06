from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import os
from pathlib import Path
import sqlite3
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import create_engine
from .engine import WorkflowError
from .intelligence.provider import IntelligenceError
from .models import ActionResponse, AppState, MessageRequest, StudyCondition
from .sessions import SessionRegistry
from .storage import SessionStore, StorageConflict

engine = create_engine()
registry = SessionRegistry(SessionStore(os.getenv("CONTEXTCOMPASS_DB_PATH",
    str(Path(__file__).resolve().parents[1] / "data" / "contextcompass.sqlite3"))), create_engine)


@asynccontextmanager
async def lifespan(app):
    registry.initialize(engine)
    yield


app = FastAPI(title="ContextCompass API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def session_engine(request: Request):
    session_id = request.headers.get("X-ContextCompass-Session")
    if not session_id:
        return registry.get("default") if engine._store else engine
    try:
        return registry.get(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Session not found")


@app.exception_handler(StorageConflict)
async def storage_conflict(request: Request, exc: StorageConflict):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(sqlite3.Error)
async def storage_error(request: Request, exc: sqlite3.Error):
    return JSONResponse(status_code=503, content={"detail": "The session could not be saved. Please retry."})


@app.exception_handler(IntelligenceError)
async def intelligence_error(request: Request, exc: IntelligenceError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(WorkflowError)
async def workflow_error(request: Request, exc: WorkflowError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/api/state", response_model=AppState)
def state(request: Request):
    return session_engine(request).snapshot()


@app.post("/api/reset", response_model=ActionResponse)
def reset(request: Request):
    return ActionResponse(state=session_engine(request).reset())


@app.post("/api/message", response_model=ActionResponse)
def message(body: MessageRequest, request: Request):
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    return ActionResponse(state=session_engine(request).send(body.text))


@app.post("/api/drift/{event_id}/accept", response_model=ActionResponse)
def accept_drift(event_id: str, request: Request):
    return ActionResponse(state=session_engine(request).accept_drift(event_id))


@app.post("/api/drift/{event_id}/dismiss", response_model=ActionResponse)
def dismiss_drift(event_id: str, request: Request):
    return ActionResponse(state=session_engine(request).dismiss_drift(event_id))


@app.post("/api/dependency/{dep_id}/repair", response_model=ActionResponse)
def repair_dependency(dep_id: str, request: Request):
    return ActionResponse(state=session_engine(request).repair_dependency(dep_id))


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    participant_id: str | None = Field(default=None, max_length=80)
    scenario_id: str | None = Field(default=None, max_length=80)
    condition: StudyCondition = StudyCondition.full

    @field_validator("participant_id", "scenario_id")
    @classmethod
    def normalize_study_id(cls, value):
        return (value.strip() or None) if value is not None else None


@app.post("/api/sessions", status_code=201)
def create_session(body: SessionRequest):
    return registry.create(body.participant_id, body.condition, body.scenario_id)


@app.get("/api/sessions/{session_id}")
def session_info(session_id: str):
    try:
        return registry.info(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Session not found")


@app.get("/api/sessions/{session_id}/export")
def export_session(session_id: str):
    try:
        return JSONResponse(registry.store.export(session_id), headers={
            "Content-Disposition": f'attachment; filename="contextcompass-{session_id}.json"'})
    except KeyError:
        raise HTTPException(status_code=404, detail="Session not found")


@app.get("/api/sessions/{session_id}/replay/{sequence}", response_model=AppState)
def replay_session(session_id: str, sequence: int):
    try:
        return registry.store.replay(session_id, sequence)
    except KeyError:
        raise HTTPException(status_code=404, detail="Session checkpoint not found")
