import unittest
from relay.evaluate import evaluate

class EvaluationTests(unittest.TestCase):
    def test_synthetic_suite(self):
        result=evaluate()
        self.assertEqual(result["total"],24)
        self.assertEqual(result["metrics"]["top1"],24)
        self.assertEqual(result["metrics"]["decision_pass"],24)
        self.assertEqual(result["metrics"]["citations_valid"],24)
    def test_evaluation_disclaimer(self):
        self.assertIn("Not independent",evaluate()["scope"])
