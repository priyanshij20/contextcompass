import unittest

from app.engine import ContextEngine, WorkflowError
from app.intelligence import Intelligence
from app.intelligence.provider import IntelligenceError
from app.models import ContextItem, ContextKind, ContextStatus
from helpers import ScriptedLLM, candidate, context_link, EMPTY_DRIFT, EMPTY_EXTRACTION, EMPTY_TRACE


class DemoRegressionTests(unittest.TestCase):
    def setUp(self):
        self.engine = ContextEngine()
        for text in [
            "I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.",
            "What kind of hotel should I choose?", "How long should I stay?",
            "My employer will reimburse the hotel separately.",
        ]:
            self.engine.send(text)

    def test_seeded_workflow_and_idempotent_review(self):
        engine = self.engine
        state = engine.snapshot()
        self.assertEqual(len(state.messages), 8)
        self.assertEqual(len(state.dependencies), 2)
        event = state.drift_events[0]
        original = state.messages[3].text
        with self.assertRaises(WorkflowError):
            engine.repair_dependency(state.dependencies[0].id)
        engine.accept_drift(event.id)
        engine.accept_drift(event.id)
        engine.dismiss_drift(event.id)
        self.assertEqual(len(engine.state.context), 4)
        self.assertEqual(engine.state.drift_events[0].status, "accepted")
        dep = engine.state.dependencies[0]
        engine.repair_dependency(dep.id)
        engine.repair_dependency(dep.id)
        self.assertEqual(len(engine.state.messages), 9)
        self.assertEqual(engine.state.messages[3].text, original)
        self.assertFalse(engine.state.dependencies[1].repaired)

    def test_dismiss_and_reset(self):
        event = self.engine.state.drift_events[0]
        self.engine.dismiss_drift(event.id)
        self.engine.accept_drift(event.id)
        self.assertEqual(len(self.engine.state.context), 3)
        self.assertEqual(self.engine.state.context[1].status, ContextStatus.active)
        self.engine.reset()
        self.assertEqual(self.engine.turn, 0)
        self.assertEqual(self.engine.state.messages, [])


class LLMWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.llm = ScriptedLLM()
        self.engine = ContextEngine(Intelligence(self.llm))

    def first_turn(self):
        self.llm.add("context_extraction", {"items": [candidate(
            "Workshop budget is $600 including the venue", "$600 for an in-person workshop",
        )]})
        self.llm.add("assistant_reply", {"text": "Reserve a room costing at most $600."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", lambda p: {
            "context_links": [context_link(p["ledger"][0]["id"], "at most $600")],
            "message_links": [],
        })
        self.engine.send("We have $600 for an in-person workshop.")

    def changed_turn(self, trace=EMPTY_TRACE):
        self.llm.add("context_extraction", {"items": [candidate(
            "Sponsor covers venue costs separately", "pay for the venue separately",
        )]})
        self.llm.add("drift_detection", lambda p: {"matches": [], "proposals": [{
            "candidate_index": 0, "context_id": p["ledger"][0]["id"],
            "proposed_statement": "Workshop budget is $600 excluding the venue",
            "rationale": "Separate funding removes venue costs from the workshop budget.",
            "confidence": .85,
        }]})
        self.llm.add("assistant_reply", {"text": "Venue funding may have changed; review the proposed update."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", trace)
        self.engine.send("Our sponsor will pay for the venue separately.")

    def test_extraction_transitive_impact_and_selective_repair(self):
        self.first_turn()
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("assistant_reply", {"text": "Checklist: reserve that room and send invitations."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", lambda p: {"context_links": [], "message_links": [{
            "message_id": p["prior_outputs"][0]["id"], "label": "Workshop checklist",
            "strength": "possible", "rationale": "The checklist reuses the venue recommendation.",
            "evidence": "reserve that room",
        }]})
        self.engine.send("Write a checklist based on that recommendation.")
        self.changed_turn()
        state = self.engine.snapshot()
        self.assertEqual(len(state.context), 1)  # proposed replacement stays out of active ledger
        self.assertEqual(state.context[0].source_turn, 1)
        self.assertEqual(state.context[0].origin, "user")
        self.assertEqual(state.context[0].status, ContextStatus.questionable)
        self.assertEqual(len(state.dependencies), 2)
        self.assertEqual(state.dependencies[1].strength, "possible")
        self.assertIn("Via turn 2", state.dependencies[1].rationale)
        event = state.drift_events[0]
        self.assertEqual(event.trigger_turn, 5)
        self.engine.accept_drift(event.id)
        replacement = self.engine.state.context[-1]
        self.assertEqual(replacement.source_turn, 5)
        self.assertEqual(replacement.confidence, .85)
        self.assertEqual(self.engine.state.context[0].status, ContextStatus.superseded)

        self.llm.add("selective_repair", {"text": "Updated venue advice: choose a room under the sponsor's terms."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", lambda p: {
            "context_links": [context_link(replacement.id, "sponsor's terms")], "message_links": [],
        })
        before = [m.model_dump() for m in self.engine.state.messages]
        self.engine.repair_dependency(state.dependencies[0].id)
        self.assertEqual([m.model_dump() for m in self.engine.state.messages[:-1]], before)
        self.assertTrue(self.engine.state.dependencies[0].repaired)
        self.assertFalse(self.engine.state.dependencies[1].repaired)
        self.assertEqual(self.engine.state.dependencies[-1].context_id, replacement.id)
        self.assertFalse(self.llm.steps)

    def test_ai_assumptions_have_ai_provenance_and_same_output_dependency(self):
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("assistant_reply", {"text": "Assuming everyone can travel, reserve a room."})
        self.llm.add("context_extraction", {"items": [candidate(
            "Everyone can travel", "everyone can travel", kind="assumption", confidence=.65,
        )]})
        self.llm.add("dependency_tracing", lambda p: {
            "context_links": [context_link(p["ledger"][0]["id"], "everyone can travel")], "message_links": [],
        })
        self.engine.send("Suggest a workshop format.")
        item = self.engine.state.context[0]
        self.assertEqual((item.origin, item.source_turn, item.confidence), ("ai", 2, .65))
        self.assertEqual(self.engine.state.dependencies[0].context_id, item.id)

    def test_equivalent_context_is_not_duplicated(self):
        self.first_turn()
        self.llm.add("context_extraction", {"items": [candidate(
            "Workshop funds total $600", "still $600",
        )]})
        self.llm.add("drift_detection", lambda p: {"matches": [{
            "candidate_index": 0, "context_id": p["ledger"][0]["id"],
        }], "proposals": []})
        self.llm.add("assistant_reply", {"text": "Understood."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", EMPTY_TRACE)
        self.engine.send("The budget is still $600.")
        self.assertEqual(len(self.engine.state.context), 1)
        self.assertEqual(self.engine.state.context[0].source_turn, 1)

    def test_new_compatible_context_does_not_supersede(self):
        self.first_turn()
        self.llm.add("context_extraction", {"items": [candidate("Prefer a quiet room", "quiet room", "preference")]})
        self.llm.add("drift_detection", EMPTY_DRIFT)
        self.llm.add("assistant_reply", {"text": "We can prioritize a quiet room."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", EMPTY_TRACE)
        self.engine.send("I prefer a quiet room.")
        self.assertEqual(len(self.engine.state.context), 2)
        self.assertEqual(self.engine.state.drift_events, [])
        self.assertTrue(all(c.status == ContextStatus.active for c in self.engine.state.context))

    def test_failures_roll_back_all_stages_including_turns(self):
        self.first_turn()
        original = self.engine.snapshot().model_dump()
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("assistant_reply", {"text": "A new answer."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", IntelligenceError("dependency_tracing: failed"))
        with self.assertRaises(IntelligenceError):
            self.engine.send("Continue.")
        self.assertEqual(self.engine.snapshot().model_dump(), original)
        self.assertEqual(self.engine.turn, 2)

    def test_failed_repair_leaves_original_unrepaired(self):
        self.first_turn()
        self.changed_turn()
        self.engine.accept_drift(self.engine.state.drift_events[0].id)
        original = self.engine.snapshot().model_dump()
        self.llm.add("selective_repair", {"text": "Updated advice."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", IntelligenceError("dependency_tracing: failed"))
        with self.assertRaises(IntelligenceError):
            self.engine.repair_dependency(self.engine.state.dependencies[0].id)
        self.assertEqual(self.engine.snapshot().model_dump(), original)

    def test_failure_after_drift_detection_rolls_back_pending_event_and_metadata(self):
        self.first_turn()
        original = self.engine.snapshot().model_dump()
        with self.assertRaises(IntelligenceError):
            self.changed_turn(IntelligenceError("dependency_tracing: failed"))
        self.assertEqual(self.engine.snapshot().model_dump(), original)
        self.assertEqual(self.engine._proposal_confidence, {})
        self.assertEqual(self.engine.turn, 2)

    def test_pending_proposals_are_not_duplicated(self):
        self.first_turn()
        self.changed_turn()
        self.changed_turn()
        self.assertEqual(len(self.engine.state.drift_events), 1)
        self.assertEqual(len(self.engine.state.context), 1)

    def test_dismissal_is_visible_to_assistant_on_later_turns(self):
        self.first_turn()
        self.changed_turn()
        self.engine.dismiss_drift(self.engine.state.drift_events[0].id)
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("assistant_reply", {"text": "Keep venue costs within the retained budget."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", EMPTY_TRACE)
        self.engine.send("What should we do next?")
        payload = [p for task, p in self.llm.calls if task == "assistant_reply"][-1]
        self.assertEqual(payload["drift_events"][0]["status"], "dismissed")
        self.assertEqual(payload["context"][0]["status"], "active")

    def test_repair_still_depending_on_stale_context_is_rejected(self):
        self.first_turn()
        self.changed_turn()
        self.engine.accept_drift(self.engine.state.drift_events[0].id)
        original = self.engine.snapshot().model_dump()
        self.llm.add("selective_repair", {"text": "Keep the old $600 venue cap."})
        self.llm.add("context_extraction", EMPTY_EXTRACTION)
        self.llm.add("dependency_tracing", {
            "context_links": [context_link(self.engine.state.context[0].id, "$600 venue cap")],
            "message_links": [],
        })
        with self.assertRaises(IntelligenceError):
            self.engine.repair_dependency(self.engine.state.dependencies[0].id)
        self.assertEqual(self.engine.snapshot().model_dump(), original)

    def test_snapshot_is_isolated(self):
        self.engine.state.context.append(ContextItem(
            id="ctx", kind=ContextKind.goal, statement="Plan workshop", source_turn=1, origin="user",
        ))
        snapshot = self.engine.snapshot()
        snapshot.context[0].statement = "Mutated"
        self.assertEqual(self.engine.state.context[0].statement, "Plan workshop")


if __name__ == "__main__":
    unittest.main()
