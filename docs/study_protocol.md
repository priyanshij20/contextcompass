# ContextCompass study setup — working draft

This document describes the implemented conditions and the preparation still needed for a comparative HCI study. It is not a completed participant-study protocol.

## Launch and assignment

1. Fix the backend provider/model configuration for the cohort. Use a new session for each participant/task/condition trial.
2. Open **New session**, select the assigned condition, and enter pseudonymous participant and scenario IDs if needed.
3. Start the session. The condition and IDs cannot be edited in place. Returning to setup and cancelling preserves the previous session; starting another session creates a separate record.
4. Supply the task instructions independently. The scenario field labels the record and does not generate task content.
5. Export the session after the trial and retain the resume URL for inspection. Reset clears the current conversation but keeps the same assignment and the prior event history.

Opening an existing resume URL loads its stored assignment; it does not offer a mid-conversation selector. Sessions created before conditions were added use full ContextCompass.

## Operational definitions

| Condition | Visible features | Analysis and response policy |
| --- | --- | --- |
| Conventional chat | Messages, composer, common session controls | Role/text conversation history goes to the ordinary assistant; context extraction and drift/tracing are skipped |
| Ledger baseline | Chat plus cumulative context entries and source turns | User/AI extraction observes the conversation; the assistant receives exactly the same ordinary reply prompt and message payload as conventional chat |
| Full ContextCompass | Ledger plus review modal, impact cards, selective repair | The existing review-aware assistant uses the ledger and explicit review decisions; drift and dependency analyses are enabled |

The baseline ledger is read-only and cumulative. Contradictory statements can coexist with different source turns. It does not silently supersede old context or ask users to accept an update. Both baselines reject review and repair actions at the API as well as omitting the UI controls.

The comparison tests the complete ContextCompass intervention, including state management and review-aware generation. It does not isolate the causal contribution of each widget. Model configuration and task materials should stay consistent across conditions. Logs identify the condition, scenario, participant, configured model, reply policy, and prompt/schema bundle version so runs can be audited.

Successful LLM turns use one call in chat, three in the ledger baseline, and up to five in full ContextCompass. Per-action and per-inference durations are logged. Account for these different waiting times when defining task-time measures; the conditions do not have equal computational latency.

## Condition verification

Use the four development prompts in the README in a fresh session for each condition:

- Conventional chat: no ledger, drift dialog, impact cards, or repair actions.
- Ledger baseline: context and source turns appear; the reimbursement message does not trigger a review dialog or impact cards.
- Full ContextCompass: the reimbursement message can trigger review; accepting a change reveals earlier affected answers; repairing one answer appends a revision while leaving other affected answers available.

Reset and reload each session to verify that its assignment persists. Verify that exports contain the expected IDs and condition on action events. Automated checks use temporary SQLite databases and synthetic/scripted inference; routine validation must not call live models with participant data.

## Draft annotation guidelines

These guidelines need adjudication before changing the development dataset or claiming held-out model accuracy:

- **Goal:** a desired outcome or task, such as choosing a hotel or adapting a guide for beginners.
- **Constraint:** an explicit limit, prerequisite, or stated fact affecting feasibility, including budgets, payment arrangements, deadlines, or deployment restrictions. A future-tense user assertion is not automatically an assumption.
- **Preference:** a desired tradeoff that can be negotiated, such as a quiet room.
- **Assumption:** an unstated or uncertain premise introduced by inference. Keep authorship distinct from user approval.
- **Decision:** a committed choice. An imperative change can reasonably express both a decision and a resulting constraint; specify acceptable categories before scoring instead of deciding them after seeing model outputs.

Label independently meaningful clauses as separate atoms. For example, “readers have never programmed” and “readers do not know technical vocabulary” are two grounded facts; extracting both should not automatically count as duplication. Record accepted category alternatives explicitly. A hypothetical, quotation, or negated change does not establish a new commitment merely by mentioning it.

Dependency labels should identify actual reliance on a premise, not discussion or rejection of old advice. Repair rubrics should preserve unchanged content present in the selected output without requiring unrelated content from another output to be repeated. Keep historical reports immutable and associate revised annotations with a new dataset hash.

## Before a participant pilot

Prepare a held-out task set separate from the four-prompt demonstration and the 28 development scenarios used for prompt refinement. Specify task instructions, assignment/order, success criteria, and the handling of false alerts and missed drift. Define a task-completion signal and post-task questions before collecting completion-time or perceived-effort outcomes; the current log's last action is not an explicit completion marker.

Random allocation, counterbalancing, task completion, and questionnaire collection remain separate implementation/protocol work. The current launch screen supports manual researcher assignment and verifies the three interaction paths.
