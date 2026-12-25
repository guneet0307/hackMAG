import os
import sys
import unittest

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from main import app
from text_analyzer import analyze_pasted_text


class AnalyzeTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def analyze(self, text):
        response = self.client.post("/analyze-text", json={"text": text})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_normal_conversation(self):
        report = self.analyze("Ravi: Has anyone reviewed the fund filing?\nPriya: I am checking it before deciding.")
        self.assertEqual(report["input_type"], "pasted_text")
        self.assertGreaterEqual(report["total_messages"], 1)

    def test_guaranteed_weekly_returns(self):
        report = self.analyze("Guaranteed 30% weekly returns, completely risk-free.")
        self.assertTrue(report["flagged_messages"])

    def test_urgency_and_limited_slots(self):
        report = self.analyze("Only 3 limited slots left. Invest immediately. This is your last chance.")
        self.assertTrue(report["flagged_messages"])

    def test_suspicious_upi_payment_request(self):
        analysis = analyze_pasted_text("Please send an advance payment to growfund@fakebank.")
        self.assertIn("growfund@fakebank", analysis["upi_ids"])

    def test_url_extraction(self):
        report = self.analyze("Send your details here: http://offers.example.xyz/payout")
        self.assertIn("http://offers.example.xyz/payout", report["extracted_urls"])

    def test_multiline_message_is_preserved(self):
        text = "First line of the offer.\nSecond line explains the fictional payout.\nThird line has no guarantee."
        analysis = analyze_pasted_text(text)
        self.assertEqual(analysis["original_text"], text)
        self.assertEqual(analysis["messages"][0]["message"], text)

    def test_multiple_promotional_messages(self):
        text = (
            "Join now for guaranteed 20% profit with no risk.\n\n"
            "Join now for guaranteed 20% profit with no risk."
        )
        report = self.analyze(text)
        self.assertEqual(report["total_messages"], 2)

    def test_empty_text(self):
        response = self.client.post("/analyze-text", json={"text": "   "})
        self.assertEqual(response.status_code, 400)

    def test_very_long_text(self):
        report = self.analyze("ordinary financial discussion " * 300)
        self.assertEqual(report["input_type"], "pasted_text")

    def test_text_without_sender_or_timestamp(self):
        report = self.analyze("Please review audited filings before making an ordinary investment.")
        self.assertNotIn("Unknown", report["top_suspicious_senders"])
        self.assertEqual(report["total_messages"], 1)

    def test_exact_high_risk_regression_message(self):
        text = (
            "URGENT! Limited slots available! Invest 5000 today and get guaranteed "
            "30% weekly returns. No risk involved. Send payment to "
            "investhelp@okaxis. Join now: "
            "[https://example.com/invest](https://example.com/invest)"
        )
        analysis = analyze_pasted_text(text)

        self.assertIn("30%", analysis["percentages"])
        self.assertIn("5000", analysis["amounts"])
        self.assertIn("investhelp@okaxis", analysis["upi_ids"])
        self.assertIn("https://example.com/invest", analysis["urls"])

        report = self.analyze(text)
        self.assertNotEqual(report["risk_level"], "Low")
        self.assertIn("similarity", report["missing_categories"])
        self.assertIn("bursts", report["missing_categories"])

        claims = report["categories"]["claims"]["evidence"]["flagged_messages"]
        timeframe_reasons = [
            reason
            for claim in claims
            for reason in claim.get("reasons", [])
            if "unusually high return" in reason
        ]
        self.assertTrue(timeframe_reasons)
        self.assertIn("weekly timeframe", timeframe_reasons[0])
        self.assertNotIn("('today')", timeframe_reasons[0])

    def test_weekly_and_today_claim_wording_are_distinguished(self):
        from claim_checker import check_claims

        weekly = check_claims([{
            "timestamp": None,
            "sender": "Weekly",
            "message": "Guaranteed 30% weekly returns.",
        }])[0]
        today = check_claims([{
            "timestamp": None,
            "sender": "Today",
            "message": "Get 30% returns today.",
        }])[0]

        weekly_reasons = " ".join(weekly["reasons"])
        today_reasons = " ".join(today["reasons"])
        self.assertIn("weekly timeframe", weekly_reasons)
        self.assertIn("ultra-short timeframe", today_reasons)
        self.assertNotIn("('today')", weekly_reasons)


if __name__ == "__main__":
    unittest.main()
