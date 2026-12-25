"""Telegram Desktop JSON Chat Parser for Investment Group Forensics (Crowd X-ray).

Parses exported Telegram Desktop JSON chat logs (`result.json`) into clean,
Pandas-compatible structured records (`list[dict[str, Any]]`) that preserve the
original WhatsApp parser schema (`timestamp`, `sender`, `message`) while adding
Telegram-specific metadata fields.

Timestamp & timezone policy:
    All returned ``timestamp`` and ``edited_at`` values follow a single policy:
    they are naive ``datetime`` objects (or ``None``), matching ``chat_parser.py``
    and avoiding mixed offset-naive/offset-aware comparisons.
    - Telegram Desktop writes ``date`` / ``edited`` as naive local wall-clock
      ISO-8601 strings in the exporting device's timezone (without an offset).
      Those naive wall-clock readings are preserved verbatim.
    - When valid ``(date, date_unixtime)`` pairs exist in the export, the
      export's UTC offset is inferred from them so any ``date_unixtime`` /
      ``edited_unixtime`` fallbacks or offset-aware ISO timestamps align to the
      same wall-clock timeline.
    - When no offset can be inferred from the export, offset-aware ISO strings
      and Unix timestamp fallbacks normalize consistently to naive UTC.

Encoding policy:
    Export files are decoded strictly with UTF-8 (with or without BOM) or
    UTF-16 (when valid). Silent ``latin-1`` fallback is intentionally disallowed
    so corrupted or mis-encoded JSON files fail loudly instead of producing
    mojibake.

Run directly (`python3 telegram_parser.py`) to execute the built-in self-test
suite using fictional Telegram Desktop JSON exports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import re
import tempfile
from typing import Any

logger = logging.getLogger(__name__)

# Invisible Unicode formatting/direction marks commonly found in chat exports.
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_NON_BREAKING_SPACE_RE = re.compile(r"[\u00a0\u202f]")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Phone number candidate matcher (ITU-T E.164 lengths 7-15 digits validated in callback).
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(\d{1,4}\)[\s.-]*)?\d(?:[\d\s().-]{5,18}\d)(?!\w)"
)
_ISO_DATE_LIKE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Strict JSON export encodings tried in order (no silent latin-1 fallback).
_DEFAULT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "utf-16")

# Sentinel prefix written by Telegram Desktop when media files were excluded on export.
_FILE_NOT_INCLUDED_MARKER = "(file not included"

OUTPUT_COLUMNS: tuple[str, ...] = (
    "timestamp",
    "sender",
    "message",
    "group",
    "sender_id",
    "message_id",
    "message_type",
    "event",
    "reply_to",
    "edited_at",
    "media",
)


@dataclass
class TelegramParseStats:
    """Diagnostic counters collected while parsing a Telegram Desktop JSON export."""

    total_entries: int = 0
    parsed_messages: int = 0
    service_events: int = 0
    invalid_entries: int = 0
    invalid_timestamps: int = 0
    media_messages: int = 0
    edited_messages: int = 0
    reply_messages: int = 0
    chat_name: str | None = None
    chat_type: str | None = None
    encoding_used: str | None = None


def _clean_text(text: str, *, strip_controls: bool = True) -> str:
    """Remove invisible Unicode formatting marks and normalize special spaces."""
    cleaned = _INVISIBLE_CHARS_RE.sub("", text)
    cleaned = _NON_BREAKING_SPACE_RE.sub(" ", cleaned)
    if strip_controls:
        cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    return cleaned


def _replace_phone_match(match: re.Match[str]) -> str:
    """Mask digits in a matched phone number while keeping the tail readable."""
    raw = match.group(0)
    if _ISO_DATE_LIKE_RE.match(raw):
        return raw

    digits = [ch for ch in raw if ch.isdigit()]
    if len(digits) < 7 or len(digits) > 15:
        return raw

    # Preserve separated country code (e.g., "+91", "+1", "+44") when unambiguous.
    country_match = re.match(r"^(\+\d{1,3})[\s().-]+", raw)
    if country_match:
        prefix = country_match.group(1)
        rest_digits = [ch for ch in raw[country_match.end() :] if ch.isdigit()]
        if len(rest_digits) >= 5:
            visible = "".join(rest_digits[-4:])
            masked = "*" * (len(rest_digits) - 4)
            return f"{prefix} {masked}{visible}"

    visible = "".join(digits[-4:])
    masked = "*" * (len(digits) - 4)
    plus = "+" if raw.startswith("+") else ""
    return f"{plus}{masked}{visible}"


def mask_phone_numbers(text: str) -> str:
    """Mask phone numbers in displayed sender identities.

    Examples:
        ``"+91 98765 43210"`` -> ``"+91 ******3210"``
        ``"+1 (415) 555-0199"`` -> ``"+1 ******0199"``
        ``"9876543210"`` -> ``"******3210"``
        ``"Desk Admin (+91 98765 43210)"`` -> ``"Desk Admin (+91 ******3210)"``
        ``"Aarav Mehta"`` -> ``"Aarav Mehta"``
    """
    if not isinstance(text, str):
        return ""
    cleaned = _clean_text(text).strip()
    return _PHONE_RE.sub(_replace_phone_match, cleaned)


def _safe_int(value: Any) -> int | None:
    """Convert an integer-like value safely without accepting booleans."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if re.fullmatch(r"-?\d+", stripped):
            return int(stripped)
    return None


