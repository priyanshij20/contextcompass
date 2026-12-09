# ContextCompass — HCI Research Prototype

ContextCompass is a human-centered conversational interface for detecting and repairing assumption drift in long-form AI conversations.

The research prototype includes:

- chat interface
- visible context ledger (goals, constraints, preferences, assumptions)
- provenance back to the turn where context originated
- stale-context / assumption-drift detection
- downstream dependency impact cards
- user-controlled keep / update / repair actions

The backend supports a deterministic demo engine and an opt-in structured LLM intelligence layer. Deterministic mode remains the default, so early HCI pilots can run without model variability or credentials. Both modes use the same `ContextEngine`, REST routes, public state models, and interaction design.

## Final submission

The [submission guide](submission/README.md) describes the three-minute system walkthrough, revised slides, and [editable LaTeX report](submission/overleaf/main.tex). The report documents the deterministic walkthrough and the recorded Claude component benchmark. The participant comparison is a proposed study.

## Architecture

```text
React + TypeScript
       |
       v
FastAPI REST API
       |
       +-- SQLite session checkpoints + experiment events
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

## Code structure

| Path | Responsibility |
| --- | --- |
| [frontend/src/App.tsx](frontend/src/App.tsx), [SessionLaunch.tsx](frontend/src/SessionLaunch.tsx) | React conversation, session setup, context list, proposed-change review, and repair controls. |
| [frontend/src/api.ts](frontend/src/api.ts), [impact.ts](frontend/src/impact.ts), [study.ts](frontend/src/study.ts) | HTTP and session handling, grouping affected answers, and condition-specific capabilities. |
| [backend/app/main.py](backend/app/main.py), [models.py](backend/app/models.py) | FastAPI routes and shared request, response, and state contracts. |
| [backend/app/engine.py](backend/app/engine.py), [config.py](backend/app/config.py) | Conversation state, deterministic rules, review decisions, repair, and provider selection. |
| [backend/app/intelligence/](backend/app/intelligence/) | Structured extraction, drift detection, dependency tracing, answer generation, and provider adapters. |
| [backend/app/sessions.py](backend/app/sessions.py), [storage.py](backend/app/storage.py) | Session assignment and recovery, SQLite checkpoints, and experiment logs. |
| [backend/evaluation/](backend/evaluation/), [backend/tests/](backend/tests/), [frontend/tests/](frontend/tests/) | Synthetic fixtures and scoring, offline validation, and automated regression checks. |
| [docs/](docs/), [presentation/](presentation/), [submission/](submission/) | Study protocol and pilot plan, slide and capture sources, and final report and video sources. |

## Demo scenario

1. Tell the assistant: `I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.`
2. Ask: `What kind of hotel should I choose?`
3. Ask: `How long should I stay?`
4. Then change the context implicitly: `My employer will reimburse the hotel separately.`
5. ContextCompass flags the earlier budget assumption as stale and surfaces outputs that depended on it.

## Three-minute research presentation

The [presentation package](presentation/README.md) contains three editable PowerPoint slides, a PDF fallback, a timed offline browser deck, real interface screenshots, a 19-second synthetic deterministic demo, and speaker notes. The design adapts SlidesCarnival's Simple Minimalist Thesis Defense template, with [attribution and bundled font licenses](presentation/template/README.md). The target is **2:45** (40s problem, 70s approach, 55s contribution/evaluation). Preliminary development-model checks are distinguished from the planned participant study. See the [draft pilot plan](docs/pilot_plan.md) for candidate reserved tasks, assignment order, and measures.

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
pip install -r requirements.txt
test -f .env || cp .env.example .env
# Edit .env using the provider settings below.
uvicorn app.main:app --reload --port 8000 --env-file .env
```

For **Claude**, set these values in `backend/.env`:

```dotenv
CONTEXTCOMPASS_ENGINE=llm
CONTEXTCOMPASS_LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=your-claude-model-id
```

Choose a Claude API model available in your account that supports structured outputs. The Anthropic adapter uses the SDK's Pydantic `messages.parse` helper; the SDK transforms unsupported schema constraints and validates the response against the original model. See the [official Anthropic structured-output documentation](https://platform.claude.com/docs/en/build-with-claude/structured-outputs).

For **OpenAI**, use these values instead:

