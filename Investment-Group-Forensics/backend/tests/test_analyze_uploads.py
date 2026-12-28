import unittest

from fastapi.testclient import TestClient

from main import app


class AnalyzeUploadTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_whatsapp_upload(self):
        response = self.client.post(
            "/analyze",
            files={"file": ("chat.txt", b"01/01/2026, 09:00 - Alice: Hello\n", "text/plain")},
        )
        self.assertIn(response.status_code, {200, 400})

    def test_telegram_json_upload(self):
        payload = (
            b'{"name":"Test","type":"private_group","messages":[{"id":1,"type":"message",'
            b'"date":"2026-01-01T09:00:00","from":"Alice","text":"Hello"}]}'
        )
        response = self.client.post(
            "/analyze",
            files={"file": ("result.json", payload, "application/json")},
        )
        self.assertIn(response.status_code, {200, 400})

    def test_telegram_html_upload(self):
        payload = b'<html><body><div class="date_details">1 January 2026</div><div class="from_name">Alice</div><div class="text">Hello</div></body></html>'
        response = self.client.post(
            "/analyze",
            files={"file": ("messages.html", payload, "text/html")},
        )
        self.assertIn(response.status_code, {200, 400})

    def test_empty_upload_is_rejected(self):
        response = self.client.post(
            "/analyze",
            files={"file": ("chat.txt", b"", "text/plain")},
        )
        self.assertEqual(response.status_code, 400)

    def test_whatsapp_claim_evidence_preserves_timestamp(self):
        response = self.client.post(
            "/analyze",
            files={
                "file": (
                    "chat.txt",
                    b"01/01/2026, 09:00 - Alice: Guaranteed 30% weekly returns. Limited slots.\n",
                    "text/plain",
                )
            },
        )
        self.assertEqual(response.status_code, 200)
        flagged = response.json()["categories"]["claims"]["evidence"]["flagged_messages"]
        self.assertTrue(flagged)
        self.assertIsNotNone(flagged[0]["timestamp"])
        occurrences = response.json()["categories"]["claims"]["evidence"]["claim_occurrences"]
        self.assertTrue(occurrences)
        self.assertIsNotNone(occurrences[0]["timestamp"])

    def test_telegram_json_claim_evidence_preserves_timestamp(self):
        payload = (
            b'{"name":"Test","type":"private_group","messages":[{"id":1,"type":"message",'
            b'"date":"2026-01-01T09:00:00","from":"Alice","text":"Guaranteed 30% weekly returns. Limited slots."}]}'
        )
        response = self.client.post(
            "/analyze",
            files={"file": ("result.json", payload, "application/json")},
        )
        self.assertEqual(response.status_code, 200)
        flagged = response.json()["categories"]["claims"]["evidence"]["flagged_messages"]
        self.assertTrue(flagged)
        self.assertIsNotNone(flagged[0]["timestamp"])
        occurrences = response.json()["categories"]["claims"]["evidence"]["claim_occurrences"]
        self.assertTrue(occurrences)
        self.assertIsNotNone(occurrences[0]["timestamp"])

    def test_telegram_html_claim_evidence_preserves_timestamp(self):
        payload = (
            b'<html><body><div class="history"><div class="message default clearfix">'
            b'<div class="body"><div class="pull_right date details" title="01.01.2026 09:00:00 UTC+00:00">09:00</div>'
            b'<div class="from_name">Alice</div><div class="text">Guaranteed 30% weekly returns. Limited slots.</div>'
            b'</div></div></div></body></html>'
        )
        response = self.client.post(
            "/analyze",
            files={"file": ("messages.html", payload, "text/html")},
        )
        self.assertEqual(response.status_code, 200)
        flagged = response.json()["categories"]["claims"]["evidence"]["flagged_messages"]
        self.assertTrue(flagged)
        self.assertIsNotNone(flagged[0]["timestamp"])
        occurrences = response.json()["categories"]["claims"]["evidence"]["claim_occurrences"]
        self.assertTrue(occurrences)
        self.assertIsNotNone(occurrences[0]["timestamp"])

    def test_malformed_extension_is_rejected(self):
        response = self.client.post(
            "/analyze",
            files={"file": ("chat.csv", b"a,b\n1,2\n", "text/csv")},
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