def _safe_str(value: Any) -> str | None:
    """Return a cleaned string value or ``None`` if missing/blank/non-string."""
    if not isinstance(value, str):
        return None
    cleaned = _clean_text(value)
    return cleaned if cleaned.strip() else None


def _parse_iso_datetime(iso_value: Any) -> datetime | None:
    """Parse an ISO-8601 string into a ``datetime`` (preserving tzinfo if present)."""
    if not isinstance(iso_value, str):
        return None
    candidate = _clean_text(iso_value).strip()
    if not candidate:
        return None
    # Support trailing "Z" on Python variants expecting "+00:00".
    if candidate.endswith(("Z", "z")):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


def _parse_unix_utc(unix_value: Any) -> datetime | None:
    """Convert a Unix epoch timestamp (seconds) into a naive UTC ``datetime``."""
    unix_int = _safe_int(unix_value)
    if unix_int is None:
        return None
    try:
        return datetime.fromtimestamp(unix_int, tz=timezone.utc).replace(tzinfo=None)
    except (OSError, OverflowError, ValueError):
        return None


def _infer_export_utc_offsets(raw_messages: list[Any]) -> list[timedelta | None]:
    """Infer per-entry UTC offsets from pairs of naive ``date`` and ``date_unixtime``.

    Telegram Desktop writes ``date`` in the exporter's local wall-clock time without
    a timezone offset, alongside UTC ``date_unixtime``. Comparing both values lets
    fallback Unix timestamps and offset-aware ISO strings align to the exact same
    wall-clock timeline. Only plausible whole-minute offsets in UTC-12..UTC+14 are
    accepted.
    """
    offsets: list[timedelta | None] = []
    for entry in raw_messages:
        if not isinstance(entry, dict):
            offsets.append(None)
            continue
        iso_dt = _parse_iso_datetime(entry.get("date"))
        unix_dt = _parse_unix_utc(entry.get("date_unixtime"))
        if iso_dt is not None and iso_dt.tzinfo is None and unix_dt is not None:
            diff_seconds = (iso_dt - unix_dt).total_seconds()
            rounded_seconds = round(diff_seconds / 60) * 60
            if abs(diff_seconds - rounded_seconds) <= 1 and -43200 <= rounded_seconds <= 50400:
                offsets.append(timedelta(seconds=rounded_seconds))
                continue
        offsets.append(None)
    return offsets


def _resolve_export_offset(offsets: list[timedelta | None], index: int) -> timedelta:
    """Select the nearest inferred export UTC offset for entry `index`, else UTC."""
    if 0 <= index < len(offsets) and offsets[index] is not None:
        return offsets[index]  # type: ignore[return-value]

    candidates = [
        (
            abs(i - index),
            0 if i < index else 1,
            offset,
        )
        for i, offset in enumerate(offsets)
        if offset is not None
    ]

    if candidates:
        return min(candidates, key=lambda item: (item[0], item[1]))[2]

    return timedelta(0)

def _parse_telegram_timestamp(
    iso_value: Any,
    unix_value: Any,
    *,
    export_offset: timedelta | None = None,
) -> datetime | None:
    """Parse Telegram ``date`` / ``date_unixtime`` into a consistent naive ``datetime``.

    Policy:
        - Naive ISO-8601 ``date`` / ``edited`` strings (standard Telegram Desktop
          format) preserve the original exported local wall-clock reading verbatim.
        - Offset-aware ISO-8601 strings (e.g., ``Z`` or ``+05:30``) are converted to
          ``export_offset`` (or UTC when unspecified/unknown) and returned naive so
          every record shares one consistent timeline and type.
        - Missing/invalid ISO strings fall back to ``date_unixtime`` /
          ``edited_unixtime`` converted into ``export_offset`` (or UTC) and
          returned naive.
    """
    target_tz = timezone(export_offset) if export_offset is not None else timezone.utc

    iso_dt = _parse_iso_datetime(iso_value)
    if iso_dt is not None:
        if iso_dt.tzinfo is None:
            return iso_dt
        return iso_dt.astimezone(target_tz).replace(tzinfo=None)

    unix_utc = _parse_unix_utc(unix_value)
    if unix_utc is not None:
        return unix_utc.replace(tzinfo=timezone.utc).astimezone(target_tz).replace(tzinfo=None)

    return None


def _extract_text_content(raw_text: Any, fallback_entities: Any = None) -> str:
    """Combine Telegram string or text-entity arrays into readable plain text.

    Preserves newlines inside multiline messages. For ``text_link`` entity objects
    whose ``href`` is not already shown in ``text``, appends ``(<href>)`` so URLs
    stay visible for forensic review.
    """
    source = raw_text
    if (source is None or source == "" or source == []) and isinstance(fallback_entities, list):
        source = fallback_entities

    if isinstance(source, str):
        return _clean_text(source).strip("\r")

    if not isinstance(source, list):
        return ""

    parts: list[str] = []
    for item in source:
        if isinstance(item, str):
            parts.append(_clean_text(item))
            continue

        if not isinstance(item, dict):
            continue

        item_text = item.get("text")
        if not isinstance(item_text, str):
            continue
        cleaned_item = _clean_text(item_text)

        item_type = item.get("type")
        href = item.get("href")
        if (
            item_type == "text_link"
            and isinstance(href, str)
            and href.strip()
            and href.strip() not in cleaned_item
        ):
            parts.append(f"{cleaned_item} ({_clean_text(href).strip()})")
        else:
            parts.append(cleaned_item)

    return "".join(parts).strip("\r")


