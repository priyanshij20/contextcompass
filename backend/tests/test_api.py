import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import create_engine
from app.engine import ContextEngine
from app.intelligence import Intelligence
from app.intelligence.anthropic_provider import AnthropicStructuredLLM
from app.intelligence.provider import IntelligenceError, OpenAIStructuredLLM
from app.models import AppState
from helpers import ScriptedLLM


class ConfigurationTests(unittest.TestCase):
    def test_default_requires_no_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(create_engine().intelligence)

    def test_invalid_configuration_fails_explicitly(self):
        for config in [{"CONTEXTCOMPASS_ENGINE": "typo"}, {"CONTEXTCOMPASS_ENGINE": "llm"},
                       {"CONTEXTCOMPASS_ENGINE": "llm", "OPENAI_API_KEY": "test", "OPENAI_MODEL": "test",
                        "CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS": "nan"}]:
            with self.subTest(config=config), patch.dict(os.environ, config, clear=True):
                with self.assertRaises(ValueError):
                    create_engine()

    def test_llm_configuration_constructs_services_without_network(self):
        with patch.dict(os.environ, {"CONTEXTCOMPASS_ENGINE": "llm", "OPENAI_API_KEY": "test",
                                     "OPENAI_MODEL": "test-model"}, clear=True):
            engine = create_engine()
            self.assertIsNotNone(engine.intelligence)
            self.assertIsInstance(engine.intelligence.extractor.llm, OpenAIStructuredLLM)
            engine.intelligence.extractor.llm.client.close()

    def test_anthropic_configuration_requires_only_anthropic_credentials(self):
        with patch.dict(os.environ, {"CONTEXTCOMPASS_ENGINE": "llm",
                                     "CONTEXTCOMPASS_LLM_PROVIDER": "anthropic",
                                     "ANTHROPIC_API_KEY": "test-key",
                                     "ANTHROPIC_MODEL": "test-claude-model",
                                     "CONTEXTCOMPASS_LLM_TIMEOUT_SECONDS": "25",
                                     "CONTEXTCOMPASS_LLM_MAX_OUTPUT_TOKENS": "2048"}, clear=True):
            engine = create_engine()
            provider = engine.intelligence.extractor.llm
            self.addCleanup(provider.client.close)
            self.assertIsInstance(provider, AnthropicStructuredLLM)
            self.assertEqual(provider.model, "test-claude-model")
            self.assertEqual(provider.max_output_tokens, 2048)
            self.assertEqual(provider.client.timeout, 25)
            self.assertEqual(provider.client.max_retries, 1)
            self.assertIs(engine.intelligence.drift_detector.llm, provider)
            self.assertIs(engine.intelligence.dependency_tracer.llm, provider)
            self.assertIs(engine.intelligence.assistant.llm, provider)

    def test_provider_selection_is_explicit_without_cross_provider_fallback(self):
        configs = [
            ({"CONTEXTCOMPASS_LLM_PROVIDER": "unknown"}, "must be openai or anthropic"),
            ({"CONTEXTCOMPASS_LLM_PROVIDER": "anthropic", "OPENAI_API_KEY": "test",
              "OPENAI_MODEL": "test"}, "ANTHROPIC_API_KEY and ANTHROPIC_MODEL"),
            ({"CONTEXTCOMPASS_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "test"},
             "ANTHROPIC_API_KEY and ANTHROPIC_MODEL"),
            ({"CONTEXTCOMPASS_LLM_PROVIDER": "openai", "ANTHROPIC_API_KEY": "test",
              "ANTHROPIC_MODEL": "test"}, "OPENAI_API_KEY and OPENAI_MODEL"),
        ]
        for config, error in configs:
            with self.subTest(config=config), patch.dict(os.environ,
                    {"CONTEXTCOMPASS_ENGINE": "llm", **config}, clear=True):
                with self.assertRaisesRegex(ValueError, error):
                    create_engine()


class APIContractTests(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, {"CONTEXTCOMPASS_ENGINE": "deterministic"}):
            from app import main
        self.main = main
        self.engine = ContextEngine()
        self.patch = patch.object(main, "engine", self.engine)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.client = TestClient(main.app)

    def test_existing_contract_and_demo_routes(self):
        self.assertEqual(self.client.get("/api/state").json(), AppState().model_dump())
        for text in ["I plan a 4-day trip with a $1000 budget including hotel.",
                     "What kind of hotel should I choose?", "My employer will reimburse the hotel separately."]:
            response = self.client.post("/api/message", json={"text": text})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(set(response.json()), {"state"})
        state = response.json()["state"]
        self.assertEqual(set(state), {"messages", "context", "dependencies", "drift_events"})
        event, dep = state["drift_events"][0], state["dependencies"][0]
        repair = f'/api/dependency/{dep["id"]}/repair'
        self.assertEqual(self.client.post(repair).status_code, 409)
        self.assertEqual(self.client.post(f'/api/drift/{event["id"]}/accept').status_code, 200)
        self.assertEqual(self.client.post(repair).status_code, 200)
        self.assertEqual(self.client.post("/api/reset").json()["state"], AppState().model_dump())

    def test_empty_message_and_model_failure_do_not_mutate_state(self):
        self.assertEqual(self.client.post("/api/message", json={"text": "  "}).status_code, 400)
        llm = ScriptedLLM()
        llm.add("context_extraction", IntelligenceError("context_extraction: inference failed. Please retry."))
        self.engine.intelligence = Intelligence(llm)
        response = self.client.post("/api/message", json={"text": "Hello"})
        self.assertEqual(response.status_code, 502)
        self.assertIn("detail", response.json())
        self.assertEqual(self.client.get("/api/state").json(), AppState().model_dump())


if __name__ == "__main__":
    unittest.main()
