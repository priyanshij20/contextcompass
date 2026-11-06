from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.engine import ContextEngine, WorkflowError
from app.intelligence import Intelligence
from app.intelligence.assistant import ORDINARY_CHAT_INSTRUCTIONS
from app.models import StudyCondition
from app.sessions import SessionRegistry
from app.storage import SessionStore
from helpers import ScriptedLLM, candidate, EMPTY_EXTRACTION

PROMPTS = [
    'I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.',
    'What kind of hotel should I choose?',
    'How long should I stay?',
    'My employer will reimburse the hotel separately.',
]


class ConditionEngineTests(unittest.TestCase):
    def test_demo_conditions_enforce_distinct_features_with_shared_baseline_replies(self):
        engines = {condition: ContextEngine(condition=condition) for condition in StudyCondition}
        for text in PROMPTS:
            for engine in engines.values():
                engine.send(text)
        chat, ledger, full = (engines[c] for c in StudyCondition)
        self.assertEqual(chat.state.context, [])
        self.assertTrue(ledger.state.context)
        for engine in [chat, ledger]:
            self.assertEqual(engine.state.drift_events, [])
            self.assertEqual(engine.state.dependencies, [])
            self.assertEqual(engine.turn, 8)
        self.assertEqual([m.text for m in chat.state.messages], [m.text for m in ledger.state.messages])
        self.assertEqual(len(full.state.drift_events), 1)
        self.assertEqual(len(full.state.dependencies), 2)

    def test_chat_calls_only_reply_while_ledger_adds_extraction_without_reply_leakage(self):
        calls = []
        for condition in [StudyCondition.chat, StudyCondition.ledger]:
            llm = ScriptedLLM()
            if condition == StudyCondition.ledger:
                llm.add('context_extraction', {'items': [candidate('Budget is $1000 including hotel', '$1000 including the hotel')]})
            llm.add('assistant_reply', {'text': 'Compare hotel costs with your trip budget.'})
            if condition == StudyCondition.ledger:
                llm.add('context_extraction', EMPTY_EXTRACTION)
            engine = ContextEngine(Intelligence(llm), condition=condition)
            engine.send(PROMPTS[0])
            index = next(i for i, call in enumerate(llm.calls) if call[0] == 'assistant_reply')
            calls.append((llm.instructions[index], llm.calls[index][1]))
            self.assertEqual(llm.instructions[index], ORDINARY_CHAT_INSTRUCTIONS)
            self.assertEqual(set(llm.calls[index][1]), {'messages'})
            self.assertFalse(llm.steps)
            self.assertEqual(engine.state.drift_events, [])
            self.assertEqual(engine.state.dependencies, [])
            self.assertEqual(bool(engine.state.context), condition == StudyCondition.ledger)
        self.assertEqual(calls[0], calls[1])

    def test_ledger_keeps_ai_provenance_and_cumulative_changes_without_review(self):
        llm = ScriptedLLM()
        engine = ContextEngine(Intelligence(llm), condition=StudyCondition.ledger)
        llm.add('context_extraction', {'items': [candidate('Budget includes venue', 'Budget includes venue')]})
        llm.add('assistant_reply', {'text': 'Assuming everyone can travel, reserve a room.'})
        llm.add('context_extraction', {'items': [candidate('Everyone can travel', 'everyone can travel', 'assumption')]})
        engine.send('Budget includes venue.')
        llm.add('context_extraction', {'items': [candidate('Sponsor covers venue', 'Sponsor covers venue')]})
        llm.add('assistant_reply', {'text': 'That frees funds for other workshop costs.'})
        llm.add('context_extraction', EMPTY_EXTRACTION)
        engine.send('Sponsor covers venue.')
        self.assertEqual(len(engine.state.context), 3)
        self.assertEqual((engine.state.context[1].origin, engine.state.context[1].source_turn), ('ai', 2))
        self.assertEqual(engine.state.drift_events, [])
        self.assertFalse(any(task in ['drift_detection', 'dependency_tracing'] for task, _ in llm.calls))

    def test_review_and_repair_are_blocked_even_for_direct_engine_calls(self):
        for condition in [StudyCondition.chat, StudyCondition.ledger]:
            engine = ContextEngine(condition=condition)
            for method in [engine.accept_drift, engine.dismiss_drift, engine.repair_dependency]:
                with self.subTest(condition=condition, method=method.__name__), self.assertRaises(WorkflowError):
                    method('any_id')
            with self.assertRaises(AttributeError):
                engine.condition = StudyCondition.full
            engine.reset()
            self.assertEqual(engine.condition, condition)


class ConditionSessionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'conditions.sqlite3'
        self.registry = SessionRegistry(SessionStore(self.path), ContextEngine)
        self.registry.initialize(ContextEngine())

    def test_assignment_and_ids_survive_restart_reset_and_export(self):
        for condition in StudyCondition:
            info = self.registry.create('P001', condition, 'nyc-budget-01')
            engine = self.registry.get(info['id'])
            engine.send(PROMPTS[0])
            engine.reset()
            restarted = SessionRegistry(SessionStore(self.path), ContextEngine)
            restored = restarted.get(info['id'])
            self.assertEqual(restored.condition, condition)
            self.assertEqual(restored._scenario_id, 'nyc-budget-01')
            export = self.registry.store.export(info['id'])
            self.assertEqual(export['session']['participant_id'], 'P001')
            for event in export['events']:
                self.assertEqual(event['metadata']['condition'], condition.value)
                self.assertEqual(event['metadata']['scenario_id'], 'nyc-budget-01')
                self.assertEqual(event['metadata']['reply_policy'], 'review_aware' if condition == StudyCondition.full else 'ordinary_chat')

    def test_legacy_metadata_defaults_to_full_without_rewriting_old_events(self):
        self.registry.store.create({'provider': 'deterministic'}, session_id='legacy')
        self.assertEqual(self.registry.get('legacy').condition, StudyCondition.full)
        self.assertEqual(self.registry.info('legacy')['metadata']['condition'], 'full')
        self.assertNotIn('condition', self.registry.store.export('legacy')['events'][0]['metadata'])

    def test_api_assigns_once_and_blocks_cross_condition_features(self):
        from app import main
        with patch.object(main, 'registry', self.registry), patch.object(main, 'engine', ContextEngine()), TestClient(main.app) as client:
            for condition in StudyCondition:
                created = client.post('/api/sessions', json={
                    'condition': condition.value, 'participant_id': ' P001 ', 'scenario_id': ' nyc-budget-01 ',
                })
                self.assertEqual(created.status_code, 201)
                info = created.json()
                self.assertEqual(info['participant_id'], 'P001')
                self.assertEqual(info['metadata']['scenario_id'], 'nyc-budget-01')
                headers = {'X-ContextCompass-Session': info['id']}
                for text in PROMPTS:
                    response = client.post('/api/message', headers=headers, json={'text': text})
                    self.assertEqual(response.status_code, 200)
                state = response.json()['state']
                self.assertEqual(set(state), {'messages', 'context', 'dependencies', 'drift_events'})
                if condition == StudyCondition.chat:
                    self.assertEqual(state['context'], [])
                if condition != StudyCondition.full:
                    self.assertEqual(state['drift_events'], [])
                    self.assertEqual(state['dependencies'], [])
                    for route in ['/api/drift/any/accept', '/api/drift/any/dismiss', '/api/dependency/any/repair']:
                        self.assertEqual(client.post(route, headers=headers).status_code, 409)
                self.assertEqual(client.patch(f'/api/sessions/{info["id"]}', json={'condition': 'full'}).status_code, 405)
                client.post('/api/reset', headers=headers)
                self.assertEqual(client.get(f'/api/sessions/{info["id"]}').json()['metadata']['condition'], condition.value)
            self.assertEqual(client.post('/api/sessions', json={'condition': 'unknown'}).status_code, 422)
            self.assertEqual(client.post('/api/sessions', json={'provider': 'override'}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