def _extract_media_metadata(entry: dict[str, Any]) -> dict[str, Any] | None:
    """Extract non-binary media metadata from a Telegram message entry.

    Reads only real Telegram Desktop JSON export fields. Does not download media
    or perform OCR.
    """
    photo = _safe_str(entry.get("photo"))
    file_path = _safe_str(entry.get("file"))
    media_type = _safe_str(entry.get("media_type"))
    mime_type = _safe_str(entry.get("mime_type"))
    file_name = _safe_str(entry.get("file_name"))
    thumbnail = _safe_str(entry.get("thumbnail"))
    sticker_emoji = _safe_str(entry.get("sticker_emoji"))
    file_size = _safe_int(entry.get("file_size"))
    width = _safe_int(entry.get("width"))
    height = _safe_int(entry.get("height"))
    duration = entry.get("duration_seconds")
    duration_val = (
        duration
        if isinstance(duration, (int, float)) and not isinstance(duration, bool)
        else None
    )

    has_file_media = any(
        val is not None
        for val in (photo, file_path, media_type, file_name, mime_type)
    )
    if has_file_media:
        if photo is not None:
            kind = "photo"
            path = photo
        elif media_type is not None:
            kind = media_type
            path = file_path
        elif mime_type and mime_type.startswith("video/"):
            kind = "video"
            path = file_path
        elif mime_type and mime_type.startswith("image/"):
            kind = "image"
            path = file_path
        elif mime_type and mime_type.startswith("audio/"):
            kind = "audio"
            path = file_path
        else:
            kind = "document"
            path = file_path

        meta: dict[str, Any] = {"kind": kind}
        if path is not None:
            if path.lower().startswith(_FILE_NOT_INCLUDED_MARKER):
                meta["included"] = False
                meta["path"] = None
            else:
                meta["included"] = True
                meta["path"] = path
        if file_name is not None:
            meta["file_name"] = file_name
        if mime_type is not None:
            meta["mime_type"] = mime_type
        if media_type is not None:
            meta["media_type"] = media_type
        if file_size is not None:
            meta["file_size"] = file_size
        if width is not None:
            meta["width"] = width
        if height is not None:
            meta["height"] = height
        if duration_val is not None:
            meta["duration_seconds"] = duration_val
        if thumbnail is not None and not thumbnail.lower().startswith(_FILE_NOT_INCLUDED_MARKER):
            meta["thumbnail"] = thumbnail
        if sticker_emoji is not None:
            meta["sticker_emoji"] = sticker_emoji
        return meta

    # Handle structured non-file Telegram attachments without exposing raw contact phone numbers.
    if isinstance(entry.get("location_information"), dict):
        loc = entry["location_information"]
        return {
            "kind": "location",
            "latitude": loc.get("latitude"),
            "longitude": loc.get("longitude"),
        }

    if isinstance(entry.get("poll"), dict):
        poll = entry["poll"]
        question = _safe_str(poll.get("question"))
        poll_meta: dict[str, Any] = {"kind": "poll"}
        if question is not None:
            poll_meta["question"] = question
        if isinstance(poll.get("total_voters"), int):
            poll_meta["total_voters"] = poll["total_voters"]
        return poll_meta

    if isinstance(entry.get("contact_information"), dict):
        return {"kind": "contact"}

    return None



def _format_service_event_message(
    entry: dict[str, Any],
    actor_display: str,
    event: str | None,
    *,
    mask_senders: bool,
) -> str:
    """Build a factual readable description for a Telegram service event."""

    explicit_text = _extract_text_content(
        entry.get("text"),
        entry.get("text_entities"),
    ).strip()

    if explicit_text:
        return mask_phone_numbers(explicit_text) if mask_senders else explicit_text

    title = _safe_str(entry.get("title"))
    inviter = _safe_str(entry.get("inviter"))
    pinned_id = _safe_int(entry.get("message_id"))

    raw_members = entry.get("members")
    members: list[str] = []

    if title and mask_senders:
        title = mask_phone_numbers(title)

    if isinstance(raw_members, list):
        for member in raw_members:
            member_str = _safe_str(member)
            if member_str:
                members.append(
                    mask_phone_numbers(member_str) if mask_senders else member_str
                )

    if inviter and mask_senders:
        inviter = mask_phone_numbers(inviter)

    if event == "create_group":
        return (
            f'{actor_display} created group "{title}"'
            if title else f"{actor_display} created group"
        )

    if event == "create_channel":
        return (
            f'{actor_display} created channel "{title}"'
            if title else f"{actor_display} created channel"
        )

    if event == "edit_group_title":
        return (
            f'{actor_display} changed group title to "{title}"'
            if title else f"{actor_display} changed group title"
        )

    if event == "edit_group_photo":
        return f"{actor_display} changed group photo"

    if event == "delete_group_photo":
        return f"{actor_display} deleted group photo"

    if event == "invite_members":
        return (
            f"{actor_display} added {', '.join(members)}"
            if members else f"{actor_display} added member(s)"
        )

    if event == "remove_members":
        return (
            f"{actor_display} removed {', '.join(members)}"
            if members else f"{actor_display} removed member(s)"
        )

    if event == "join_group_by_link":
        return (
            f"{actor_display} joined via invite link from {inviter}"
            if inviter else f"{actor_display} joined group via invite link"
        )

    if event == "join_group_by_request":
        return f"{actor_display} joined group by request"

    if event == "pin_message":
        return (
            f"{actor_display} pinned message #{pinned_id}"
            if pinned_id is not None else f"{actor_display} pinned a message"
        )

    if event == "migrate_from_group":
        return (
            f'{actor_display} migrated chat "{title}" from group'
            if title else f"{actor_display} migrated from group"
        )

    if event == "migrate_to_supergroup":
        return f"{actor_display} migrated chat to supergroup"

    if event == "set_messages_ttl":
        ttl = _safe_int(entry.get("period"))
        return (
            f"{actor_display} set auto-delete timer to {ttl}s"
            if ttl is not None else f"{actor_display} updated auto-delete timer"
        )

    if event == "phone_call":
        return f"{actor_display} phone call event"

    if event == "group_call":
        return f"{actor_display} group call event"

    if event:
        readable_event = event.replace("_", " ")
        details: list[str] = []

        if title:
            details.append(f'"{title}"')

        if members:
            details.append(", ".join(members))

        if pinned_id is not None:
            details.append(f"message #{pinned_id}")

        suffix = f" ({'; '.join(details)})" if details else ""
        return f"{actor_display}: {readable_event}{suffix}"

    return f"{actor_display}: service event"

