from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import create_engine
from .engine import WorkflowError
from .intelligence.provider import IntelligenceError
from .models import ActionResponse, AppState, MessageRequest

app = FastAPI(title="ContextCompass API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = create_engine()


@app.exception_handler(IntelligenceError)
async def intelligence_error(request: Request, exc: IntelligenceError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(WorkflowError)
async def workflow_error(request: Request, exc: WorkflowError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/api/state", response_model=AppState)
def state():
    return engine.snapshot()


@app.post("/api/reset", response_model=ActionResponse)
def reset():
    return ActionResponse(state=engine.reset())


@app.post("/api/message", response_model=ActionResponse)
def message(body: MessageRequest):
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    return ActionResponse(state=engine.send(body.text))


@app.post("/api/drift/{event_id}/accept", response_model=ActionResponse)
def accept_drift(event_id: str):
    return ActionResponse(state=engine.accept_drift(event_id))


@app.post("/api/drift/{event_id}/dismiss", response_model=ActionResponse)
def dismiss_drift(event_id: str):
    return ActionResponse(state=engine.dismiss_drift(event_id))


@app.post("/api/dependency/{dep_id}/repair", response_model=ActionResponse)
def repair_dependency(dep_id: str):
    return ActionResponse(state=engine.repair_dependency(dep_id))
