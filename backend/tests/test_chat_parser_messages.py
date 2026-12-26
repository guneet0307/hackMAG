import os
import sys
import unittest
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from chat_parser import parse_chat_text
from main import app


CHAT_EXPORT = (Path(__file__).parent / "fixtures" / "multi-sender-chat.txt").read_text(encoding="utf-8")
PROMOTIONAL_MESSAGE = (
    "Join our private investment group for guaranteed weekly returns. "
    "Details: https://example.test/join"
)
EXPECTED_SENDERS = ["Dev", "Sana", "Vik", "Dev", "Sana", "Vik", "Vik", "Dev", "Sana"]
EXPECTED_TIMESTAMPS = [
    datetime(2026, 12, 31, 21, minute)
    for minute in range(9)
]


class ChatParserMessageTests(unittest.TestCase):
    def test_nine_messages_keep_structured_fields_and_continuations(self):
        messages, stats = parse_chat_text(CHAT_EXPORT, mask_senders=False, return_stats=True)

        self.assertEqual(len(messages), 9)
        self.assertEqual([message["sender"] for message in messages], EXPECTED_SENDERS)
        self.assertEqual(
            [message["timestamp"] for message in messages],
            EXPECTED_TIMESTAMPS,
        )
        self.assertEqual(
            [message["message"] for message in messages[:4] + messages[5:]],
            [PROMOTIONAL_MESSAGE] * 8,
        )
        self.assertEqual(
            messages[4]["message"],
            f"{PROMOTIONAL_MESSAGE}\nContinuation: keep this line attached to Sana's previous message.",
        )
        self.assertEqual(stats.parsed_messages, 9)
        self.assertEqual(stats.warnings, [])

    def test_wrapped_timestamp_headers_keep_sender_time_and_url_body(self):
        text = (
            "25/12/2026,\n"
            "09:02 - Aarav: Read https://example.test:8443/funds/series-a\n"
            "25/12/2026, 09:03 -\n"
            "Meera: Documentation: https://docs.example.test:9443/white-paper\n"
            "[31/12/2026, 9:04 PM]\n"
            "Vik: Repeated promotional wording.\n"
        )

        messages, stats = parse_chat_text(text, mask_senders=False, return_stats=True)

        self.assertEqual(len(messages), 3)
        self.assertEqual([message["sender"] for message in messages], ["Aarav", "Meera", "Vik"])
        self.assertEqual(
            [message["timestamp"] for message in messages],
            [
                datetime(2026, 12, 25, 9, 2),
                datetime(2026, 12, 25, 9, 3),
                datetime(2026, 12, 31, 21, 4),
            ],
        )
        self.assertEqual(
            [message["message"] for message in messages],
            [
                "Read https://example.test:8443/funds/series-a",
                "Documentation: https://docs.example.test:9443/white-paper",
                "Repeated promotional wording.",
            ],
        )
        self.assertEqual(stats.warnings, [])

    def test_unverified_wrapped_timestamp_is_reported(self):
        text = "25/12/2026,\n25:99 - not a verifiable sender\n"

        messages, stats = parse_chat_text(text, mask_senders=False, return_stats=True)

        self.assertEqual(messages, [])
        self.assertTrue(any("could not be paired with a valid sender" in warning for warning in stats.warnings))

    def test_ambiguous_inline_timestamp_is_reported_and_not_split(self):
        text = (
            "31/12/2026, 21:00 - Dev: First message.\n"
            "continued31/12/2026, 21:01 - Sana: This boundary is ambiguous."
        )

        messages, stats = parse_chat_text(text, mask_senders=False, return_stats=True)

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["sender"], "Dev")
        self.assertIn("continued31/12/2026", messages[0]["message"])
        self.assertTrue(any("no clear boundary" in warning for warning in stats.warnings))

    def test_analyze_endpoint_preserves_repeated_message_records(self):
        with TestClient(app) as client:
            response = client.post(
                "/analyze",
                files={"file": ("chat.txt", CHAT_EXPORT.encode("utf-8"), "text/plain")},
            )

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        grades = result["message_grades"]
        self.assertEqual(result["parse_summary"]["parsed_messages"], 9)
        self.assertEqual(len(grades), 9)
        self.assertEqual([grade["sender"] for grade in grades], EXPECTED_SENDERS)
        self.assertEqual(
            [grade["message"] for grade in grades],
            [
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
                f"{PROMOTIONAL_MESSAGE}\nContinuation: keep this line attached to Sana's previous message.",
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
                PROMOTIONAL_MESSAGE,
            ],
        )
        self.assertEqual(
            [grade["timestamp"] for grade in grades],
            [
                timestamp.isoformat()
                for timestamp in EXPECTED_TIMESTAMPS
            ],
        )
        self.assertGreater(result["categories"]["similarity"]["evidence"]["pair_count"], 0)


if __name__ == "__main__":
    unittest.main()