def _read_text_with_fallback(
    file_path: Path, encodings: tuple[str, ...] = _DEFAULT_ENCODINGS
) -> tuple[str, str]:
    """Read a JSON export file by trying common encodings."""
    last_error: UnicodeDecodeError | None = None
    for encoding in encodings:
        try:
            return file_path.read_text(encoding=encoding), encoding
        except UnicodeDecodeError as exc:
            last_error = exc
            logger.debug("Failed decoding %s with %s: %s", file_path, encoding, exc)

    raise UnicodeDecodeError(
        last_error.encoding if last_error else "utf-8",
        last_error.object if last_error else b"",
        last_error.start if last_error else 0,
        last_error.end if last_error else 0,
        f"Unable to decode '{file_path}' using encodings {encodings}.",
    )


def _validate_json_path(file_path: str | Path) -> Path:
    """Validate that ``file_path`` points to an existing ``.json`` file."""
    if not isinstance(file_path, (str, Path)):
        raise TypeError(f"file_path must be a str or Path, got {type(file_path).__name__}.")
    if isinstance(file_path, str) and not file_path.strip():
        raise ValueError("file_path must not be empty.")

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Telegram JSON export file not found: '{path}'.")
    if path.is_dir():
        raise IsADirectoryError(f"Expected a .json file, but got a directory: '{path}'.")
    if path.suffix.lower() != ".json":
        raise ValueError(
            f"Unsupported file extension '{path.suffix or '<none>'}'. Expected a '.json' export."
        )
    return path


def _load_json_payload(data: dict[str, Any] | str | bytes | bytearray) -> dict[str, Any]:
    """Normalize input JSON payload into a top-level dictionary."""
    if isinstance(data, dict):
        return data

    if isinstance(data, (bytes, bytearray)):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Unable to decode Telegram JSON bytes as UTF-8: {exc}") from exc
    elif isinstance(data, str):
        text = _clean_text(data)
    else:
        raise TypeError(
            f"data must be a dict, str, or bytes containing Telegram JSON, got {type(data).__name__}."
        )

    if not text.strip():
        raise ValueError("Telegram JSON input is empty.")

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed Telegram JSON: {exc.msg} (line {exc.lineno}, col {exc.colno}).") from exc

    if not isinstance(parsed, dict):
        raise ValueError(
            f"Expected top-level Telegram export JSON object, got {type(parsed).__name__}."
        )
    return parsed


