import unittest

from pydantic import ValidationError

from app.intelligence.dependencies import DependencyTracer
from app.intelligence.drift import DriftDetector
from app.intelligence.extraction import ContextExtractor
from app.intelligence.provider import IntelligenceError
from app.intelligence.schemas import ExtractionResult, ContextCandidate
from app.models import AppState, ContextItem, ContextKind, Dependency, Message
from helpers import ScriptedLLM, candidate, context_link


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
                               "rationale": "Reuses room.", "evidence": "Reuse"}]})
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
                }]}
            self.llm.add("dependency_tracing", result)
            state.dependencies.extend(DependencyTracer(self.llm).trace(target, state))
            state.messages.append(target)
        self.assertEqual([d.strength for d in state.dependencies], ["possible"] * 3)


if __name__ == "__main__":
    unittest.main()
