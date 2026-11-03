# ContextCompass — HCI Research Prototype

ContextCompass is a human-centered conversational interface for detecting and repairing assumption drift in long-form AI conversations.

This starter implements the first vertical slice of the project:

- chat interface
- visible context ledger (goals, constraints, preferences, assumptions)
- provenance back to the turn where context originated
- stale-context / assumption-drift detection
- downstream dependency impact cards
- user-controlled keep / update / repair actions

The backend supports a deterministic demo engine and an opt-in structured LLM intelligence layer. Deterministic mode remains the default, so early HCI pilots can run without model variability or credentials. Both modes use the same `ContextEngine`, REST routes, public state models, and interaction design.

## Architecture

```text
React + TypeScript
       |
       v
FastAPI REST API
       |
       +-- Context ledger
       +-- Drift proposals + user review
       +-- Dependency graph
       +-- Repair workflow
       |
       +-- Optional intelligence services
             +-- Structured context extraction
             +-- Semantic drift detection
             +-- Dependency tracing + transitive impact
             +-- Conversation + selective repair generation
```

## Demo scenario

1. Tell the assistant: `I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.`
2. Ask: `What kind of hotel should I choose?`
3. Ask: `How long should I stay?`
4. Then change the context implicitly: `My employer will reimburse the hotel separately.`
5. ContextCompass flags the earlier budget assumption as stale and surfaces outputs that depended on it.

## Run backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Run frontend

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL (normally http://localhost:5173). The frontend expects the backend at http://localhost:8000.

## Try the interaction end to end

Start both servers, open http://localhost:5173, and enter the four messages in the demo scenario above in order. The fourth should mark the budget item questionable and open the context-change dialog.

1. Choose **Keep old constraint**: the old budget should return to active and no repair cards should appear.
2. Reset and repeat the scenario, then choose **Accept update & inspect impact**: the old budget should become superseded, the replacement should cite the change's source turn, and the hotel and trip-duration outputs should appear under downstream impact.
3. Choose **Regenerate affected output** on just one card: a new answer should be appended, the selected card should clear, and the other affected output should remain available for repair. Earlier answers should remain in history.

Run this first in deterministic mode to check the interface. Then enable LLM mode below, reset, and repeat to inspect model judgments. Also try changing the budget explicitly, adding an unrelated preference, and a hypothetical such as `What if the hotel were reimbursed?`. A hypothetical should not be treated as an accepted change. Record missed or incorrect proposals for the next evaluation milestone.

## Enable the LLM intelligence layer

From `backend`, with the virtual environment activated:

```bash
cp .env.example .env
# Edit .env: set OPENAI_API_KEY and OPENAI_MODEL.
uvicorn app.main:app --reload --port 8000 --env-file .env
```

Choose a model available in your account that supports the Responses API and Structured Outputs. The adapter uses the SDK's Pydantic `responses.parse` helper, following the [official OpenAI Structured Outputs documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses). No model ID is hardcoded. Credentials stay on the backend; `.env` is ignored by Git. Environment files are loaded by Uvicorn only when `--env-file` is supplied.

| Setting | Purpose | Default |
| --- | --- | --- |
| `CONTEXTCOMPASS_ENGINE` | `deterministic` or `llm` | `deterministic` |
| `OPENAI_API_KEY` | Backend API credential; required in LLM mode | unset |
| `OPENAI_MODEL` | Structured-output model ID; required in LLM mode | unset |
| `CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS` | Timeout per provider request, with at most one SDK retry | `60` |
| `CONTEXTCOMPASS_LLM_MAX_OUTPUT_TOKENS` | Output limit per inference call | `4096` |

LLM mode fails explicitly on missing configuration, refused/incomplete model output, invalid evidence, or invalid references. It never silently switches to deterministic results. Failed actions roll back messages, turns, ledger updates, and dependency changes; the UI displays a retryable error and retains the typed input.

## Intelligence modules and state ownership

The modules in `backend/app/intelligence/` return typed analysis; `ContextEngine` continues to own all state changes:

- `extraction.py`: extracts atomic goals, constraints, preferences, assumptions, and decisions from a source message. Every item must include a verbatim source quote. The engine assigns IDs, source turns, and user/AI origin. New AI assumptions and decisions are extracted separately from user context.
- `drift.py`: identifies equivalent context and explicit or implicit revisions. It checks model-returned context IDs and candidate indices. A revision marks the old item questionable and creates a pending event; the replacement does not enter the ledger until the user accepts it. Compatible new context can be added immediately.
- `dependencies.py`: analyzes whether an assistant output materially relies on ledger items or earlier assistant outputs. Evidence must occur in the target output. Parent dependencies are propagated into the existing context-to-message dependency format, with the weakest path strength preserved and the intermediate turn included in the rationale. The UI therefore receives direct and transitive impact without a new graph contract.
- `assistant.py`: generates general conversation replies and regenerates a selected output using reviewed context. Repairs append a new answer; original messages remain available. Other affected outputs remain unrepaired until selected. A repair that the tracer still links to accepted stale context is rejected.
- `schemas.py` and `provider.py`: define strict internal Pydantic contracts and a replaceable `StructuredLLM` protocol. `OpenAIStructuredLLM` is the provided adapter; tests inject a scripted implementation. Alternate providers can implement the same protocol without changing the engine or frontend.

A typical turn extracts user context, detects drift when prior context exists, generates an answer, extracts new AI assumptions, and traces dependencies. This takes up to five sequential model calls. Repair uses up to three. Accept/keep actions need no model call, are idempotent, and preserve the existing review workflow. Repair requires an accepted update. A regenerated output can resolve multiple accepted stale dependencies on that same output, while dependencies on other outputs remain visible.

The public `AppState`, `ContextItem`, `DriftEvent`, and `Dependency` shapes and all endpoint paths remain unchanged. The frontend adds loading guards and visible request errors around the existing controls.

## Verification

```bash
cd backend
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

From `frontend`:

```bash
npm run build
```

Tests run offline without credentials. They cover the seeded deterministic scenario, a non-travel LLM workflow, AI provenance, equivalent and compatible context, pending/accepted/dismissed transitions, transitive dependency strength, selective repair, rollback, invalid evidence/references, and the unchanged API contract. Transport tests exercise the real OpenAI SDK against mocked HTTP responses, including strict schemas, refusals, timeouts, and incomplete responses. They verify integration behavior; they do not measure a live model's semantic accuracy.

## Research limitations and next milestone

State is still in memory and shared by one backend process, matching the starter. Mutations are serialized within that process; use one worker for a pilot. Restart/reset discards the session. There is no participant isolation or database yet.

LLM calls send conversation and ledger data to the configured provider, with response storage disabled via `store=False`. Full relevant history is supplied rather than silently truncated; latency and input size grow with the conversation and can exceed a model's context limit. Dependency analysis is a model judgment about expressed reliance, not access to the model's internal reasoning. Missed extraction or dependency edges can hide downstream impact, and model confidence is not calibrated. Live evaluation should measure explicit and implicit revisions, negation, hypotheticals, scope changes, unrelated additions, and repair quality before using model results as research ground truth.

Next: add labeled model evaluations, session persistence and participant isolation, then a study-mode switch for conventional chat, an assumption-ledger baseline, and full ContextCompass.

## Repository workflow

The project repository is [priyanshij20/contextcompass](https://github.com/priyanshij20/contextcompass). Completed, validated development changes are committed and pushed as we work. Local editor saves are not automatically uploaded.

For changes made outside an assisted session, review and commit them locally, then run `git push`. Keep credentials in the ignored `backend/.env`; `.env.example` documents the settings without containing credentials.
