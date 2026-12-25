"""Normalization and extraction for pasted chat/promotion text."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from chat_parser import parse_chat_text
from link_checker import extract_urls


_UPI_RE = re.compile(
    r"(?<![\w.-])([a-z0-9._-]{2,}@[a-z][a-z0-9]{1,})(?![\w-])",
    re.IGNORECASE,
)
_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
}
_EMAIL_HANDLES = {domain.split(".", 1)[0] for domain in _EMAIL_DOMAINS}
_AMOUNT_RE = re.compile(
    r"(?<![\w])(?:₹|rs\.?|inr|\$)\s?\d[\d,\s]*(?:\.\d+)?"
    r"|(?:\b\d[\d,]*(?:\.\d+)?)\s?(?:rupees?|lakhs?|crores?|usd)"
    r"|(?<=\binvest\s)\d[\d,]*(?:\.\d+)?"
    r"|(?<=\bpay\s)\d[\d,]*(?:\.\d+)?"
    r"|(?<=\bsend\s)\d[\d,]*(?:\.\d+)?"
    r"|(?<=\binvest\s₹)\d[\d,]*(?:\.\d+)?",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(r"(?<!\w)\d+(?:\.\d+)?\s*(?:%|percent)(?!\w)", re.IGNORECASE)
_BANK_DETAIL_RE = re.compile(
    r"\b(?:account|a/c|acct|ifsc)\b[^,\n]{0,35}"
    r"|(?<![A-Za-z0-9])(?:SBIN|HDFC|ICIC|UTIB|PUNB|YESB)\d{7}(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_TIMESTAMP_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})"
    r"(?:,\s*|\s+)\d{1,2}:\d{2}(?:\s*[ap]m)?",
    re.IGNORECASE,
)
_SENDER_RE = re.compile(r"^(?:\[[^\]]+\]\s*)?(?P<sender>[^\n:]{1,60}):\s*(?P<message>.+)$", re.DOTALL)


def clean_text(raw_text: str) -> str:
    """Clean whitespace for analysis while preserving the caller's original text."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_upi_ids(text: str) -> list[str]:
    found: list[str] = []
    for match in _UPI_RE.findall(text):
        upi = match.lower()
        handle = upi.rsplit("@", 1)[-1]
        if handle not in _EMAIL_DOMAINS and handle not in _EMAIL_HANDLES and upi not in found:
            found.append(upi)
    return found


def extract_amounts(text: str) -> list[str]:
    amounts: list[str] = []
    for match in _AMOUNT_RE.finditer(text):
        value = match.group(0).strip()
        amounts.append(value)
    return list(dict.fromkeys(amounts))


def extract_percentages(text: str) -> list[str]:
    return [match.group(0).strip() for match in _PERCENT_RE.finditer(text)]


def extract_bank_details(text: str) -> list[str]:
    return list(dict.fromkeys(match.group(0).strip() for match in _BANK_DETAIL_RE.finditer(text)))


def extract_timestamp(text: str) -> str | None:
    match = _TIMESTAMP_RE.search(text)
    return match.group(0) if match else None


def _parse_timestamp(value: str) -> datetime | None:
    normalized = re.sub(r"\s+", " ", value.strip())
    for fmt in ("%d/%m/%Y, %H:%M", "%d-%m-%Y, %H:%M", "%Y-%m-%d %H:%M",
                "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M"):
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def _split_plain_text(text: str) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if len(paragraphs) > 1:
        return paragraphs

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) <= 1:
        return [text.strip()] if text.strip() else []

    # A sender-prefixed export is naturally multiple messages.
    if sum(bool(_SENDER_RE.match(line)) for line in lines) >= 2:
        return lines

    # Newlines without blank lines or sender prefixes are preserved as one
    # multiline message rather than being guessed as separate messages.
    return [text.strip()]


def analyze_pasted_text(raw_text: Any) -> dict[str, Any]:
    if not isinstance(raw_text, str):
        raise ValueError("Text must be a string.")
    if not raw_text.strip():
        raise ValueError("Text cannot be empty.")
    if "\x00" in raw_text:
        raise ValueError("Text contains invalid control characters.")

    cleaned = clean_text(raw_text)
    if len(cleaned) > 1_000_000:
        raise ValueError("Text exceeds the 1 MB analysis limit.")

    messages: list[dict[str, Any]] = []
    try:
        parsed = parse_chat_text(raw_text, mask_senders=False)
    except (ValueError, TypeError):
        parsed = []

    if parsed:
        messages = [dict(record) for record in parsed]
    else:
        for index, block in enumerate(_split_plain_text(cleaned)):
            sender: str | None = None
            message_text = block
            first_line = block.splitlines()[0] if "\n" in block else block
            sender_match = _SENDER_RE.match(first_line)
            if sender_match:
                sender = sender_match.group("sender").strip()
                message_text = sender_match.group("message").strip()
                if "\n" in block:
                    remaining = "\n".join(block.splitlines()[1:])
                    message_text = "\n".join(part for part in (message_text, remaining) if part)

            timestamp_text = extract_timestamp(block)
            timestamp = _parse_timestamp(timestamp_text) if timestamp_text else None
            messages.append({
                "timestamp": timestamp,
                "sender": sender or "Unknown",
                "message": message_text,
                "_index": index,
            })

    markdown_links_removed = re.sub(
        r"\[([^\]]+)\]\(([^\s)]+)\)",
        lambda match: match.group(2),
        cleaned,
    )
    urls = extract_urls(markdown_links_removed)
    return {
        "original_text": raw_text,
        "cleaned_text": cleaned,
        "messages": messages,
        "urls": list(dict.fromkeys(urls)),
        "upi_ids": extract_upi_ids(cleaned),
        "amounts": extract_amounts(cleaned),
        "percentages": extract_percentages(cleaned),
        "bank_details": extract_bank_details(cleaned),
        "timestamps": [extract_timestamp(record.get("message", "")) for record in messages
                       if extract_timestamp(record.get("message", ""))],
        "senders": [str(record.get("sender")) for record in messages
                    if record.get("sender") and record.get("sender") != "Unknown"],
    }
