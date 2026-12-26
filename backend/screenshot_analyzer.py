"""OCR-only screenshot text extraction."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
from typing import Any

from PIL import Image


class ScreenshotOCRError(RuntimeError):
    pass


class TesseractMissingError(ScreenshotOCRError):
    pass


def extract_screenshot_text(image: Image.Image) -> dict[str, Any]:
    """Extract ordered text and confidence using local Tesseract OCR."""
    try:
        import pytesseract
        from pytesseract import TesseractNotFoundError
    except ImportError as exc:
        raise TesseractMissingError(
            "Python OCR dependency 'pytesseract' is not installed."
        ) from exc

    configured = os.getenv("TESSERACT_CMD", "").strip()
    candidates = [
        configured,
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    executable = next(
        (
            value for value in candidates
            if value and Path(value).is_file()
        ),
        None,
    )
    if executable:
        pytesseract.pytesseract.tesseract_cmd = executable

    try:
        text = pytesseract.image_to_string(image)
    except TesseractNotFoundError as exc:
        raise TesseractMissingError(
            "Tesseract executable was not found. Install Tesseract OCR for "
            "Windows and ensure tesseract.exe is on PATH or configured."
        ) from exc
    except Exception as exc:
        raise ScreenshotOCRError(f"Tesseract OCR failed: {exc}") from exc

    confidences: list[float] = []
    try:
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
        for raw_confidence in data.get("conf", []):
            try:
                confidence = float(raw_confidence)
            except (TypeError, ValueError):
                continue
            if 0.0 <= confidence <= 100.0:
                confidences.append(confidence)
    except TesseractNotFoundError as exc:
        raise TesseractMissingError(
            "Tesseract executable was not found. Install Tesseract OCR for "
            "Windows and ensure tesseract.exe is on PATH or configured."
        ) from exc
    except Exception:
        # Text OCR succeeded, but confidence data is optional.
        confidences = []

    average_confidence = (
        round(sum(confidences) / len(confidences), 2)
        if confidences
        else None
    )
    return {
        "text": text,
        "confidence": average_confidence,
        "word_confidence_count": len(confidences),
    }
