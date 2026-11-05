import unittest

from pydantic import ValidationError

from app.intelligence.dependencies import DependencyTracer
from app.intelligence.drift import DriftDetector
from app.intelligence.extraction import ContextExtractor
from app.intelligence.provider import IntelligenceError
from app.intelligence.schemas import ExtractionResult, ContextCandidate
from app.models import AppState, ContextItem, ContextKind, Dependency, Message
from helpers import ScriptedLLM, candidate, context_link, message_link


class IntelligenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.llm = ScriptedLLM()
        self.item = ContextItem(id="ctx_budget", kind=ContextKind.constraint,
                                statement="Budget includes venue", source_turn=1, origin="user")
        self.trigger = Message(id="msg_user", role="user", turn=3, text="Sponsor covers venue.")
        self.candidates = [ContextCandidate(**candidate("Sponsor covers venue", "covers venue"))]

    def test_extraction_rejects_fabricated_evidence_and_invalid_schema(self):
        self.llm.add("context_extraction", {"items": [candidate("Venue is free", "not present")]})
        with self.assertRaises(IntelligenceError):
            ContextExtractor(self.llm).extract(self.trigger, [], [])
        for invalid in [candidate("Claim", "Claim", confidence=1.5),
                        candidate("Claim", "Claim", kind="unknown"),
                        {**candidate("Claim", "Claim"), "source_turn": 999}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                ExtractionResult(items=[invalid])

    def test_ai_cannot_create_user_constraint(self):
        ai = Message(id="ai", turn=4, role="assistant", text="Venue is free.")
        self.llm.add("context_extraction", {"items": [candidate("Venue is free", "Venue is free")]})
        with self.assertRaises(IntelligenceError):
            ContextExtractor(self.llm).extract(ai, [], [])

    def proposal(self, **overrides):
        return {"context_id": self.item.id, "candidate_index": 0,
                "proposed_statement": "Budget excludes venue", "rationale": "Sponsor covers it.",
                "confidence": .8, **overrides}

    def test_drift_rejects_hallucinated_and_conflicting_references(self):
        results = [
            {"matches": [], "proposals": [self.proposal(context_id="invented")]},
            {"matches": [], "proposals": [self.proposal(candidate_index=8)]},
            {"matches": [], "proposals": [self.proposal(), self.proposal()]},
            {"matches": [{"candidate_index": 0, "context_id": self.item.id}],
             "proposals": [self.proposal()]},
            {"matches": [], "proposals": [self.proposal(proposed_statement=self.item.statement)]},
        ]
        for result in results:
            with self.subTest(result=result):
                self.llm.add("drift_detection", result)
                with self.assertRaises(IntelligenceError):
                    DriftDetector(self.llm).detect(self.trigger, self.candidates, [self.item])

    def test_trace_rejects_unknown_context_evidence_and_non_prior_parent(self):
        target = Message(id="target", role="assistant", turn=2, text="Choose a room.")
        state = AppState(context=[self.item], messages=[target])
        invalid = [
            {"context_links": [context_link("invented", "room")], "message_links": []},
            {"context_links": [context_link(self.item.id, "not present")], "message_links": []},
            {"context_links": [], "message_links": [{
                "message_id": target.id, "label": "Cycle", "strength": "strong",
                "rationale": "Self reference", "evidence": "room",
                "relation": "relies_on", "dependency_ids": [],
            }]},
        ]
        for result in invalid:
            with self.subTest(result=result):
                self.llm.add("dependency_tracing", result)
                with self.assertRaises(IntelligenceError):
                    DependencyTracer(self.llm).trace(target, state)

    def test_trace_deduplicates_and_preserves_strongest_supported_path(self):
        prior = Message(id="prior", turn=2, role="assistant", text="Choose a room.")
        target = Message(id="target", turn=4, role="assistant", text="Reuse that room.")
        state = AppState(context=[self.item], messages=[prior, target], dependencies=[Dependency(
            id="dep", context_id=self.item.id, message_id=prior.id, label="Room", strength="possible",
            rationale="Partially relies on funding.",
        )])
        self.llm.add("dependency_tracing", {"context_links": [
            context_link(self.item.id, "room", "possible"), context_link(self.item.id, "room", "strong"),
        ], "message_links": [{"message_id": prior.id, "label": "Reuse", "strength": "strong",
                               "rationale": "Reuses room.", "evidence": "Reuse",
                               "relation": "relies_on", "dependency_ids": ["dep"]}]})
        edges = DependencyTracer(self.llm).trace(target, state)
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0].strength, "strong")

    def test_multi_hop_strength_never_increases(self):
        state = AppState(context=[self.item])
        for index, strength in enumerate(["possible", "strong", "strong"], start=1):
            target = Message(id=f"msg_{index}", turn=index + 1, role="assistant", text="Reuse venue advice.")
            if index == 1:
                result = {"context_links": [context_link(self.item.id, "venue", strength)], "message_links": []}
            else:
                result = {"context_links": [], "message_links": [{
                    "message_id": state.messages[-1].id, "label": "Reuse", "strength": strength,
                    "rationale": "Uses previous advice.", "evidence": "Reuse",
                    "relation": "relies_on", "dependency_ids": [state.dependencies[-1].id],
                }]}
            self.llm.add("dependency_tracing", result)
            state.dependencies.extend(DependencyTracer(self.llm).trace(target, state))
            state.messages.append(target)
        self.assertEqual([d.strength for d in state.dependencies], ["possible"] * 3)

    def parent_state(self):
        location = ContextItem(id="ctx_location", kind=ContextKind.assumption,
            statement="Location matters more than amenities", source_turn=2, origin="ai")
        prior = Message(id="prior", turn=2, role="assistant", text="Budget advice and location advice.")
        target = Message(id="target", turn=4, role="assistant", text="Reuse the budget advice.")
        state = AppState(context=[self.item, location], messages=[prior, target], dependencies=[
            Dependency(id="dep_budget", context_id=self.item.id, message_id=prior.id,
                label="Budget advice", strength="strong", rationale="Uses budget."),
            Dependency(id="dep_location", context_id=location.id, message_id=prior.id,
                label="Location advice", strength="strong", rationale="Uses location preference."),
        ])
        return state, prior, target

    def test_reusing_one_part_of_answer_does_not_inherit_unrelated_assumptions(self):
        state, prior, target = self.parent_state()
        self.llm.add("dependency_tracing", {"context_links": [], "message_links": [
            message_link(prior.id, "budget advice", ["dep_budget"]),
        ]})
        edges = DependencyTracer(self.llm).trace(target, state)
        self.assertEqual([d.context_id for d in edges], [self.item.id])
        supplied = self.llm.calls[-1][1]["prior_dependencies"]
        self.assertEqual({d["id"] for d in supplied}, {"dep_budget", "dep_location"})

    def test_historical_discussion_and_revision_create_no_dependency(self):
        for relation in ["discusses", "revises"]:
            with self.subTest(relation=relation):
                state, prior, target = self.parent_state()
                self.llm.add("dependency_tracing", {"context_links": [
                    context_link(self.item.id, "budget advice", relation=relation),
                ], "message_links": [message_link(prior.id, "budget advice", ["dep_budget"], relation=relation)]})
                self.assertEqual(DependencyTracer(self.llm).trace(target, state), [])

    def test_inheritance_requires_explicit_dependency_selection(self):
        state, prior, target = self.parent_state()
        self.llm.add("dependency_tracing", {"context_links": [], "message_links": [
            message_link(prior.id, "budget advice", []),
        ]})
        self.assertEqual(DependencyTracer(self.llm).trace(target, state), [])

    def test_unknown_or_other_parents_dependency_is_rejected(self):
        state, prior, target = self.parent_state()
        other = Message(id="other", turn=3, role="assistant", text="Other advice.")
        state.messages.append(other)
        state.dependencies.append(Dependency(id="dep_other", context_id=self.item.id,
            message_id=other.id, label="Other advice", rationale="Different parent."))
        for dependency_id in ["invented", "dep_other"]:
            with self.subTest(dependency_id=dependency_id):
                self.llm.add("dependency_tracing", {"context_links": [], "message_links": [
                    message_link(prior.id, "budget advice", [dependency_id]),
                ]})
                with self.assertRaises(IntelligenceError):
                    DependencyTracer(self.llm).trace(target, state)


if __name__ == "__main__":
    unittest.main()