def parse_telegram_json(
    data: dict[str, Any] | str | bytes | bytearray,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], TelegramParseStats]:
    """Parse a Telegram Desktop JSON chat export into structured message records.

    Args:
        data: Already-parsed Telegram export ``dict``, or raw JSON ``str`` / ``bytes``.
        mask_senders: When ``True``, mask phone numbers in displayed sender names,
            the ``group`` field (and ``stats.chat_name``), and participant names
            inside service event descriptions. Telegram ``sender_id`` values are
            preserved separately.
        return_stats: When ``True``, return ``(records, TelegramParseStats)``.

    Returns:
        A list of dicts matching ``OUTPUT_COLUMNS`` (preserving the original
        WhatsApp fields ``timestamp``, ``sender``, ``message`` first), or
        ``(records, stats)`` when ``return_stats=True``.

    Raises:
        TypeError: If ``data`` is not a ``dict``, ``str``, or ``bytes``.
        ValueError: If JSON is malformed or does not contain a valid ``messages`` list.
    """
    payload = _load_json_payload(data)

    raw_chat_name = _safe_str(payload.get("name"))
    chat_name = (
        mask_phone_numbers(raw_chat_name)
        if mask_senders and raw_chat_name is not None
        else raw_chat_name
    )
    chat_type = _safe_str(payload.get("type"))
    raw_messages = payload.get("messages")

    if raw_messages is None:
        raise ValueError("Telegram JSON export is missing required 'messages' list.")
    if not isinstance(raw_messages, list):
        raise ValueError(
            f"Telegram JSON field 'messages' must be a list, got {type(raw_messages).__name__}."
        )

    stats = TelegramParseStats(
        total_entries=len(raw_messages),
        chat_name=chat_name,
        chat_type=chat_type,
    )

    if not raw_messages:
        logger.warning("Telegram JSON export contains no messages.")
        return ([], stats) if return_stats else []

    inferred_offsets = _infer_export_utc_offsets(raw_messages)
    records: list[dict[str, Any]] = []

    for index, entry in enumerate(raw_messages):
        if not isinstance(entry, dict):
            stats.invalid_entries += 1
            logger.warning("Entry %d: skipping non-object message item (%s).", index, type(entry).__name__)
            continue

        raw_type = _safe_str(entry.get("type"))
        message_type = raw_type.lower() if raw_type else "unknown"
        is_service = message_type == "service"

        export_offset = _resolve_export_offset(inferred_offsets, index)
        timestamp = _parse_telegram_timestamp(
            entry.get("date"),
            entry.get("date_unixtime"),
            export_offset=export_offset,
        )
        if timestamp is None:
            stats.invalid_timestamps += 1
            logger.warning(
                "Entry %d (id=%r): missing or invalid timestamp; keeping record with timestamp=None.",
                index,
                entry.get("id"),
            )

        edited_at = _parse_telegram_timestamp(
            entry.get("edited"),
            entry.get("edited_unixtime"),
            export_offset=export_offset,
        )
        if edited_at is not None:
            stats.edited_messages += 1

        message_id = _safe_int(entry.get("id"))
        reply_to = _safe_int(entry.get("reply_to_message_id"))
        if reply_to is not None:
            stats.reply_messages += 1

        # Regular messages use `from`/`from_id`; service events use `actor`/`actor_id`.
        if is_service:
            sender_raw = _safe_str(entry.get("actor")) or _safe_str(entry.get("from"))
            sender_id = _safe_str(entry.get("actor_id")) or _safe_str(entry.get("from_id"))
            event = _safe_str(entry.get("action"))
        else:
            sender_raw = _safe_str(entry.get("from")) or _safe_str(entry.get("actor"))
            sender_id = _safe_str(entry.get("from_id")) or _safe_str(entry.get("actor_id"))
            event = _safe_str(entry.get("action"))

        sender_display = sender_raw if sender_raw is not None else "Unknown"
        if mask_senders:
            sender_display = mask_phone_numbers(sender_display)

        media = _extract_media_metadata(entry)
        if media is not None:
            stats.media_messages += 1

        if is_service:
            message_text = _format_service_event_message(
                entry,
                sender_display,
                event,
                mask_senders=mask_senders,
            )
            stats.service_events += 1
        else:
            message_text = _extract_text_content(entry.get("text"), entry.get("text_entities"))
            if not message_text and media is not None:
                media_label = media.get("file_name") or media.get("kind") or "media"
                message_text = f"[{media_label}]"
            stats.parsed_messages += 1

        records.append(
            {
                "timestamp": timestamp,
                "sender": sender_display,
                "message": message_text,
                "group": chat_name,
                "sender_id": sender_id,
                "message_id": message_id,
                "message_type": message_type,
                "event": event,
                "reply_to": reply_to,
                "edited_at": edited_at,
                "media": media,
            }
        )

    return (records, stats) if return_stats else records


def parse_telegram_json_file(
    file_path: str | Path,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], TelegramParseStats]:
    """Read and parse a Telegram Desktop JSON chat export file.

    Args:
        file_path: Path to the exported ``.json`` file (e.g., ``result.json``).
        mask_senders: Mask phone numbers in displayed sender identities.
        return_stats: When ``True``, return ``(records, TelegramParseStats)``.

    Returns:
        Structured list of dicts matching ``OUTPUT_COLUMNS``, or
        ``(records, stats)`` when ``return_stats=True``.

    Raises:
        TypeError: If ``file_path`` is not a ``str`` or ``Path``.
        ValueError: If path is empty, not ``.json``, or JSON content is invalid.
        FileNotFoundError: If ``file_path`` does not exist.
        IsADirectoryError: If ``file_path`` points to a directory.
        UnicodeDecodeError: If the file cannot be decoded with supported encodings.
        OSError: If the file cannot be read due to OS/permission errors.
    """
    path = _validate_json_path(file_path)
    content, encoding_used = _read_text_with_fallback(path)
    records, stats = parse_telegram_json(
        content,
        mask_senders=mask_senders,
        return_stats=True,
    )
    stats.encoding_used = encoding_used
    return (records, stats) if return_stats else records


# ---------------------------------------------------------------------------
# Fictional Test Data & Self-Test Suite (Investment Group Forensics)
# ---------------------------------------------------------------------------