```dotenv
CONTEXTCOMPASS_ENGINE=llm
CONTEXTCOMPASS_LLM_PROVIDER=openai
OPENAI_API_KEY=your-openai-api-key
OPENAI_MODEL=your-openai-model-id
```

Choose a model supporting the Responses API and Structured Outputs. The OpenAI adapter uses Pydantic `responses.parse`, following the [official OpenAI Structured Outputs documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses).

No model ID is hardcoded. Credentials stay on the backend; `.env` is ignored by Git. The example file selects Anthropic, while an unset provider defaults to OpenAI to preserve existing configurations. Only the selected provider's credentials are required; the application never falls back to another provider. Environment files are loaded by Uvicorn only when `--env-file` is supplied. Restart the backend after changing provider settings. Existing sessions resume from SQLite; use **New session** when comparing different models or modes.

| Setting | Purpose | Default |
| --- | --- | --- |
| `CONTEXTCOMPASS_ENGINE` | `deterministic` or `llm` | `deterministic` |
| `CONTEXTCOMPASS_LLM_PROVIDER` | `anthropic` for Claude, or `openai` | `openai` |
| `ANTHROPIC_API_KEY` | Backend API credential; required for Anthropic LLM mode | unset |
| `ANTHROPIC_MODEL` | Claude structured-output model ID; required for Anthropic LLM mode | unset |
| `OPENAI_API_KEY` | Backend API credential; required for OpenAI LLM mode | unset |
| `OPENAI_MODEL` | Structured-output model ID; required for OpenAI LLM mode | unset |
| `CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS` | Timeout per provider request, with at most one SDK retry | `60` |
| `CONTEXTCOMPASS_LLM_MAX_OUTPUT_TOKENS` | Output limit per inference call | `4096` |
| `CONTEXTCOMPASS_DB_PATH` | SQLite checkpoint/event database | `backend/data/contextcompass.sqlite3` |

LLM mode fails explicitly on missing configuration, refused/incomplete model output, invalid evidence, or invalid references. It never silently switches to deterministic results. Failed actions roll back messages, turns, ledger updates, and dependency changes; the UI displays a retryable error and retains the typed input.

## Intelligence modules and state ownership

The modules in `backend/app/intelligence/` return typed analysis; `ContextEngine` continues to own all state changes:

- `extraction.py`: extracts atomic goals, constraints, preferences, assumptions, and decisions from a source message. Every item must include a verbatim source quote. The engine assigns IDs, source turns, and user/AI origin. New AI assumptions and decisions are extracted separately from user context.
- `drift.py`: identifies equivalent context and explicit or implicit revisions. It checks model-returned context IDs and candidate indices. A revision marks the old item questionable and creates a pending event; the replacement does not enter the ledger until the user accepts it. Compatible new context can be added immediately.
- `dependencies.py`: classifies links as actual reliance, discussion, or revision. Only reliance creates dependencies; quoting an old assumption to reject it does not. Evidence must occur in the target output. When an answer reuses part of an earlier output, the model must explicitly select that parent's relevant dependency IDs. Unrelated premises from the same answer are not automatically inherited. Selected dependencies propagate into the existing context-to-message format with the weakest path strength preserved and the intermediate turn included in the rationale.
- `assistant.py`: generates general conversation replies and regenerates a selected output using reviewed context. Repairs append a new answer; original messages remain available. Other affected outputs remain unrepaired until selected. A repair that the tracer still links to accepted stale context is rejected.
- `schemas.py` and `provider.py`: define strict internal Pydantic contracts, a replaceable `StructuredLLM` protocol, and the `OpenAIStructuredLLM` adapter. `anthropic_provider.py` implements the same interface for Claude. All intelligence modules share the selected adapter; tests can inject a scripted implementation without changing the engine or frontend.

A typical turn extracts user context, detects drift when prior context exists, generates an answer, extracts new AI assumptions, and traces dependencies. This takes up to five sequential model calls. Repair uses up to three. Accept/keep actions need no model call, are idempotent, and preserve the existing review workflow. Repair requires an accepted update. A regenerated output can resolve multiple accepted stale dependencies on that same output, while dependencies on other outputs remain visible.

Accepting a revision preserves the context item's original user/AI authorship. Its `source_turn` points to evidence for the revised version, while the accepted drift event records user approval and links back to the original item. User approval does not turn an AI-authored assumption into a user-authored fact.

