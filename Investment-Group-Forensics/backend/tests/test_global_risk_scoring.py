import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from chat_parser import parse_chat_text
from claim_checker import check_claims
from risk_scoring import assess_risk
from telegram_html_parser import parse_telegram_html
from telegram_parser import parse_telegram_json
from text_analyzer import analyze_pasted_text


SUSPICIOUS = (
    "Guaranteed 40% monthly returns. Zero risk investment. "
    "No chance of losing money. Double your money in 7 days. "
    "Limited slots available. Act immediately."
)
NORMAL = "Please review the filing and compare ordinary investment risks."


def assess_records(records):
    claims = check_claims(records)
    return assess_risk(
        parsed_messages=records,
        similarity_results=[],
        burst_results={"burst_windows": [], "burst_senders": []},
        claim_results=claims,
        link_results={
            "suspicious_links": [],
            "repeated_links": [],
            "repeated_domains": [],
        },
    )


class GlobalRiskScoringTests(unittest.TestCase):
    def test_whatsapp_telegram_and_pasted_text_comparable(self):
        whatsapp = parse_chat_text(
            f"15/01/2026, 09:00 - Alice: {SUSPICIOUS}\n"
            f"15/01/2026, 09:01 - Alice: {NORMAL}",
            mask_senders=False,
        )
        telegram_json = parse_telegram_json(
            {
                "name": "Test Chat",
                "type": "private_chat",
                "messages": [
                    {"id": 1, "type": "message", "date": "2026-01-15T09:00:00",
                     "from": "Alice", "text": SUSPICIOUS},
                    {"id": 2, "type": "message", "date": "2026-01-15T09:01:00",
                     "from": "Alice", "text": NORMAL},
                ],
            },
            mask_senders=False,
        )
        telegram_html = parse_telegram_html(
            """
            <html><body><div class="page_header"><div class="text bold">Test Chat</div></div>
            <div class="history">
              <div class="message default clearfix">
                <div class="body"><div class="pull_right date details" title="15.01.2026 09:00:00 UTC">09:00</div>
                <div class="from_name">Alice</div><div class="text">""" + SUSPICIOUS + """</div></div>
              </div>
              <div class="message default clearfix">
                <div class="body"><div class="pull_right date details" title="15.01.2026 09:01:00 UTC">09:01</div>
                <div class="from_name">Alice</div><div class="text">""" + NORMAL + """</div></div>
              </div>
            </div></body></html>
            """,
            mask_senders=False,
        )
        pasted = analyze_pasted_text(SUSPICIOUS)["messages"]

        reports = [
            assess_records(whatsapp),
            assess_records(telegram_json),
            assess_records(telegram_html),
            assess_records(pasted),
        ]
        suspicious_claim_scores = [
            report["categories"]["claims"]["score"] for report in reports
        ]
        self.assertTrue(all(score >= 25.0 for score in suspicious_claim_scores))
        self.assertEqual(len(set(suspicious_claim_scores)), 1)

    def test_normal_pasted_text_remains_low(self):
        report = assess_records(analyze_pasted_text(NORMAL)["messages"])
        self.assertEqual(report["overall_score"], 0.0)
        self.assertEqual(report["risk_level"], "Low")

    def test_claim_within_message_diversity_does_not_reach_claim_high_cap(self):
        claim = {
            "timestamp": None,
            "sender": "One",
            "message": "One high-risk message",
            "detected_claims": [
                "guaranteed_returns",
                "risk_free_investment",
                "double_your_money",
                "urgency_tactic",
                "unrealistic_return_timeframe",
            ],
            "risk_level": "High",
        }
        report = assess_risk(
            parsed_messages=[claim],
            similarity_results=[],
            burst_results={"burst_windows": [], "burst_senders": []},
            claim_results=[claim],
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
        )
        self.assertEqual(report["categories"]["claims"]["score"], 42.0)
        self.assertEqual(report["overall_score"], 42.0)

    def test_independent_messages_and_corroboration_are_separate(self):
        claims = []
        for index in range(5):
            claims.append({
                "timestamp": None,
                "sender": f"Sender {index}",
                "message": f"Independent suspicious message {index}",
                "detected_claims": [f"category_{index}"],
                "risk_level": "High",
            })
        report = assess_risk(
            parsed_messages=claims,
            similarity_results=[],
            burst_results={"burst_windows": [], "burst_senders": []},
            claim_results=claims,
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
        )
        self.assertEqual(report["categories"]["claims"]["score"], 60.0)
        self.assertEqual(report["overall_score"], 60.0)

    def test_clean_and_missing_category_coverage_are_distinct(self):
        clean = assess_risk(
            parsed_messages=[],
            similarity_results=[],
            burst_results={"burst_windows": [], "burst_senders": []},
            claim_results=[],
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
        )
        self.assertTrue(all(
            status == "analyzed_clean"
            for status in clean["category_coverage"].values()
        ))

        missing = assess_risk(
            parsed_messages=[],
            claim_results=[],
        )
        self.assertIn("similarity", missing["missing_categories"])
        self.assertEqual(missing["category_coverage"]["similarity"], "not_provided")

    def test_failed_and_unavailable_coverage_are_not_clean(self):
        report = assess_risk(
            parsed_messages=[],
            similarity_results=[],
            burst_results={"burst_windows": [], "burst_senders": []},
            claim_results=[],
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
            category_statuses={
                "similarity": "failed",
                "bursts": "unavailable",
                "claims": "analyzed_clean",
                "links": "analyzed_clean",
            },
        )
        self.assertEqual(report["category_coverage"]["similarity"], "failed")
        self.assertEqual(report["category_coverage"]["bursts"], "unavailable")
        self.assertIn("similarity", report["missing_categories"])
        self.assertIn("bursts", report["missing_categories"])

    def test_custom_maxima_and_thresholds_are_validated(self):
        custom = assess_risk(
            [],
            similarity_results=[],
            burst_results={"burst_windows": [], "burst_senders": []},
            claim_results=[],
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
            weights={
                "claims_max": 10.0,
                "similarity_max": 10.0,
                "bursts_max": 10.0,
                "links_max": 10.0,
                "claim_high": 8.0,
                "claim_medium": 5.0,
                "claim_low": 3.0,
                "exact_duplicate_msg": 8.0,
                "near_duplicate_msg": 5.0,
                "burst_window": 8.0,
                "burst_sender_standalone": 6.0,
                "burst_sender_in_window": 4.0,
                "link_high": 10.0,
                "link_medium": 6.0,
                "link_low": 2.0,
                "repeated_link_bonus": 5.0,
            },
            thresholds={"medium": 15.0, "high": 35.0},
        )
        self.assertEqual(custom["max_possible_score"], 40.0)

        with self.assertRaises(ValueError):
            assess_risk(
                [],
                weights={"claims_max": 10.0, "similarity_max": 10.0,
                         "bursts_max": 10.0, "links_max": 10.0,
                         "claim_high": 8.0},
                thresholds={"medium": 15.0, "high": 50.0},
            )

    def test_ml_failure_does_not_change_overall_score(self):
        from risk_scoring import run_full_assessment

        with patch("message_classifier.load_model", side_effect=RuntimeError("model failed")):
            report = run_full_assessment([])

        self.assertEqual(report["ml_analysis"]["status"], "failed")
        self.assertEqual(report["overall_score"], 0.0)

    def test_sender_exact_duplicate_and_burst_weights(self):
        similarity = [
            {"index_1": 0, "index_2": 1, "sender_1": "A", "sender_2": "A",
             "match_type": "exact", "message_1": "Buy now", "message_2": "Buy now"},
            {"index_1": 0, "index_2": 2, "sender_1": "A", "sender_2": "A",
             "match_type": "exact", "message_1": "Buy now", "message_2": "Buy now"},
        ]
        bursts = {
            "burst_windows": [{"window_start": "now"}],
            "burst_senders": [
                {"sender": "A", "window_start": "now"},
            ],
        }
        report = assess_risk(
            parsed_messages=[],
            similarity_results=similarity,
            burst_results=bursts,
            claim_results=[],
            link_results={"suspicious_links": [], "repeated_links": [], "repeated_domains": []},
        )
        sender = report["top_suspicious_senders"][0]
        self.assertEqual(sender["sender"], "A")
        self.assertGreaterEqual(sender["sender_score"], 12.0)


if __name__ == "__main__":
    unittest.main()