def _build_fictional_telegram_export() -> dict[str, Any]:
    """Create a realistic, entirely fictional Telegram Desktop JSON export."""
    return {
        "name": "Apex Equity Study Circle (Fictional)",
        "type": "private_supergroup",
        "id": 1999000111,
        "messages": [
            {
                "id": 1001,
                "type": "service",
                "date": "2026-01-15T09:00:00",
                "date_unixtime": "1768467600",
                "actor": "Mentor Desk (+91 90000 11001)",
                "actor_id": "user9000011001",
                "action": "create_group",
                "title": "Apex Equity Study Circle (Fictional)",
                "members": ["Mentor Desk (+91 90000 11001)", "+91 90000 22002"],
                "text": "",
            },
            {
                "id": 1002,
                "type": "message",
                "date": "2026-01-15T09:05:12",
                "date_unixtime": "1768467912",
                "from": "Mentor Desk (+91 90000 11001)",
                "from_id": "user9000011001",
                "text": "Welcome everyone!\nPlease read the pinned notes before asking questions.\nNo personal DMs.",
            },
            {
                "id": 1003,
                "type": "service",
                "date": "2026-01-15T09:06:00",
                "date_unixtime": "1768467960",
                "actor": "Mentor Desk (+91 90000 11001)",
                "actor_id": "user9000011001",
                "action": "pin_message",
                "message_id": 1002,
                "text": "",
            },
            {
                "id": 1004,
                "type": "message",
                "date": "2026-01-15T09:10:00",
                "date_unixtime": "1768468200",
                "edited": "2026-01-15T09:12:30",
                "edited_unixtime": "1768468350",
                "from": "Coordinator (+1 (415) 555-0199)",
                "from_id": "user9000011002",
                "text": [
                    "VIP briefing opens tonight! ",
                    {"type": "bold", "text": "Limited seats"},
                    " — see ",
                    {"type": "text_link", "text": "registration portal", "href": "https://example.invalid/vip"},
                    " or contact ",
                    {"type": "mention", "text": "@desk_demo"},
                    "\nTarget update: ",
                    {"type": "hashtag", "text": "#BlockTrade"},
                ],
            },
            {
                "id": 1005,
                "type": "message",
                "date": "2026-01-15T09:14:22",
                "date_unixtime": "1768468462",
                "from": "Rohan Nair",
                "from_id": "user9000022003",
                "reply_to_message_id": 1004,
                "text": "Is this advisor registered with SEBI? Can we verify first?",
            },
            {
                "id": 1006,
                "type": "message",
                "date": "2026-01-15T09:18:00",
                "date_unixtime": "1768468680",
                "from": None,
                "from_id": None,
                "text": "Anonymous forwarded notice: verify documents independently.",
            },
            {
                "id": 1007,
                "type": "message",
                "date": "2026-01-15T09:20:00",
                "date_unixtime": "1768468800",
                "from": "Coordinator (+1 (415) 555-0199)",
                "from_id": "user9000011002",
                "photo": "photos/photo_1@15-01-2026_09-20-00.jpg",
                "width": 1080,
                "height": 1920,
                "text": "Screenshot attached for reference.",
            },
            {
                "id": 1008,
                "type": "message",
                "date": "2026-01-15T09:22:00",
                "date_unixtime": "1768468920",
                "from": "Coordinator (+1 (415) 555-0199)",
                "from_id": "user9000011002",
                "file": "video_files/briefing_demo.mp4",
                "file_name": "briefing_demo.mp4",
                "media_type": "video_file",
                "mime_type": "video/mp4",
                "duration_seconds": 45,
                "width": 1280,
                "height": 720,
                "text": "",
            },
            {
                "id": 1009,
                "type": "message",
                "date": "2026-01-15T09:24:00",
                "date_unixtime": "1768469040",
                "from": "Asha Rao",
                "from_id": "user9000022004",
                "file": "(File not included. Change data exporting settings to download.)",
                "file_name": "disclosure_sample.pdf",
                "mime_type": "application/pdf",
                "file_size": 204800,
                "text": "Attaching official PDF checklist.",
            },
            {
                "id": 1010,
                "type": "service",
                "date": "2026-01-15T09:26:00",
                "date_unixtime": "1768469160",
                "actor": "+91 90000 33005",
                "actor_id": "user9000033005",
                "action": "join_group_by_link",
                "inviter": "Mentor Desk (+91 90000 11001)",
                "text": "",
            },
            {
                "id": 1011,
                "type": "service",
                "date": "2026-01-15T09:28:00",
                "date_unixtime": "1768469280",
                "actor": "Mentor Desk (+91 90000 11001)",
                "actor_id": "user9000011001",
                "action": "remove_members",
                "members": ["Rohan Nair", "+91 90000 33005"],
                "text": "",
            },
            {
                "id": 1012,
                "type": "message",
                "date": "not-a-valid-date",
                "date_unixtime": "bad-unixtime",
                "from": "9876543210",
                "from_id": "user9000044006",
                "text": "Message with broken timestamps must still not crash.",
            },
        ],
    }


