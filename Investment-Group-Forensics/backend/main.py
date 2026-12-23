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


from dataclasses import asdict
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder

from chat_parser import parse_chat_text, mask_phone_numbers
from telegram_parser import parse_telegram_json
from telegram_html_parser import parse_telegram_html
from link_checker import TRUSTED_DOMAINS, _parse_url_parts, extract_urls
from risk_scoring import run_full_assessment

logger = logging.getLogger(__name__)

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
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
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
    """Validate, read and parse one uploaded WhatsApp chat."""
    filename = _validate_upload_metadata(upload)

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

    chat_text = _decode_chat_bytes(raw_bytes)

    messages = parse_chat_text(
        chat_text,
        mask_senders=False,
    )

    if not messages:
        raise HTTPException(
            status_code=400,
            detail=f"No valid WhatsApp messages found in '{filename}'.",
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
    "compare": "POST /compare",
},
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    """Return the health status of the API."""
    return {"status": "healthy"}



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
    """Compare two WhatsApp groups for shared identifiers and links."""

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