The impact panel groups all affected context items into one card per assistant answer, with a link back to the original answer and one regeneration action. It lists answers produced before each accepted change's trigger turn. Later change-review explanations remain in the conversation rather than appearing as earlier outputs to repair. The repair endpoint enforces the same temporal rule.

The public `AppState`, `ContextItem`, `DriftEvent`, and `Dependency` shapes and all endpoint paths remain unchanged. Existing recorded dependencies are not retrospectively reclassified when inference prompts change; start a fresh scenario to evaluate the updated tracing rules.

## Synthetic evaluation benchmark

The versioned dataset in `backend/evaluation/scenarios.json` contains **28 synthetic scenarios across seven domains**, with 14 revisions and 14 cases without drift. It covers travel/event budgets, workshop format, writing audience, software deployment, release timelines, and menu preferences. Cases include explicit/implicit revisions, hypothetical changes, negation, quoted claims, unrelated additions, and selective reuse of a prior answer.

Each case supplies a fixed history and context ledger, labels for extracted atoms and drift targets, a fixed assistant output with expected dependencies, and an optional repair rubric. These are draft annotations intended for human review, not validated research ground truth.

Repair rubrics preserve unchanged content present in the selected output. Scoped follow-up outputs are not required to repeat unrelated material from a broader earlier answer.

These development cases also guide prompt changes. Use a separate held-out scenario set for final model-performance claims.

From `backend`, validate the complete dataset **without credentials or network access**:

```bash
.venv/bin/python -m evaluation
```

To explicitly run one synthetic case against the model configured in `.env`:

```bash
.venv/bin/python -m evaluation --mode live --allow-network --env-file .env \
  --scenario travel_budget_implicit_revision \
  --output evaluation/results/claude-first-run.json
```

Omit `--scenario` to evaluate all 28 cases. Live mode makes multiple model requests per case; it is never part of routine tests. It calls the real extraction, drift, tracing, and repair modules against controlled fixture inputs. Dependency analysis uses fixed outputs, and repair uses an accepted gold update, so component scores are separate from end-to-end conversation success.

Re-score a saved report without any API calls:

```bash
.venv/bin/python -m evaluation --mode replay \
  --predictions evaluation/results/claude-first-run.json \
  --scenario travel_budget_implicit_revision \
  --output evaluation/results/rescored.json
```

Reports include dataset SHA-256, configured provider/model, prompt/schema fingerprint, raw structured predictions, stage durations/errors, extraction/drift/dependency TP/FP/FN and micro precision/recall/F1, and repair-rubric results. Undefined metrics are `null`. Extraction uses one-to-one matching against labeled concept patterns; drift and dependency scores compare fixture context IDs. Repairs check required concepts and forbidden assertions. Lexical checks can misjudge paraphrases or qualified statements: inspect the saved outputs and adjudicate semantic correctness manually before drawing research conclusions. Generated reports are ignored by Git.

## Persistent sessions and experiment logs

The browser remembers an opaque session ID, includes it in requests, and places a resume link in the URL. A browser profile without a saved ID opens the session-launch screen; tabs and browser restarts resume the saved conversation and its assigned condition. **New session** opens setup without changing the current session until **Start session** succeeds. Use it for each participant or independent task. **Reset conversation** clears the current conversation while preserving its assignment and experiment history. **Export session** downloads the complete event/checkpoint JSON for the active session.

SQLite saves the public state and internal turn/proposal-confidence data in the same transaction as each action event. Events record message submissions, acceptance/dismissal, repair, reset, no-ops, and failures, with UTC timestamps, action/inference durations, structured inference results, configured model ID, and a fingerprint of prompts and schemas. A failed inference saves an error event with unchanged state; a failed database write rolls back the in-memory action. Credentials and provider error bodies are not logged. Do not commit session exports or databases.

Researcher API additions:

| Endpoint | Behavior |
| --- | --- |
| `POST /api/sessions` with `{"condition":"ledger","participant_id":"P001","scenario_id":"task-a"}` | Creates an assigned session; study IDs are optional and `{}` still defaults to full ContextCompass |
| `GET /api/sessions/{id}` | Session metadata and latest event sequence |
| `GET /api/sessions/{id}/export` | Download metadata, event log, and all state checkpoints |
| `GET /api/sessions/{id}/replay/{sequence}` | Read a historical `AppState` without mutating the live session or calling a model |

