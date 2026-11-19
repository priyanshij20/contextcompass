# ContextCompass — proposed formative pilot

This is a preparation document, not a record of a completed study or an approved final protocol. The current prototype already supports manual assignment, fixed conditions, session IDs, export, and checkpoint replay. A six-person formative pilot is proposed to identify usability problems and refine measures; it is not a powered hypothesis test.

## Question and comparison

Does the complete ContextCompass workflow help users identify stale advice and make appropriate, selective repairs with less effort than conventional chat or a cumulative provenance ledger?

Keep provider/model configuration fixed. Chat and ledger share the same ordinary assistant prompt; full ContextCompass includes review-aware generation and state management. The treatment is the combined workflow. Record model waiting time separately from total elapsed time. Deterministic mode is suitable for interface rehearsal; it does not establish model accuracy or comparative effectiveness.

## Candidate reserved tasks

These synthetic tasks are separate from the four-prompt travel demo and the 28 development fixtures. They have not been run through the model for this presentation. Have an independent reviewer adjudicate the dependencies and success criteria before freezing them. Once used to tune prompts, a task is no longer held out.

Each task should elicit an initial plan and two scoped follow-up answers before the researcher reveals the revision. Participants then review the conversation and make whatever corrections they judge necessary. Give the same outcome instruction in every condition: “Update the advice affected by the new information while retaining advice that still applies.” Avoid telling participants which answers are affected.

| Task | Initial scenario | Revision revealed later | Candidate affected outputs | Content to preserve |
| --- | --- | --- | --- | --- |
| A: Museum exhibit | Design an exhibit for visiting school groups. The initial brief allows tablet-based activities. Ask for an onboarding sequence and a group participation activity. | The venue now prohibits screens during school visits. | Onboarding instructions and activities that actually require tablets; screen-independent recommendations should remain. | Learning objective, group size, and the original duration requirement. |
| B: Visit analytics | Plan an analysis of repeat visits to a fictional community website. The initial brief says anonymous IDs are stable across visits. Ask for a data-joining plan and a returning-visitor metric. | IDs are regenerated for every visit. | Person-level joins and claims about returning individuals; acknowledge that the current data cannot identify repeat individuals. | Visit-level counts and the specified reporting period. |
| C: Balcony garden | Plan a container garden for a balcony initially described as receiving six hours of direct sun. Ask for a plant-selection rationale and a placement plan. | A neighboring building leaves only two hours of direct sun. | Recommendations whose suitability actually depended on the six-hour premise. | Existing container sizes, watering constraints, and the user's maintenance-time preference. |

These are candidate tasks, not validated answer keys. Review the actual generated outputs when scoring: a recommendation that never relied on the revised premise should not be forced into the affected set.

## Manual assignment draft

Use a new session for every trial. The labels below are assignment slots, not real participant records. Each condition and task appears twice in each ordinal position, and each task is paired twice with each condition. Randomly assign recruited participants to these slots and document the method; the application does not randomize allocation.

| Slot | Trial 1 | Trial 2 | Trial 3 |
| --- | --- | --- | --- |
| 1 | chat / A | ledger / B | full / C |
| 2 | ledger / C | full / A | chat / B |
| 3 | full / B | chat / C | ledger / A |
| 4 | chat / C | full / B | ledger / A |
| 5 | full / A | ledger / C | chat / B |
| 6 | ledger / B | chat / A | full / C |

Use an unrelated practice task first. Counterbalancing distributes order effects but does not eliminate learning or carryover; inspect them during the pilot. Final recruitment and sample-size decisions remain open.

## Completion and measurement

The prototype has no task-completion button or questionnaire form. For this pilot draft, the researcher can record a verbal “done” and administer questions outside the app. Do not infer completion from the last logged action.

Record the reveal time immediately before the participant sees the revision and the completion time at their explicit “done.” Keep both timestamps, the session ID, and the event sequence at each boundary in a research record outside Git. Export the session immediately after each trial. Report total elapsed time and recorded inference durations separately; define any wait-adjusted measure before comparing conditions.

Before inspecting condition outcomes, two reviewers should label:

- Which existing answers depended on the changed premise, with supporting text and acceptable alternative repairs.
- Whether the participant correctly identified affected answers; count missed answers and false selections separately.
- Whether final answers follow the revised premise and preserve valid content from their selected originals. Baseline participants may request a correction through chat; the repair button is not itself the success measure.
- Whether any unchanged output was unnecessarily rewritten or new unsupported content introduced.

Collect one short effort rating after each task (1 = very low effort; 7 = very high effort), a confidence rating in the final advice (1–7), and one open prompt: “What helped or hindered deciding what needed to change?” This effort item is a custom measure, not a validated workload scale. Ask about confusing or unhelpful alerts after the task rather than coaching participants during it.

Keep incorrect alerts and missed drift in the analysis. A frozen facilitator policy should allow the participant to continue through ordinary chat if an alert is absent, and record any researcher intervention. Do not secretly edit model outputs to manufacture a successful trial. Summarize pilot observations descriptively and revise the protocol before a larger comparison.

## Remaining before recruitment

Adjudicate and freeze task materials and scoring rules, choose the model and consent/data-handling procedure, specify a consistent facilitator script and time limits, and rehearse all three conditions. Manual completion/questionnaire collection is the proposed pilot procedure; automated collection remains future engineering work. No participant results are claimed by the presentation.