def _run_self_tests() -> tuple[list[dict[str, Any]], TelegramParseStats]:
    """Run comprehensive self-tests covering all Telegram JSON parser requirements."""
    export_dict = _build_fictional_telegram_export()

    # 1. File parsing test with full fictional group export.
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        json_file = tmp_path / "fictional_telegram_result.json"
        json_file.write_text(json.dumps(export_dict, indent=2), encoding="utf-8")

        records, stats = parse_telegram_json_file(json_file, return_stats=True)

        assert stats.total_entries == 12
        assert stats.parsed_messages == 8
        assert stats.service_events == 4
        assert stats.invalid_entries == 0
        assert stats.invalid_timestamps == 1
        assert stats.media_messages == 3
        assert stats.edited_messages == 1
        assert stats.reply_messages == 1
        assert stats.chat_name == "Apex Equity Study Circle (Fictional)"
        assert stats.chat_type == "private_supergroup"
        assert stats.encoding_used == "utf-8-sig"
        assert len(records) == 12

        # Schema and original order checks.
        for rec in records:
            assert tuple(rec.keys()) == OUTPUT_COLUMNS
        assert [rec["message_id"] for rec in records] == list(range(1001, 1013))
        assert all(rec["group"] == "Apex Equity Study Circle (Fictional)" for rec in records)

        # Service events (create, pin, join, remove) preserved and masked.
        assert records[0]["message_type"] == "service"
        assert records[0]["event"] == "create_group"
        assert records[0]["sender"] == "Mentor Desk (+91 ******1001)"
        assert records[0]["sender_id"] == "user9000011001"
        assert "created group" in records[0]["message"]

        assert records[2]["event"] == "pin_message"
        assert "message #1002" in records[2]["message"]

        assert records[9]["event"] == "join_group_by_link"
        assert records[9]["sender"] == "+91 ******3005"
        assert records[9]["sender_id"] == "user9000033005"
        assert "+91 ******1001" in records[9]["message"]

        assert records[10]["event"] == "remove_members"
        assert "Rohan Nair" in records[10]["message"]
        assert "+91 ******3005" in records[10]["message"]
        assert "90000 33005" not in records[10]["message"]

        # Multiline message check.
        assert records[1]["timestamp"] == datetime(2026, 1, 15, 9, 5, 12)
        assert records[1]["message"].count("\n") == 2
        assert "No personal DMs." in records[1]["message"]

        # Text entity array + edited timestamp + masking check.
        assert records[3]["sender"] == "Coordinator (+1 ******0199)"
        assert records[3]["edited_at"] == datetime(2026, 1, 15, 9, 12, 30)
        assert "Limited seats" in records[3]["message"]
        assert "registration portal (https://example.invalid/vip)" in records[3]["message"]
        assert "@desk_demo" in records[3]["message"]
        assert "#BlockTrade" in records[3]["message"]

        # Reply relationship check.
        assert records[4]["reply_to"] == 1004
        assert records[4]["sender"] == "Rohan Nair"

        # Missing sender info check.
        assert records[5]["sender"] == "Unknown"
        assert records[5]["sender_id"] is None

        # Media metadata checks (photo, video, excluded document).
        assert records[6]["media"] is not None
        assert records[6]["media"]["kind"] == "photo"
        assert records[6]["media"]["included"] is True
        assert records[6]["media"]["width"] == 1080

        assert records[7]["media"] is not None
        assert records[7]["media"]["kind"] == "video_file"
        assert records[7]["media"]["file_name"] == "briefing_demo.mp4"
        assert records[7]["media"]["duration_seconds"] == 45
        assert records[7]["message"] == "[briefing_demo.mp4]"

        assert records[8]["media"] is not None
        assert records[8]["media"]["kind"] == "document"
        assert records[8]["media"]["included"] is False
        assert records[8]["media"]["path"] is None
        assert records[8]["media"]["file_size"] == 204800

        # Invalid timestamp handled gracefully without dropping message.
        assert records[11]["timestamp"] is None
        assert records[11]["sender"] == "******3210"
        assert records[11]["sender_id"] == "user9000044006"

        # 2. Unmasked sender option check.
        unmasked = parse_telegram_json(export_dict, mask_senders=False)
        assert unmasked[1]["sender"] == "Mentor Desk (+91 90000 11001)"
        assert unmasked[3]["sender"] == "Coordinator (+1 (415) 555-0199)"
        assert "+91 90000 33005" in unmasked[10]["message"]

        # 3. Private chat + date_unixtime fallback + invalid non-dict entry check.
        private_chat = {
            "name": "Private Check (+91 90000 55555)",
            "type": "personal_chat",
            "id": 777001,
            "messages": [
                "bad-entry-string",
                {
                    "id": 1,
                    "type": "message",
                    "date_unixtime": "1768467912",
                    "from": "Friend",
                    "from_id": "user777001",
                    "text": "Fallback unixtime works.",
                },
            ],
        }
        priv_records, priv_stats = parse_telegram_json(private_chat, return_stats=True)
        assert priv_stats.total_entries == 2
        assert priv_stats.invalid_entries == 1
        assert priv_stats.parsed_messages == 1
        assert isinstance(priv_records[0]["timestamp"], datetime)
        assert priv_records[0]["group"] == "Private Check (+91 ******5555)"
        assert priv_stats.chat_name == "Private Check (+91 ******5555)"
        assert priv_records[0]["timestamp"].tzinfo is None
        priv_unmasked, priv_unmasked_stats = parse_telegram_json(
            private_chat, mask_senders=False, return_stats=True
        )
        assert priv_unmasked[0]["group"] == "Private Check (+91 90000 55555)"
        assert priv_unmasked_stats.chat_name == "Private Check (+91 90000 55555)"

        # 3b. Timestamp consistency & timezone alignment checks.
        ist_export = {
            "name": "IST Timing Group (Fictional)",
            "type": "private_supergroup",
            "messages": [
                {
                    "id": 1,
                    "type": "message",
                    "date": "2026-01-15T09:00:00",
                    "date_unixtime": "1768447800",  # 2026-01-15T03:30:00Z (IST = UTC+05:30)
                    "from": "Host",
                    "text": "Naive local wall-clock timestamp.",
                },
                {
                    "id": 2,
                    "type": "message",
                    "date_unixtime": "1768447860",  # 2026-01-15T03:31:00Z -> 09:01:00 IST
                    "from": "Host",
                    "text": "Unixtime-only fallback aligns to inferred IST offset.",
                },
                {
                    "id": 3,
                    "type": "message",
                    "date": "2026-01-15T03:32:00Z",  # 09:02:00 IST
                    "edited": "2026-01-15T03:35:00+00:00",  # 09:05:00 IST
                    "from": "Host",
                    "text": "Offset-aware ISO aligns to inferred IST offset.",
                },
            ],
        }
        ist_records = parse_telegram_json(ist_export)
        assert all(rec["timestamp"].tzinfo is None for rec in ist_records)
        assert ist_records[0]["timestamp"] == datetime(2026, 1, 15, 9, 0, 0)
        assert ist_records[1]["timestamp"] == datetime(2026, 1, 15, 9, 1, 0)
        assert ist_records[2]["timestamp"] == datetime(2026, 1, 15, 9, 2, 0)
        assert ist_records[2]["edited_at"].tzinfo is None
        assert ist_records[2]["edited_at"] == datetime(2026, 1, 15, 9, 5, 0)
        assert ist_records[0]["timestamp"] < ist_records[1]["timestamp"] < ist_records[2]["timestamp"]

        utc_only_export = {
            "name": "UTC Aligned Group (Fictional)",
            "type": "private_group",
            "messages": [
                {
                    "id": 1,
                    "type": "message",
                    "date": "2026-01-15T14:30:00+05:30",
                    "from": "A",
                    "text": "Explicit IST offset.",
                },
                {
                    "id": 2,
                    "type": "message",
                    "date": "2026-01-15T09:00:00Z",
                    "from": "B",
                    "text": "Explicit Z offset.",
                },
                {
                    "id": 3,
                    "type": "message",
                    "date_unixtime": "1768467600",
                    "from": "C",
                    "text": "Unixtime fallback.",
                },
            ],
        }
        utc_records = parse_telegram_json(utc_only_export)
        assert all(rec["timestamp"].tzinfo is None for rec in utc_records)
        assert all(rec["timestamp"] == datetime(2026, 1, 15, 9, 0, 0) for rec in utc_records)

        # 4. Empty export check.
        empty_records, empty_stats = parse_telegram_json(
            {"name": "Empty Group", "type": "private_group", "messages": []},
            return_stats=True,
        )
        assert empty_records == []
        assert empty_stats.total_entries == 0
        assert empty_stats.parsed_messages == 0

        # 5. Raw JSON string & bytes input check.
        from_str = parse_telegram_json(json.dumps(export_dict))
        assert len(from_str) == 12
        from_bytes = parse_telegram_json(json.dumps(export_dict).encode("utf-8-sig"))
        assert len(from_bytes) == 12

        # 5b. Strict encoding fallback checks (UTF-16 BOM accepted, latin-1/corrupt rejected).
        utf16_file = tmp_path / "utf16_export.json"
        utf16_file.write_text(
            json.dumps({"name": "Café UTF-16", "type": "private_group", "messages": []}),
            encoding="utf-16",
        )
        utf16_records, utf16_stats = parse_telegram_json_file(utf16_file, return_stats=True)
        assert utf16_records == []
        assert utf16_stats.chat_name == "Café UTF-16"
        assert utf16_stats.encoding_used == "utf-16"

        latin1_file = tmp_path / "latin1_export.json"
        latin1_file.write_bytes(b'{"name":"Caf\xe9 Desk","type":"private_group","messages":[]}')

        corrupt_utf16_file = tmp_path / "corrupt_utf16.json"
        corrupt_utf16_file.write_bytes(b"\xff\xfe{")  # Odd byte count with UTF-16 LE BOM

        invalid_utf8_file = tmp_path / "invalid_utf8.json"
        invalid_utf8_file.write_bytes(b"\x80\x81\x82")

        # 6. Malformed JSON & file validation error checks.
        bad_json_file = tmp_path / "broken.json"
        bad_json_file.write_text("{not valid json", encoding="utf-8")

        non_json = tmp_path / "notes.txt"
        non_json.write_text("hello", encoding="utf-8")

        for exc_type, action in [
            (ValueError, lambda: parse_telegram_json("{broken")),
            (ValueError, lambda: parse_telegram_json("   ")),
            (ValueError, lambda: parse_telegram_json("[1, 2, 3]")),
            (ValueError, lambda: parse_telegram_json({"name": "Missing msgs"})),
            (ValueError, lambda: parse_telegram_json({"messages": "oops"})),
            (ValueError, lambda: parse_telegram_json_file(bad_json_file)),
            (ValueError, lambda: parse_telegram_json_file(non_json)),
            (ValueError, lambda: parse_telegram_json_file("   ")),
            (UnicodeDecodeError, lambda: parse_telegram_json_file(latin1_file)),
            (UnicodeDecodeError, lambda: parse_telegram_json_file(corrupt_utf16_file)),
            (UnicodeDecodeError, lambda: parse_telegram_json_file(invalid_utf8_file)),
            (FileNotFoundError, lambda: parse_telegram_json_file(tmp_path / "missing.json")),
            (IsADirectoryError, lambda: parse_telegram_json_file(tmp_path)),
            (TypeError, lambda: parse_telegram_json(12345)),  # type: ignore[arg-type]
            (TypeError, lambda: parse_telegram_json_file(12345)),  # type: ignore[arg-type]
        ]:
            try:
                action()
            except exc_type:
                pass
            else:
                raise AssertionError(f"Expected {exc_type.__name__} to be raised.")

        return records, stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    extracted, run_stats = _run_self_tests()
    print("ALL TESTS PASSED\n")
    print(
        f"Stats: total_entries={run_stats.total_entries}, "
        f"parsed_messages={run_stats.parsed_messages}, "
        f"service_events={run_stats.service_events}, "
        f"invalid_entries={run_stats.invalid_entries}, "
        f"invalid_timestamps={run_stats.invalid_timestamps}, "
        f"media_messages={run_stats.media_messages}, "
        f"edited_messages={run_stats.edited_messages}, "
        f"reply_messages={run_stats.reply_messages}, "
        f"encoding={run_stats.encoding_used}\n"
    )
    print("Sample parsed records (first 5 entries):")
    for rec in extracted[:5]:
        preview = dict(rec)
        preview["timestamp"] = rec["timestamp"].isoformat() if rec["timestamp"] else None
        preview["edited_at"] = rec["edited_at"].isoformat() if rec["edited_at"] else None
        print(json.dumps(preview, ensure_ascii=False))
