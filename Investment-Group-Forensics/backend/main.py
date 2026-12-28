"""FastAPI backend for the Investment Group Forensics project.

Connects the existing analysis modules without duplicating their logic:
- `chat_parser.py`          -> `parse_chat_text()`
- `similarity_detector.py`  -> used inside `risk_scoring.run_full_assessment()`
- `burst_detection.py`      -> used inside `risk_scoring.run_full_assessment()`
- `claim_checker.py`        -> used inside `risk_scoring.run_full_assessment()`
- `link_checker.py`         -> used inside `risk_scoring.run_full_assessment()`
- `risk_scoring.py`         -> `run_full_assessment()`

Privacy & safety:
- Uploaded chat files are processed strictly in memory and never saved permanently.
- No chat text or extracted URLs are ever sent to external services.
- Detection logic and scoring weights remain untouched in their original modules.
"""

from __future__ import annotations
import os
import io

from dataclasses import asdict
import logging
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
import httpx
from PIL import Image, UnidentifiedImageError

from chat_parser import parse_chat_text, mask_phone_numbers
from telegram_parser import parse_telegram_json
from telegram_html_parser import parse_telegram_html
from link_checker import TRUSTED_DOMAINS, _parse_url_parts, extract_urls
from risk_scoring import assess_risk, run_full_assessment
from text_analyzer import analyze_pasted_text
from claim_checker import check_claims
from link_checker import check_links
from similarity_detector import find_similar_messages
from burst_detection import detect_bursts
from url_analyzer import HTTPStatusError, URLAnalysisError, analyze_url
from screenshot_analyzer import (
    ScreenshotOCRError,
    TesseractMissingError,
    extract_screenshot_text,
)

logger = logging.getLogger(__name__)


class TextAnalysisRequest(BaseModel):
    text: str = Field(..., description="Copied message text to analyze.")


class URLAnalysisRequest(BaseModel):
    url: str = Field(..., description="HTTP or HTTPS webpage URL to analyze.")

# Maximum allowed upload size (10 MB) to protect server memory.
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
# Detect UPI-like identifiers.
_UPI_RE = re.compile(
    r"(?<![\w.-])([\w.-]{2,}@[a-zA-Z]{2,})(?![\w.-])",
    re.IGNORECASE,
)

# Avoid treating common email addresses as UPI IDs.
_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
}
# MIME types that are clearly not plain-text WhatsApp exports.
_REJECTED_CONTENT_TYPE_PREFIXES = ("image/", "audio/", "video/")
_REJECTED_CONTENT_TYPES = frozenset(
    {
        "application/pdf",
        "application/zip",
        "application/x-zip-compressed",
        "application/gzip",
        "application/json",
    }
)

app = FastAPI(
    title="Investment Group Forensics API",
    description=(
        "Offline API for analyzing exported WhatsApp `.txt` group chats for "
        "repeated promotional messages, activity bursts, suspicious return claims, "
        "and risky URLs. Scores are indicators for further investigation only, "
        "not proof of fraud."
    ),
    version="1.0.0",
)
# Configure frontend origins using a comma-separated environment variable.
# Localhost is allowed by default for development.
CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _decode_chat_bytes(raw_bytes: bytes) -> str:
    """Decode uploaded file bytes using UTF-8-SIG (with BOM) or standard UTF-8.

    Raises:
        HTTPException (400): If the bytes are not valid UTF-8 / UTF-8-SIG text.
    """
    encoding = "utf-8-sig" if raw_bytes.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        return raw_bytes.decode(encoding)
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file could not be decoded as UTF-8 or UTF-8-SIG text.",
        ) from exc

def _decode_telegram_html_bytes(raw_bytes: bytes) -> str:
    """Decode Telegram HTML exports using UTF-8 or UTF-16."""
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue

    raise HTTPException(
        status_code=400,
        detail="Telegram HTML export could not be decoded as UTF-8 or UTF-16.",
    )
def _validate_upload_metadata(upload: UploadFile) -> str:
    """Validate that the uploaded file looks like a `.txt` WhatsApp export.

    Returns the safe base filename (stripping any directory path).
    """
    raw_name = (upload.filename or "").strip()
    safe_name = Path(raw_name).name

    if not safe_name:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is missing a filename. Please upload a `.txt` export.",
        )

    if Path(safe_name).suffix.lower() != ".txt":
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid file type '{Path(safe_name).suffix or '<none>'}'. "
                "Please upload a WhatsApp exported `.txt` file."
            ),
        )

    content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
    if content_type.startswith(_REJECTED_CONTENT_TYPE_PREFIXES) or (
        content_type in _REJECTED_CONTENT_TYPES
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported content type '{content_type}'. Please upload a `.txt` file.",
        )

    return safe_name
