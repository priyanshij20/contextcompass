# Evidence behind slide 3

These are **recorded development results**, not new measurements made while creating the presentation and not participant-study outcomes. The 28 synthetic cases were used in prompt refinement; they are not a held-out test set.

| Item | Recorded value |
| --- | --- |
| Report created (UTC) | 2026-11-06 22:47:23 |
| Local source report | `backend/evaluation/results/claude-full-check-c9679977.json` (ignored; not distributed) |
| Report SHA-256 | `10acae0d477812b83018c16faffa1eecdd3a0475f9eef4a38f5b3dfa5a0087b4` |
| Dataset SHA-256 | `8940c801eb5694b54434c6ad57a6fc7a1b3939938a31835f017b46fc38a90062` |
| Recorded configured provider/model | `AnthropicStructuredLLM` / `claude-sonnet-5-5` |
| Recorded prompt/schema fingerprint | `82fad9af13bae9e4bf6fbcca7f353e795acf129b8580ca79ccdffdef4cad6a08` |
| Scenarios | 28 across seven domains: 14 labeled revisions and 14 without drift |
| Runtime errors | 0 |
| Drift | TP 14; FP 0; FN 0 |
| Extraction | TP 18; FP 6; FN 3; micro F1 **0.80** |
| Dependency classification | TP 35; FP 0; FN 0 |
| Automated repair rubrics | 14/14 passed; report explicitly requires human review |

The model name above is the configuration recorded in that report, not a recommendation or claim about current model availability. Raw predictions and generated reports remain outside version control. This aggregate transcription contains no participant data or credentials.

Drift and dependency metrics compare context IDs against fixture labels. Extraction uses one-to-one lexical concept/category matches. Draft labels contain unresolved category and atom-granularity issues; a matched concept is not automatically a perfect semantic extraction. The slide deliberately includes extraction's lower score rather than implying uniformly perfect model performance.

Dependency tracing uses fixed assistant outputs. Repair receives accepted gold changes rather than relying on an automatically detected change. These are component checks; the numbers do not establish end-to-end conversation success, calibrated confidence, generalization, or reduced human effort. The current four-message travel recording demonstrates deterministic interface behavior, not live Claude inference.

No provider request was made to build or verify the presentation. Routine checks used the offline test suite, the offline dataset validator, and an isolated synthetic deterministic browser session.
