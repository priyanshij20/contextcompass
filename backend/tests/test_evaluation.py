import hashlib
from contextlib import ExitStack, redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.schema import DATASET, load_scenarios
from evaluation.scoring import score, metrics
from evaluation.runner import main, predict
from app.intelligence import Intelligence
from app.intelligence.provider import IntelligenceError
from helpers import ScriptedLLM, EMPTY_TRACE


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(redirect_stdout(io.StringIO()))
        stack.enter_context(redirect_stderr(io.StringIO()))

    def test_dataset_covers_positive_negative_and_scoped_cases(self):
        cases = load_scenarios()
        self.assertEqual(len(cases), 28)
        self.assertEqual(len({s.domain for s in cases}), 7)
        tags = {tag for case in cases for tag in case.tags}
        self.assertTrue({'implicit_revision', 'explicit_revision', 'hypothetical', 'negation',
                         'quoted_claim', 'unrelated_addition', 'scoped_inheritance'} <= tags)
        self.assertEqual(sum(bool(s.expected_drift) for s in cases), 14)

    def test_default_validate_never_constructs_provider(self):
        with patch('app.config.create_engine', side_effect=AssertionError('network path reached')):
            report = main([])
        self.assertFalse(report['network_used'])
        with self.assertRaises(SystemExit):
            main(['--mode', 'live'])

    def test_wrong_and_duplicate_predictions_do_not_get_perfect_scores(self):
        case = load_scenarios()[0]
        candidate = {'kind': 'constraint', 'statement': 'Total budget is $1500'}
        result = score(case, {'extraction': [candidate, candidate], 'drift': ['invented'],
                             'dependencies': [], 'repair': 'Keep the old advice.'})
        self.assertEqual(result['extraction'], {'tp': 1, 'fp': 1, 'fn': 0})
        self.assertEqual(result['drift'], {'tp': 0, 'fp': 1, 'fn': 1})
        self.assertFalse(result['repair']['passed'])
        self.assertIsNone(metrics([{'tp': 0, 'fp': 0, 'fn': 0}])['precision'])

    def test_repair_cannot_pass_by_mentioning_new_values_while_preserving_stale_claim(self):
        case = load_scenarios()[0]
        result = score(case, {'repair': 'The total trip budget is $1000. Compare a $1500 budget near public transit.'})
        self.assertTrue(all(result['repair']['required_groups_met']))
        self.assertTrue(result['repair']['forbidden_matches'])
        self.assertFalse(result['repair']['passed'])

    def test_scoped_repair_does_not_have_to_repeat_unrelated_prior_content(self):
        case = next(s for s in load_scenarios() if s.id == 'travel_budget_implicit_revision')
        result = score(case, {'repair': 'The employer reimburses the hotel separately, outside the $1000 personal budget.'})
        self.assertTrue(result['repair']['passed'])
        # The original, broader output contains transit advice that must be
        # preserved when repairing that output rather than the scoped follow-up.
        broader = load_scenarios()[0]
        self.assertFalse(score(broader, {'repair': 'The trip budget is now $1500.'})['repair']['passed'])

    def test_scoring_saved_predictions_is_offline_and_checks_dataset_hash(self):
        cases = load_scenarios()
        data = {'dataset_sha256': hashlib.sha256(DATASET.read_bytes()).hexdigest(),
                'predictions': [{'id': c.id, 'extraction': [], 'drift': [], 'dependencies': []} for c in cases]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'predictions.json'
            path.write_text(json.dumps(data))
            with patch('app.config.create_engine', side_effect=AssertionError('network path reached')):
                report = main(['--mode', 'replay', '--predictions', str(path)])
            self.assertEqual(report['summary']['drift']['fn'], 14)
            data['dataset_sha256'] = 'wrong'
            path.write_text(json.dumps(data))
            with self.assertRaises(SystemExit):
                main(['--mode', 'replay', '--predictions', str(path)])

    def test_model_failure_is_explicit_and_other_components_continue(self):
        case = next(s for s in load_scenarios() if not s.expected_drift)
        llm = ScriptedLLM()
        llm.add('context_extraction', IntelligenceError('Unavailable'))
        llm.add('dependency_tracing', EMPTY_TRACE)
        result = predict(case, Intelligence(llm))
        self.assertEqual(result['errors'][0]['stage'], 'extraction')
        self.assertEqual(result['errors'][1]['type'], 'SkippedAfterExtractionFailure')
        self.assertIn('dependencies', result['stages'])
        self.assertFalse(llm.steps)


if __name__ == '__main__':
    unittest.main()