def _mask_upi_id(upi_id: str) -> str:
    """Mask the local part of a UPI-like identifier."""
    local, handle = upi_id.split("@", 1)

    if len(local) <= 2:
        masked_local = "*" * len(local)
    else:
        masked_local = local[:2] + "*" * (len(local) - 2)

    return f"{masked_local}@{handle}"


async def _read_and_parse_comparison_file(
    upload: UploadFile,
) -> tuple[str, list[dict[str, Any]]]:
    """Validate, read and parse one WhatsApp or Telegram export."""

    filename = Path(upload.filename or "").name
    extension = Path(filename).suffix.lower()

    supported_formats = {
        ".txt": "whatsapp",
        ".json": "telegram_json",
        ".html": "telegram_html",
        ".htm": "telegram_html",
    }

    if not filename or extension not in supported_formats:
        raise HTTPException(
            status_code=400,
            detail=(
                "Unsupported comparison file. Upload WhatsApp .txt "
                "or Telegram .json/.html."
            ),
        )

    content_type = (
        (upload.content_type or "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if content_type.startswith(_REJECTED_CONTENT_TYPE_PREFIXES) or (
        content_type in {
            "application/pdf",
            "application/zip",
            "application/x-zip-compressed",
            "application/gzip",
        }
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported content type: {content_type}",
        )

    raw_bytes = await upload.read(MAX_FILE_SIZE_BYTES + 1)

    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File '{filename}' exceeds the 10 MB size limit.",
        )

    if not raw_bytes or not raw_bytes.strip():
        raise HTTPException(
            status_code=400,
            detail=f"File '{filename}' is empty.",
        )

    platform_format = supported_formats[extension]

    if platform_format == "whatsapp":
        chat_text = _decode_chat_bytes(raw_bytes)

        messages = parse_chat_text(
            chat_text,
            mask_senders=False,
        )

    elif platform_format == "telegram_json":
        messages = parse_telegram_json(
            raw_bytes,
            mask_senders=False,
        )

    else:
        html_content = _decode_telegram_html_bytes(raw_bytes)

        messages = parse_telegram_html(
            html_content,
            mask_senders=False,
        )

    if not messages:
        raise HTTPException(
            status_code=400,
            detail=f"No valid messages found in '{filename}'.",
        )

    return filename, messages

