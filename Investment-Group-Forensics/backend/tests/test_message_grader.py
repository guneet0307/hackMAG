import unittest

from message_grader import SEVERITY_THRESHOLDS, grade_message


class MessageGraderTests(unittest.TestCase):
    def test_normal_message_is_low(self):
        result = grade_message("Hello everyone, the meeting starts at 10.", {}, False, [], False)
        self.assertEqual(result["grade"], "Low")
        self.assertLess(result["risk_score"], SEVERITY_THRESHOLDS["medium"])

    def test_single_claim_is_not_automatically_critical(self):
        result = grade_message(
            "Guaranteed 30% monthly returns.",
            {},
            False,
            ["guaranteed_returns"],
            False,
        )
        self.assertNotEqual(result["grade"], "Critical")

    def test_multiple_severe_indicators_are_critical(self):
        result = grade_message(
            "Guaranteed 200% profit today. Limited slots! Official admin. "
            "Send a release fee to unlock withdrawals.",
            {"Guaranteed-return claim": 0.9, "Suspicious social proof": 0.8},
            True,
            ["guaranteed_returns", "unrealistic_profit_percentage", "urgency_tactic"],
            True,
        )
        self.assertEqual(result["grade"], "Critical")
        self.assertGreaterEqual(result["risk_score"], 85)
        self.assertGreaterEqual(len(result["reasons"]), 3)

    def test_high_message_does_not_require_critical_combination(self):
        result = grade_message(
            "Guaranteed 30% weekly returns.",
            {"Guaranteed-return claim": 0.8},
            False,
            ["guaranteed_returns"],
            False,
        )
        self.assertIn(result["grade"], {"Medium", "High"})


if __name__ == "__main__":
    unittest.main()