Existing state/message/review/repair routes accept `X-ContextCompass-Session: {id}`; calls without a header use the backward-compatible `default` session. Sequence zero is the initial checkpoint. An imported legacy snapshot is labeled `session_imported`; actions before that import cannot be reconstructed. Session records are independent, but session IDs are not an authentication system. This remains a local pilot prototype; use one backend worker. Version checks reject conflicting writes rather than overwriting another process's work.

## Study conditions

The launch screen accepts a condition, an optional pseudonymous participant ID, and an optional scenario ID. These assignments are fixed at creation, survive reset/restart, and are included in session exports and action metadata. A scenario ID is a researcher label; it does not inject a script or assign stimuli automatically. Existing sessions without condition metadata resume as `full`.

| Condition | Interface | Backend behavior |
| --- | --- | --- |
| `chat` — Conventional chat | Conversation only | Ordinary reply generation; no context extraction, drift detection, or dependency tracing |
| `ledger` — Ledger baseline | Conversation and context/provenance ledger | Ordinary reply generation plus user/AI context extraction; no drift detection, impact analysis, or repair |
| `full` — Full ContextCompass | Ledger, drift review, downstream impact, selective repair | Existing review-aware context, drift, tracing, and repair workflow |

Chat and ledger use the exact same ordinary reply prompt and role/text history payload. Extracted ledger items do not feed back into baseline replies. The ledger baseline accumulates entries with source turns and does not automatically classify or supersede old entries when requirements change. Full ContextCompass uses the existing review-aware generation policy to honor accepted/dismissed changes. The full treatment therefore evaluates the combined review/state-management workflow, not solely the visibility of a widget.

The server rejects accept/dismiss/repair requests for both baseline conditions with HTTP 409, including direct API requests. There is no endpoint for changing an existing session's condition. All conditions use the centrally configured model/provider; the session form cannot override them. Keep that configuration fixed across a study cohort, and provide equivalent task instructions yourself. Deterministic mode supports interface pilots; it is not a model-performance comparison. See [the draft study protocol](docs/study_protocol.md) for condition verification, annotation guidelines, and remaining study preparation.

## Verification

```bash
cd backend
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

From `frontend`:

```bash
npm test
npm run build
```

Frontend tests use Node's built-in TypeScript stripping and test runner, verified with Node 24. They check grouping by answer, excluding later review replies, launch/resume metadata, failed-launch recovery, condition capabilities, and keeping other outputs visible after one repair.

Tests run offline without credentials. They cover the seeded deterministic scenario, a non-travel LLM workflow, AI provenance across accepted revisions, equivalent and compatible context, pending/accepted/dismissed transitions, scoped transitive dependencies, discussion versus reliance, selective repair of multiple stale assumptions on one answer, rollback, invalid evidence/references, provider selection, and the unchanged API contract. Transport tests exercise the real OpenAI and Anthropic SDKs against mocked HTTP responses, including structured schemas, refusals, timeouts, and incomplete responses. Claude tests also verify that confidence bounds are enforced after schema transformation. These tests verify integration behavior; they do not measure a live model's semantic accuracy.

## Research limitations and next milestone

State and interaction logs survive backend restarts in SQLite. Participant/session records, export, checkpoint replay, and the three fixed study conditions are available. Assignment is manual; randomized allocation, counterbalancing, task-completion markers, and post-task questionnaires are not implemented yet.

LLM calls send conversation and ledger data to the selected provider. OpenAI requests include `store=False`; Claude requests use the Anthropic Messages API. Full relevant history is supplied rather than silently truncated; latency and input size grow with the conversation and can exceed a model's context limit. Dependency analysis is a model judgment about expressed reliance, not access to the model's internal reasoning. Missed extraction or dependency edges can hide downstream impact, and model confidence is not calibrated. Live evaluation should measure explicit and implicit revisions, negation, hypotheticals, scope changes, unrelated additions, and repair quality before using model results as research ground truth.

Next: adjudicate the development labels, prepare held-out participant tasks and an assignment protocol, then use a usability pilot to refine the comparative study.

## Repository workflow

The project repository is [priyanshij20/contextcompass](https://github.com/priyanshij20/contextcompass). Completed, validated development changes are committed and pushed as we work. Local editor saves are not automatically uploaded.

For changes made outside an assisted session, review and commit them locally, then run `git push`. Keep credentials in the ignored `backend/.env`; `.env.example` documents the settings without containing credentials.
