import io
import os
import sys
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from main import app
from screenshot_analyzer import TesseractMissingError, extract_screenshot_text


def png_bytes():
    output = io.BytesIO()
    Image.new("RGB", (120, 40), "white").save(output, format="PNG")
    return output.getvalue()


class ScreenshotAnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_ocr_preserves_text_and_valid_confidence(self):
        image = Image.new("RGB", (120, 40), "white")
        data = {
            "text": "Line one\nLine two",
            "conf": ["91", "-1", "invalid", "84.5", "102"],
        }

        with patch("pytesseract.image_to_string", return_value=data["text"]), patch(
            "pytesseract.image_to_data",
            return_value={"conf": data["conf"]},
        ):
            result = extract_screenshot_text(image)

        self.assertEqual(result["text"], "Line one\nLine two")
        self.assertEqual(result["confidence"], 87.75)
        self.assertEqual(result["word_confidence_count"], 2)

    def test_screenshot_endpoint_runs_shared_text_analysis(self):
        with patch(
            "main.extract_screenshot_text",
            return_value={
                "text": "Guaranteed 40% monthly returns. Zero risk investment.",
                "confidence": 92.0,
                "word_confidence_count": 8,
            },
        ):
            response = self.client.post(
                "/analyze-screenshot",
                files={"file": ("offer.png", png_bytes(), "image/png")},
            )

        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertEqual(report["filename"], "offer.png")
        self.assertIn("40%", report["extracted_percentages"])
        self.assertTrue(report["detected_claims"])
        self.assertEqual(report["unified_claim_category"]["status"], "analyzed")

    def test_empty_ocr_returns_controlled_response(self):
        with patch(
            "main.extract_screenshot_text",
            return_value={"text": "   ", "confidence": None, "word_confidence_count": 0},
        ):
            response = self.client.post(
                "/analyze-screenshot",
                files={"file": ("empty.png", png_bytes(), "image/png")},
            )

        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["status"], "no_meaningful_text")
        self.assertIn("OCR extracted no meaningful text", report["warnings"][0])

    def test_invalid_file_type_is_rejected(self):
        response = self.client.post(
            "/analyze-screenshot",
            files={"file": ("notes.txt", b"not an image", "text/plain")},
        )
        self.assertEqual(response.status_code, 400)

    def test_unreadable_image_is_rejected(self):
        response = self.client.post(
            "/analyze-screenshot",
            files={"file": ("broken.png", b"not an image", "image/png")},
        )
        self.assertEqual(response.status_code, 400)

    def test_oversized_screenshot_is_rejected(self):
        response = self.client.post(
            "/analyze-screenshot",
            files={"file": ("large.png", b"0" * (10 * 1024 * 1024 + 1), "image/png")},
        )
        self.assertEqual(response.status_code, 413)

    def test_missing_tesseract_returns_actionable_error(self):
        with patch(
            "main.extract_screenshot_text",
            side_effect=TesseractMissingError("Tesseract executable was not found."),
        ):
            response = self.client.post(
                "/analyze-screenshot",
                files={"file": ("offer.png", png_bytes(), "image/png")},
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("Install Tesseract OCR", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
