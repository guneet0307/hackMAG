import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from claim_checker import check_claims


def findings(text):
    return check_claims([{"timestamp": None, "sender": "Test", "message": text}])


class ClaimContextTests(unittest.TestCase):
    def test_negative_questions_are_not_promotions(self):
        for text in (
            "Is this investment risk-free?",
            "Are these returns guaranteed?",
            "Is this a scam?",
        ):
            with self.subTest(text=text):
                self.assertEqual(findings(text), [])

    def test_warnings_and_negation_are_not_promotions(self):
        for text in (
            "Beware of guaranteed returns.",
            "Do not trust risk-free investment offers.",
            "This is not risk-free.",
        ):
            with self.subTest(text=text):
                self.assertEqual(findings(text), [])

    def test_suspicious_quoted_claim_in_question_is_not_promotional(self):
        self.assertEqual(
            findings("Is it true they 'guarantee 40% monthly returns'?"),
            [],
        )

    def test_promotional_statements_remain_detected(self):
        cases = (
            "This investment is completely risk-free.",
            "We guarantee 40% monthly returns.",
            "Invest now, limited slots available.",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertTrue(findings(text), text)


if __name__ == "__main__":
    unittest.main()
