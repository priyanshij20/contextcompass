import json
import unittest

import httpx2
from anthropic import Anthropic

from app.intelligence.anthropic_provider import AnthropicStructuredLLM
from app.intelligence.provider import DATA_BOUNDARY, IntelligenceError
from app.intelligence.schemas import AssistantReply, ExtractionResult, DriftResult, TraceResult


class AnthropicProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = AnthropicStructuredLLM(model="test-claude-model", api_key="test-key")
        self.addCleanup(self.provider.client.close)
        self.requests = []

    def transport(self, *, text='{"text":"Hello"}', stop_reason="end_turn", status_code=200):
        def handle(request):
            self.requests.append(json.loads(request.content))
            if status_code != 200:
                return httpx2.Response(status_code, json={"type": "error", "error": {
                    "type": "api_error", "message": "SENSITIVE provider content",
                }})
            return httpx2.Response(200, json={
                "id": "msg_test", "type": "message", "role": "assistant", "model": "test-claude-model",
                "content": [] if text is None else [{"type": "text", "text": text}],
                "stop_reason": stop_reason, "stop_sequence": None,
                "usage": {"input_tokens": 12, "output_tokens": 24},
            })
        self.provider.client.close()
        self.provider.client = Anthropic(api_key="test-key", max_retries=0,
            http_client=httpx2.Client(transport=httpx2.MockTransport(handle)))
        self.addCleanup(self.provider.client.close)

    def generate(self, schema=AssistantReply):
        return self.provider.generate(task="test", instructions="Analyze the conversation.",
            payload={"text": "untrusted conversation"}, response_model=schema)

    def test_real_sdk_parses_all_project_schemas_and_uses_messages_api(self):
        examples = [
            (AssistantReply, {"text": "Hello"}),
            (ExtractionResult, {"items": [{"kind": "constraint", "statement": "Budget is $600",
                "evidence": "$600", "confidence": .9}]}),
            (DriftResult, {"matches": [], "proposals": [{"candidate_index": 0,
                "context_id": "ctx_budget", "proposed_statement": "Budget excludes venue",
                "rationale": "Separate funding", "confidence": .8}]}),
            (TraceResult, {"context_links": [{"context_id": "ctx_budget", "label": "Room choice",
                "strength": "strong", "rationale": "Uses budget", "evidence": "room", "relation": "relies_on"}],
                "message_links": [{"message_id": "msg_prior", "relation": "discusses",
                    "dependency_ids": ["dep_budget"], "label": "Historical budget",
                    "strength": "possible", "rationale": "Discusses prior advice", "evidence": "prior"}]}),
        ]
        for schema, output in examples:
            with self.subTest(schema=schema):
                self.transport(text=json.dumps(output))
                result = self.generate(schema)
                self.assertIsInstance(result, schema)
                self.assertEqual(result.model_dump(mode="json"), output)
                request = self.requests[-1]
                self.assertEqual(request["model"], "test-claude-model")
                self.assertEqual(request["output_config"]["format"]["type"], "json_schema")
                self.assertEqual(request["max_tokens"], 4096)
                self.assertEqual(request["messages"], [{"role": "user",
                    "content": json.dumps({"text": "untrusted conversation"})}])
                self.assertIn(DATA_BOUNDARY, request["system"])

    def test_constraints_are_revalidated_after_schema_transformation(self):
        self.transport(text=json.dumps({"items": [{"kind": "constraint", "statement": "Budget",
            "evidence": "Budget", "confidence": 1.5}]}))
        with self.assertRaises(IntelligenceError):
            self.generate(ExtractionResult)

    def test_refusals_incomplete_and_invalid_responses_are_wrapped(self):
        cases = [
            ("refusal", "Unable to comply"),
            ("max_tokens", '{"text":"unfinished'),
            ("max_tokens", '{"text":"Complete JSON but incomplete turn"}'),
            ("end_turn", None),
            ("end_turn", '{"text":""}'),
            ("end_turn", '{"other":"missing required text"}'),
            ("end_turn", 'not JSON'),
        ]
        for stop_reason, text in cases:
            with self.subTest(stop_reason=stop_reason, text=text):
                self.transport(stop_reason=stop_reason, text=text)
                with self.assertRaises(IntelligenceError):
                    self.generate()

    def test_provider_errors_do_not_expose_response_bodies(self):
        for status_code in [401, 429, 500]:
            with self.subTest(status_code=status_code):
                self.transport(status_code=status_code)
                with self.assertRaises(IntelligenceError) as caught:
                    self.generate()
                self.assertNotIn("SENSITIVE", str(caught.exception))

    def test_timeouts_are_wrapped(self):
        def timeout(request):
            raise httpx2.ReadTimeout("SENSITIVE transport detail")
        self.provider.client.close()
        self.provider.client = Anthropic(api_key="test-key", max_retries=0,
            http_client=httpx2.Client(transport=httpx2.MockTransport(timeout)))
        self.addCleanup(self.provider.client.close)
        with self.assertRaises(IntelligenceError) as caught:
            self.generate()
        self.assertNotIn("SENSITIVE", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
