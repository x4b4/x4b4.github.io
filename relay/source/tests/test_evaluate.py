import unittest
from relay.evaluate import evaluate

class EvaluationTests(unittest.TestCase):
    def test_synthetic_suite(self):
        result=evaluate()
        self.assertEqual(result["total"],52)
        self.assertEqual(result["metrics"]["top1"],52)
        self.assertEqual(result["metrics"]["decision_pass"],52)
        self.assertEqual(result["metrics"]["citations_valid"],52)
    def test_evaluation_disclaimer(self):
        self.assertIn("Not independent",evaluate()["scope"])

class AnswerGroundingTests(unittest.TestCase):
    def test_tailored_reply_and_reason(self):
        from relay.engine import generate
        network=generate("VPN connection up but internal application unavailable")
        mail=generate("Outlook mailbox and calendar not syncing")
        secure=generate("Unexpected MFA prompts I did not request")
        self.assertIn("VPN",network["reply"])
        self.assertIn("email on the web",mail["reply"].lower())
        self.assertNotEqual(network["reply"],mail["reply"])
        self.assertIn("deny any sign-in",secure["reply"])
        self.assertIn("security problem",secure["reason"])
    def test_unknown_clarifies_rather_than_confidence(self):
        from relay.engine import generate
        self.assertIn("doesn't say enough",generate("Something weird happened")["reason"])
