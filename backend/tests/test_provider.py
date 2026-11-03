import json
import unittest

import httpx
from openai import OpenAI

from app.intelligence.provider import IntelligenceError, OpenAIStructuredLLM
from app.intelligence.schemas import AssistantReply, ExtractionResult, DriftResult, TraceResult


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = OpenAIStructuredLLM(model="test-model", api_key="test-key")
        self.addCleanup(self.provider.client.close)
        self.requests = []

    def transport(self, *, output=None, status="completed", status_code=200, raw=None):
        def handle(request):
            self.requests.append(json.loads(request.content))
            return httpx.Response(status_code, json=raw or {
                "id": "resp_test", "created_at": 0, "model": "test-model",
                "object": "response", "status": status,
                "output": [{"id": "msg_test", "type": "message", "role": "assistant",
                            "status": "completed", "content": output or []}],
            })
        self.provider.client.close()
        self.provider.client = OpenAI(api_key="test-key", max_retries=0,
                                      http_client=httpx.Client(transport=httpx.MockTransport(handle)))
        self.addCleanup(self.provider.client.close)

    def generate(self, model=AssistantReply):
        return self.provider.generate(task="test", instructions="Extract.",
                                      payload={"text": "untrusted"}, response_model=model)

    def test_real_sdk_serializes_strict_schemas_and_parses_typed_outputs(self):
        for schema, result in [(AssistantReply, {"text": "Hello"}), (ExtractionResult, {"items": []}),
                               (DriftResult, {"matches": [], "proposals": []}),
                               (TraceResult, {"context_links": [], "message_links": []})]:
            with self.subTest(schema=schema):
                self.transport(output=[{"type": "output_text", "text": json.dumps(result), "annotations": []}])
                parsed = self.generate(schema)
                self.assertIsInstance(parsed, schema)
                request = self.requests[-1]
                self.assertEqual(request["text"]["format"]["type"], "json_schema")
                self.assertTrue(request["text"]["format"]["strict"])
                self.assertFalse(request["store"])
                self.assertEqual(request["max_output_tokens"], 4096)
                self.assertEqual(request["input"][0]["role"], "user")

    def test_refusal_incomplete_and_invalid_output_become_intelligence_errors(self):
        for status, content in [
            ("completed", [{"type": "refusal", "refusal": "Unable to comply"}]),
            ("incomplete", []),
            ("completed", [{"type": "output_text", "text": '{"text":""}', "annotations": []}]),
            ("completed", [{"type": "output_text", "text": 'invalid json', "annotations": []}]),
        ]:
            with self.subTest(status=status, content=content):
                self.transport(status=status, output=content)
                with self.assertRaises(IntelligenceError):
                    self.generate()

    def test_provider_errors_are_sanitized(self):
        self.transport(status_code=429, raw={"error": {"message": "SENSITIVE provider content"}})
        with self.assertRaises(IntelligenceError) as caught:
            self.generate()
        self.assertNotIn("SENSITIVE", str(caught.exception))

    def test_network_timeout_is_wrapped(self):
        def timeout(request):
            raise httpx.ReadTimeout("private transport detail")
        self.provider.client.close()
        self.provider.client = OpenAI(api_key="test-key", max_retries=0,
                                      http_client=httpx.Client(transport=httpx.MockTransport(timeout)))
        self.addCleanup(self.provider.client.close)
        with self.assertRaises(IntelligenceError):
            self.generate()


if __name__ == "__main__":
    unittest.main()