@app.get("/")
def root() -> dict[str, Any]:
    """Confirm that the API is running and list available endpoints."""
    return {
        "service": "Investment Group Forensics API",
        "status": "running",
        "version": app.version,
        "endpoints": {
    "root": "GET /",
    "health": "GET /health",
    "analyze": "POST /analyze",
        "analyze_text": "POST /analyze-text",
        "analyze_url": "POST /analyze-url",
        "analyze_screenshot": "POST /analyze-screenshot",
    "compare": "POST /compare",
},
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return the health status of the API."""
    return {"status": "healthy"}


def _text_analysis_response(
    raw_text: str,
    assessment_confidence: float | None = None,
) -> dict[str, Any]:
    """Run the shared pasted-text detectors and unified risk assessment."""
    analysis = analyze_pasted_text(raw_text)
    messages = analysis["messages"]

    claim_results = check_claims(messages)
    link_results = check_links(messages)

    usable_similarity = (
        len(messages) >= 2
        and sum(len(str(message.get("message", "")).split()) for message in messages) >= 10
    )
    similarity_results = (
        find_similar_messages(messages, threshold=0.75, min_words=5)
        if usable_similarity
        else None
    )

    timestamped_messages = [
        message for message in messages
        if isinstance(message.get("timestamp"), datetime)
    ]
    burst_results = (
        detect_bursts(messages)
        if len(timestamped_messages) >= 3
        else None
    )

    report = assess_risk(
        parsed_messages=messages,
        similarity_results=similarity_results,
        burst_results=burst_results,
        claim_results=claim_results,
        link_results=link_results,
        assessment_confidence=assessment_confidence,
    )

    suspicious_links = link_results.get("suspicious_links", [])
    flagged_messages = []
    for claim in claim_results:
        flagged_messages.append({
            "message": claim["message"],
            "sender": claim.get("sender"),
            "timestamp": claim.get("timestamp"),
            "detection_types": claim.get("detected_claims", []),
            "reasons": claim.get("reasons", []),
        })

    for link in suspicious_links:
        url = str(link.get("original_url") or "")
        source = next(
            (
                message for message in messages
                if url and url in str(message.get("message", ""))
            ),
            None,
        )
        text = str(source.get("message", "")) if source else url
        if text not in {item["message"] for item in flagged_messages}:
            flagged_messages.append({
                "message": text,
                "sender": source.get("sender") if source else link.get("sender"),
                "timestamp": source.get("timestamp") if source else link.get("timestamp"),
                "detection_types": ["suspicious_link"],
                "reasons": link.get("reasons", []),
            })

    return {
        "input_type": "pasted_text",
        "extracted_text": analysis["cleaned_text"],
        "original_text": analysis["original_text"],
        "total_messages": len(messages),
        "overall_score": report["overall_score"],
        "max_possible_score": report["max_possible_score"],
        "risk_level": report["risk_level"],
        "explanation": report["explanation"],
        "categories": report["categories"],
        "missing_categories": report["missing_categories"],
        "top_suspicious_senders": report["top_suspicious_senders"],
        "disclaimer": report["disclaimer"],
        "extracted_urls": analysis["urls"],
        "extracted_upi_ids": analysis["upi_ids"],
        "extracted_amounts": analysis["amounts"],
        "extracted_percentages": analysis["percentages"],
        "extracted_bank_details": analysis["bank_details"],
        "flagged_messages": flagged_messages,
        "detection_reasons": {
            str(claim["message"]): claim.get("reasons", [])
            for claim in claim_results
        },
    }


@app.post("/analyze-url")
def analyze_url_endpoint(request: URLAnalysisRequest) -> dict[str, Any]:
    """Safely fetch and analyze a public HTTP(S) webpage."""
    try:
        return jsonable_encoder(analyze_url(request.url))
    except HTTPStatusError as exc:
        if 500 <= exc.status_code <= 599:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if exc.status_code in {403, 404}:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except URLAnalysisError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Website request failed: {exc}") from exc
    except Exception as exc:
        logger.exception("Unexpected error during URL analysis.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected server error occurred while analyzing the URL.",
        ) from exc



@app.post("/analyze-text")
def analyze_text(request: TextAnalysisRequest) -> dict[str, Any]:
    """Analyze pasted text without requiring a chat export upload."""
    try:
        return jsonable_encoder(_text_analysis_response(request.text))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during pasted-text analysis.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected server error occurred while analyzing text.",
        ) from exc


@app.post("/analyze-screenshot")
async def analyze_screenshot(file: UploadFile = File(...)) -> dict[str, Any]:
    """Extract screenshot text locally and run the shared text analysis pipeline."""
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    allowed_suffixes = {".jpg", ".jpeg", ".png"}
    allowed_types = {"image/jpeg", "image/png"}

    if not filename or suffix not in allowed_suffixes:
        await file.close()
        raise HTTPException(status_code=400, detail="Only JPG, JPEG and PNG screenshots are supported.")
    if content_type not in allowed_types:
        await file.close()
        raise HTTPException(status_code=400, detail=f"Unsupported image content type '{content_type or '<none>'}'.")

    try:
        chunks = bytearray()
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            if len(chunks) + len(chunk) > MAX_FILE_SIZE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Screenshot exceeds the 10 MB size limit.",
                )
            chunks.extend(chunk)

        if not chunks:
            raise HTTPException(status_code=400, detail="Screenshot file is empty.")

        try:
            image = Image.open(io.BytesIO(bytes(chunks)))
            image_format = (image.format or "").upper()
            if image_format not in {"JPEG", "PNG"}:
                raise HTTPException(status_code=400, detail="Invalid image format.")
            image.load()
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=400, detail="Uploaded file is not a readable JPG/JPEG or PNG image.") from exc

        try:
            ocr = extract_screenshot_text(image)
        except TesseractMissingError as exc:
            raise HTTPException(
                status_code=503,
                detail=f"{exc} Install Tesseract OCR for Windows and configure pytesseract.",
            ) from exc
        except ScreenshotOCRError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        extracted_text = ocr["text"]
        meaningful_text = re.sub(r"[\W_]+", "", extracted_text or "", flags=re.UNICODE)
        if len(meaningful_text) < 3:
            return jsonable_encoder({
                "filename": filename,
                "extracted_text": extracted_text,
                "ocr_confidence": ocr["confidence"],
                "status": "no_meaningful_text",
                "warnings": ["OCR extracted no meaningful text; risk analysis was not run."],
            })

        confidence = ocr["confidence"]
        text_report = _text_analysis_response(
            extracted_text,
            assessment_confidence=(
                confidence / 100.0 if confidence is not None else None
            ),
        )
        uncertainty_warnings = []
        if confidence is None:
            uncertainty_warnings.append("OCR confidence is unavailable.")
        elif confidence < 70.0:
            uncertainty_warnings.append("OCR confidence is low; extracted text may be uncertain.")

        return jsonable_encoder({
            "filename": filename,
            "extracted_text": extracted_text,
            "ocr_confidence": confidence,
            "ocr_word_confidence_count": ocr["word_confidence_count"],
            "detected_claims": text_report["flagged_messages"],
            "extracted_urls": text_report["extracted_urls"],
            "extracted_upi_ids": text_report["extracted_upi_ids"],
            "extracted_amounts": text_report["extracted_amounts"],
            "extracted_percentages": text_report["extracted_percentages"],
            "extracted_bank_details": text_report["extracted_bank_details"],
            "unified_claim_category": text_report["categories"]["claims"],
            "overall_risk_score": text_report["overall_score"],
            "overall_risk_level": text_report["risk_level"],
            "overall_assessment": {
                "score": text_report["overall_score"],
                "max_possible_score": text_report["max_possible_score"],
                "risk_level": text_report["risk_level"],
            },
            "warnings": uncertainty_warnings + [
                "OCR text is not a substitute for the original image; sender names and timestamps are not inferred.",
                "No sender names or timestamps were inferred from OCR output.",
            ],
        })
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected screenshot analysis error.")
        raise HTTPException(status_code=500, detail="Unexpected screenshot analysis error.") from exc
    finally:
        await file.close()



@app.post("/analyze")
async def analyze_chat(file: UploadFile = File(...)) -> dict[str, Any]:
    """Analyze WhatsApp TXT or Telegram JSON/HTML exports."""
    try:
        # 1. Validate filename and supported format.
        safe_filename = Path(file.filename or "").name
        extension = Path(safe_filename).suffix.lower()

        supported_formats = {
            ".txt": "whatsapp",
            ".json": "telegram_json",
            ".html": "telegram_html",
            ".htm": "telegram_html",
        }

        if not safe_filename or extension not in supported_formats:
            raise HTTPException(
                status_code=400,
                detail="Unsupported file. Upload WhatsApp .txt or Telegram .json/.html.",
            )

        platform_format = supported_formats[extension]

        # 2. Read upload into memory.
        raw_bytes = await file.read(MAX_FILE_SIZE_BYTES + 1)

        if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Uploaded file exceeds the 10 MB size limit.",
            )

        if not raw_bytes or not raw_bytes.strip():
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

        # 3. Parse according to file format.
        if platform_format == "whatsapp":
            chat_text = _decode_chat_bytes(raw_bytes)

            parsed_messages, parse_stats = parse_chat_text(
                chat_text,
                mask_senders=True,
                return_stats=True,
            )

        elif platform_format == "telegram_json":
            parsed_messages, parse_stats = parse_telegram_json(
                raw_bytes,
                mask_senders=True,
                return_stats=True,
            )

        else:
            html_content = _decode_telegram_html_bytes(raw_bytes)

            parsed_messages, parse_stats = parse_telegram_html(
                html_content,
                mask_senders=True,
                return_stats=True,
            )

        # 4. Reject exports without usable messages.
        if not parsed_messages:
            raise HTTPException(
                status_code=400,
                detail="No valid messages could be extracted from this export.",
            )

        # 5. Run the existing risk assessment pipeline.
        report = run_full_assessment(parsed_messages)

        # 6. Return report and parser metadata.
        response_payload = {
            "filename": safe_filename,
            "platform": (
                "WhatsApp" if platform_format == "whatsapp" else "Telegram"
            ),
            "format": platform_format,
            "parse_summary": asdict(parse_stats),
            "analysis_messages": [
                {
                    "index": index,
                    "timestamp": message.get("timestamp"),
                    "sender": message.get("sender", "Unknown"),
                    "message": str(message.get("message") or ""),
                }
                for index, message in enumerate(parsed_messages)
            ],
            **report,
        }

        return jsonable_encoder(response_payload)

    except HTTPException:
        raise

    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        logger.warning("Chat analysis failed due to invalid input: %s", exc)
        raise HTTPException(
            status_code=400,
            detail=f"Could not analyze chat export: {exc}",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error during chat analysis.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected server error occurred while analyzing the chat file.",
        ) from exc

    finally:
        await file.close()

@app.post("/compare")
async def compare_chats(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
) -> dict[str, Any]:
    """Compare two WhatsApp or Telegram groups for shared identifiers and links."""

    uploads = (file_a, file_b)

    try:
        # 1. Read and parse both groups.
        filename_a, messages_a = await _read_and_parse_comparison_file(file_a)
        filename_b, messages_b = await _read_and_parse_comparison_file(file_b)

        group_messages = {
            "A": messages_a,
            "B": messages_b,
        }

        # 2. Collect identifiers separately for each group.
        seen = {
            "senders": defaultdict(set),
            "links": defaultdict(set),
            "upi_ids": defaultdict(set),
        }

        # 3. Extract sender identifiers, links and UPI-like IDs.
        for group_label, messages in group_messages.items():

            for message in messages:
                sender = str(message.get("sender") or "Unknown").strip()

                seen["senders"][sender.casefold()].add(group_label)

                raw_message = message.get("message", "")

                if not isinstance(raw_message, str):
                    continue

                # Extract URLs.
                for url in extract_urls(raw_message):
                    normalized_url, domain, _, _ = _parse_url_parts(url)

                    if not normalized_url:
                        continue

                    is_trusted = any(
                        domain == trusted or domain.endswith("." + trusted)
                        for trusted in TRUSTED_DOMAINS
                    )

                    if not is_trusted:
                        seen["links"][normalized_url].add(group_label)

                # Extract UPI-like identifiers.
                for match in _UPI_RE.finditer(raw_message):
                    upi_id = match.group(1).lower()
                    handle = upi_id.rsplit("@", 1)[-1]

                    if handle not in _EMAIL_DOMAINS:
                        seen["upi_ids"][upi_id].add(group_label)

        # 4. Find identifiers present in both groups.
        shared = {
            "senders": [],
            "links": [],
            "upi_ids": [],
        }

        for identifier, groups_found in seen["senders"].items():
            if groups_found == {"A", "B"}:
                shared["senders"].append(
                    mask_phone_numbers(identifier)
                )

        for identifier, groups_found in seen["links"].items():
            if groups_found == {"A", "B"}:
                shared["links"].append(identifier)

        for identifier, groups_found in seen["upi_ids"].items():
            if groups_found == {"A", "B"}:
                shared["upi_ids"].append(
                    _mask_upi_id(identifier)
                )

        # 5. Run existing risk assessment independently on both groups.
        group_reports = []

        for label, filename in (
            ("A", filename_a),
            ("B", filename_b),
        ):
            safe_messages = []

            for message in group_messages[label]:
                safe_message = dict(message)
                safe_message["sender"] = mask_phone_numbers(
                    str(message.get("sender") or "Unknown")
                )
                safe_messages.append(safe_message)

            assessment = run_full_assessment(safe_messages)

            group_reports.append({
                "group": label,
                "filename": filename,
                "assessment": assessment,
            })

        # 6. Build final comparison response.
        response_payload = {
            "comparison_summary": {
                "group_a": filename_a,
                "group_b": filename_b,
            },
            "shared_between_groups": shared,
            "group_assessments": group_reports,
            "interpretation_note": (
                "Shared identifiers are investigative leads, not proof of "
                "fraud or common ownership. UPI-like identifiers are "
                "detected using heuristic matching."
            ),
        }

        return jsonable_encoder(response_payload)

    except HTTPException:
        raise

    except (ValueError, TypeError) as exc:
        logger.warning("Chat comparison failed: %s", exc)
        raise HTTPException(
            status_code=400,
            detail=f"Could not compare chat exports: {exc}",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error during chat comparison.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected server error occurred while comparing the chat files.",
        ) from exc

    finally:
        for upload in uploads:
            await upload.close()