import sqlite3
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from threading import Event, get_ident

from fastapi.testclient import TestClient

from app.engine import ContextEngine
from app.intelligence import Intelligence
from app.intelligence.provider import IntelligenceError
from app.sessions import SessionRegistry
from app.storage import SessionStore, StorageConflict
from helpers import ScriptedLLM


class SessionStorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'sessions.sqlite3'
        self.registry = SessionRegistry(SessionStore(self.path), ContextEngine)
        self.registry.initialize(ContextEngine())

    def test_restart_recovers_state_reviews_turns_and_repair(self):
        session = self.registry.create('P001')
        engine = self.registry.get(session['id'])
        for text in ['I plan a 4-day trip with a $1000 budget including hotel.',
                     'What kind of hotel should I choose?', 'How long should I stay?',
                     'My employer will reimburse the hotel separately.']:
            engine.send(text)
        event = engine.state.drift_events[0]
        engine.accept_drift(event.id)
        dep_id = engine.state.dependencies[0].id
        engine.repair_dependency(dep_id)
        before = engine.snapshot()
        restarted = SessionRegistry(SessionStore(self.path), ContextEngine)
        restarted.initialize(ContextEngine())
        restored = restarted.get(session['id'])
        self.assertEqual(restored.snapshot(), before)
        self.assertEqual(restored.turn, 9)
        restored.repair_dependency(dep_id)
        exported = restarted.store.export(session['id'])
        self.assertEqual(exported['session']['participant_id'], 'P001')
        self.assertEqual(exported['events'][-1]['outcome'], 'noop')
        self.assertEqual(restarted.store.replay(session['id'], 4).messages[-1].turn, 8)
        restored.reset()
        self.assertEqual(restored.snapshot().messages, [])
        self.assertEqual(len(restarted.store.replay(session['id'], 6).messages), 9)
        self.assertEqual(restarted.get('default').state.messages, [])

    def test_sessions_are_independent(self):
        first, second = self.registry.create(), self.registry.create()
        self.registry.get(first['id']).send('I plan a 4-day trip.')
        self.assertEqual(self.registry.get(second['id']).state.messages, [])
        self.assertNotEqual(first['id'], second['id'])

    def test_waiting_for_busy_session_does_not_block_another_session(self):
        first, second = self.registry.create(), self.registry.create()
        engine = self.registry.get(first['id'])
        original, waiting, owner = engine._lock, Event(), get_ident()

        class SignalingLock:
            def __enter__(self):
                if get_ident() != owner:
                    waiting.set()
                original.acquire()

            def __exit__(self, *args):
                original.release()

        engine._lock = SignalingLock()
        with ThreadPoolExecutor(max_workers=2) as pool:
            original.acquire()
            try:
                busy = pool.submit(self.registry.get, first['id'])
                self.assertTrue(waiting.wait(2))
                independent = pool.submit(self.registry.get, second['id'])
                self.assertEqual(independent.result(timeout=2).session_id, second['id'])
            finally:
                original.release()
            self.assertIs(busy.result(timeout=2), engine)

    def test_storage_failure_rolls_back_engine_and_database(self):
        session = self.registry.create()
        engine = self.registry.get(session['id'])
        before = engine.snapshot()
        with patch.object(self.registry.store, 'record', side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaises(sqlite3.OperationalError):
                engine.send('Hello')
        self.assertEqual(engine.snapshot(), before)
        self.assertEqual(engine.turn, 0)
        self.assertEqual(len(self.registry.store.export(session['id'])['events']), 1)

    def test_failed_inference_is_logged_without_partial_turn(self):
        llm = ScriptedLLM()
        llm.add('context_extraction', IntelligenceError('Failed'))
        registry = SessionRegistry(self.registry.store, lambda: ContextEngine(Intelligence(llm)))
        session = registry.create()
        engine = registry.get(session['id'])
        with self.assertRaises(IntelligenceError):
            engine.send('Hello')
        self.assertEqual(engine.turn, 0)
        event = registry.store.export(session['id'])['events'][-1]
        self.assertEqual(event['outcome'], 'error')
        self.assertEqual(event['state']['messages'], [])
        self.assertEqual(event['details']['inference'][0]['task'], 'context_extraction')
        self.assertGreaterEqual(event['duration_ms'], 0)
        self.assertEqual(len(event['metadata']['prompt_version']), 64)

    def test_stale_worker_cannot_overwrite_and_can_reload(self):
        session = self.registry.create()
        other = SessionRegistry(SessionStore(self.path), ContextEngine)
        stale = other.get(session['id'])
        self.registry.get(session['id']).send('First message')
        with self.assertRaises(StorageConflict):
            stale.send('Stale overwrite')
        self.assertEqual(stale.state.messages, [])
        refreshed = other.get(session['id'])
        self.assertEqual(refreshed.state.messages[0].text, 'First message')
        refreshed.send('Next message')
        self.assertEqual(len(self.registry.get(session['id']).state.messages), 4)

    def test_pending_proposal_confidence_survives_restart(self):
        engine = self.registry.get('default')
        engine.send('I plan a trip with a $1000 budget including hotel.')
        engine.send('My employer will reimburse the hotel separately.')
        event_id = engine.state.drift_events[0].id
        engine._proposal_confidence[event_id] = .42
        engine.accept_drift('unknown_event')  # checkpoint without resolving the proposal
        registry = SessionRegistry(SessionStore(self.path), ContextEngine)
        registry.initialize(ContextEngine())
        restored = registry.get('default')
        self.assertEqual(restored.state.drift_events[0].status, 'pending')
        restored.accept_drift(event_id)
        self.assertEqual(restored.state.context[-1].confidence, .42)

    def test_successful_inference_records_typed_results_and_latency(self):
        llm = ScriptedLLM()
        llm.add('context_extraction', {'items': []})
        llm.add('assistant_reply', {'text': 'Hello'})
        llm.add('context_extraction', {'items': []})
        registry = SessionRegistry(self.registry.store, lambda: ContextEngine(Intelligence(llm)))
        session = registry.create()
        registry.get(session['id']).send('Hello')
        event = registry.store.export(session['id'])['events'][-1]
        self.assertEqual(event['details']['inference'][1]['result'], {'text': 'Hello'})
        self.assertTrue(all(call['duration_ms'] >= 0 for call in event['details']['inference']))


class SessionAPITests(unittest.TestCase):
    def test_create_isolate_export_and_replay_through_existing_routes(self):
        with tempfile.TemporaryDirectory() as directory:
            from app import main
            registry = SessionRegistry(SessionStore(Path(directory) / 'api.sqlite3'), ContextEngine)
            with patch.object(main, 'registry', registry), patch.object(main, 'engine', ContextEngine()), TestClient(main.app) as client:
                first = client.post('/api/sessions', json={'participant_id': 'P002'}).json()
                second = client.post('/api/sessions', json={}).json()
                headers = {'X-ContextCompass-Session': first['id']}
                sent = client.post('/api/message', headers=headers, json={'text': 'Hello'})
                self.assertEqual(sent.status_code, 200)
                self.assertEqual(set(sent.json()), {'state'})
                self.assertEqual(client.get('/api/state', headers={'X-ContextCompass-Session': second['id']}).json()['messages'], [])
                exported = client.get(f'/api/sessions/{first["id"]}/export')
                self.assertEqual(exported.json()['events'][-1]['action'], 'send')
                self.assertIn('attachment', exported.headers['content-disposition'])
                replay = client.get(f'/api/sessions/{first["id"]}/replay/1').json()
                self.assertEqual(replay, sent.json()['state'])
                self.assertEqual(client.get('/api/state', headers={'X-ContextCompass-Session': 'missing'}).status_code, 404)
                self.assertEqual(client.get(f'/api/sessions/{first["id"]}/replay/99').status_code, 404)


if __name__ == '__main__':
    unittest.main()
