"""Telegram Desktop HTML Export Parser for Investment Group Forensics (Crowd X-ray).

Parses exported Telegram Desktop `messages.html` files into structured,
Pandas-compatible records (`list[dict[str, Any]]`) using only Python's standard
library, keeping exact schema and policy compatibility with `chat_parser.py` and
`telegram_parser.py`.

Output columns:
    ("timestamp", "sender", "message", "group", "sender_id", "message_id",
     "message_type", "event", "reply_to", "edited_at", "media")

Timestamp & timezone policy:
    All returned ``timestamp`` and ``edited_at`` values are naive ``datetime``
    objects (or ``None``), matching ``chat_parser.py`` and ``telegram_parser.py``.
    - Telegram Desktop writes HTML date titles in the exporter's local wall-clock
      time (for example, ``"15.01.2026 09:00:00 UTC+05:30"`` or
      ``"15.01.2026 09:00:00"``). That local wall-clock reading is preserved
      verbatim.
    - When an explicit offset appears alongside naive strings, the first valid
      Telegram ``UTC±HH:MM`` / ``GMT±HH:MM`` header offset is used to align
      offset-aware ISO strings (or UTC if none is present), then ``tzinfo`` is
      dropped so every record shares one consistent naive timeline.

Encoding policy:
    HTML export files are decoded strictly using UTF-8 (with or without BOM) or
    UTF-16 (only when a valid UTF-16 BOM is present). Silent ``latin-1`` fallback
    is disallowed so corrupted or mis-encoded files fail loudly.

Privacy policy:
    When ``mask_senders=True``, phone numbers are masked in displayed ``sender``,
    ``group`` (and ``stats.chat_name``), and service event text using the same
    tail-4-digit convention as ``chat_parser.py`` and ``telegram_parser.py``.
    Regular message bodies are left intact so downstream detectors can analyze
    them without altering evidence content.

Run directly (`python3 telegram_html_parser.py`) to execute the built-in
self-test suite using fictional Telegram Desktop HTML exports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import logging
from pathlib import Path
import re
import tempfile
from typing import Any

logger = logging.getLogger(__name__)

# Invisible Unicode formatting/direction marks commonly injected in exports.
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_NON_BREAKING_SPACE_RE = re.compile(r"[\u00a0\u202f]")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Phone number candidate matcher (ITU-T E.164 lengths 7-15 digits validated in callback).
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(\d{1,4}\)[\s.-]*)?\d(?:[\d\s().-]{5,18}\d)(?!\w)"
)
_ISO_DATE_LIKE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Matches trailing Telegram HTML timezone annotations, e.g. "UTC+05:30" or "GMT-4".
_TG_TZ_SUFFIX_RE = re.compile(
    r"\s+(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$",
    re.IGNORECASE,
)

# Matches Telegram message IDs like "message1001" or "go_to_message1001".
_MSG_ID_RE = re.compile(r"(?:go_to_)?message(-?\d+)$", re.IGNORECASE)

# Strict Unicode encodings tried in order (no silent latin-1 fallback).
_DEFAULT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "utf-16")

_SUPPORTED_EXTENSIONS: tuple[str, ...] = (".html", ".htm")

# Known Telegram media wrapper classes -> normalized media kind.
_MEDIA_WRAP_CLASS_TO_KIND: dict[str, str] = {
    "photo_wrap": "photo",
    "video_file_wrap": "video_file",
    "round_video_wrap": "video_message",
    "voice_message_wrap": "voice_message",
    "audio_file_wrap": "audio_file",
    "sticker_wrap": "sticker",
    "animation_wrap": "animation",
    "media_wrap": "document",
}

_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})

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
class TelegramHTMLParseStats:
    """Diagnostic counters collected while parsing a Telegram Desktop HTML export."""

    total_entries: int = 0
    parsed_messages: int = 0
    service_events: int = 0
    invalid_entries: int = 0
    invalid_timestamps: int = 0
    media_messages: int = 0
    edited_messages: int = 0
    reply_messages: int = 0
    chat_name: str | None = None
    encoding_used: str | None = None


def _clean_text(text: str | None, *, collapse_whitespace: bool = False) -> str:
    """Remove invisible Unicode formatting marks and normalize special spaces."""
    if not isinstance(text, str):
        return ""
    cleaned = _INVISIBLE_CHARS_RE.sub("", text)
    cleaned = _NON_BREAKING_SPACE_RE.sub(" ", cleaned)
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    if collapse_whitespace:
        return re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _replace_phone_match(match: re.Match[str]) -> str:
    """Mask digits in a matched phone number, keeping the last 4 digits readable."""
    raw = match.group(0)
    if _ISO_DATE_LIKE_RE.match(raw):
        return raw

    digits = [ch for ch in raw if ch.isdigit()]
    if len(digits) < 7 or len(digits) > 15:
        return raw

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


def mask_phone_numbers(value: str) -> str:
    """Mask phone numbers in displayed identities (consistent with chat/JSON parsers).

    Examples:
        ``"+91 98765 43210"`` -> ``"+91 ******3210"``
        ``"Demo Mentor (+91 9876543210)"`` -> ``"Demo Mentor (+91 ******3210)"``
        ``"+1 (415) 555-0199"`` -> ``"+1 ******0199"``
        ``"9876543210"`` -> ``"******3210"``
    """
    if not isinstance(value, str):
        return ""
    cleaned = _clean_text(value).strip()
    return _PHONE_RE.sub(_replace_phone_match, cleaned)


def _extract_numeric_id(raw_id: str | None) -> int | None:
    """Extract integer message ID from values like ``message1001`` or ``#go_to_message42``."""
    if not raw_id:
        return None
    cleaned = raw_id.strip().lstrip("#")
    match = _MSG_ID_RE.search(cleaned)
    if match:
        return int(match.group(1))
    if re.fullmatch(r"-?\d+", cleaned):
        return int(cleaned)
    return None


def _parse_tz_offset_from_suffix(value: str) -> tuple[str, timedelta | None]:
    """Strip a trailing ``UTC±HH:MM`` / ``GMT±HH:MM`` marker and return ``(base, offset)``."""
    match = _TG_TZ_SUFFIX_RE.search(value)
    if not match:
        return value, None
    sign = 1 if match.group(1) == "+" else -1
    hours = int(match.group(2))
    minutes = int(match.group(3) or "0")
    offset = timedelta(seconds=sign * (hours * 3600 + minutes * 60))
    return value[: match.start()].strip(), offset


def _parse_timestamp_raw(
    value: Any,
    *,
    fallback_offset: timedelta | None = None,
) -> tuple[datetime | None, timedelta | None]:
    """Parse a Telegram HTML timestamp into ``(naive_datetime, detected_offset)``.

    Preserves Telegram Desktop's exported local wall-clock time when the value is
    naive or uses Telegram's ``UTC±HH:MM`` / ``GMT±HH:MM`` suffix. Offset-aware
    ISO-8601 values (``Z``, ``+05:30``) convert to ``fallback_offset`` (or UTC).
    """
    if value is None:
        return None, None
    raw = _clean_text(str(value), collapse_whitespace=True)
    if not raw:
        return None, None

    # Numeric Unix epoch seconds (e.g., data-timestamp attribute).
    if re.fullmatch(r"\d{9,11}", raw):
        target_tz = timezone(fallback_offset) if fallback_offset is not None else timezone.utc
        try:
            dt = datetime.fromtimestamp(int(raw), tz=timezone.utc).astimezone(target_tz)
            return dt.replace(tzinfo=None), None
        except (OSError, OverflowError, ValueError):
            return None, None

    base_str, suffix_offset = _parse_tz_offset_from_suffix(raw)

    # ISO-8601 parsing (handles both naive and explicit-offset strings).
    iso_candidate = base_str[:-1] + "+00:00" if base_str.endswith(("Z", "z")) else base_str
    try:
        parsed = datetime.fromisoformat(iso_candidate)
        if parsed.tzinfo is not None:
            offset = parsed.utcoffset()
            target_tz = timezone(fallback_offset) if fallback_offset is not None else timezone.utc
            return parsed.astimezone(target_tz).replace(tzinfo=None), offset
        return parsed, suffix_offset
    except ValueError:
        pass

    for fmt in (
        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
    ):
        try:
            return datetime.strptime(base_str, fmt), suffix_offset
        except ValueError:
            continue

    return None, None


def _normalize_media_path(ref: str) -> str | None:
    """Reject empty or dangerous references and keep safe local/relative media paths."""
    cleaned = ref.strip()
    if not cleaned:
        return None
    lower = cleaned.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:")):
        return None
    return cleaned


def _infer_service_event(text: str) -> str | None:
    """Infer a concise service event label from Telegram Desktop HTML service text."""
    lower = text.lower()
    if not lower:
        return None
    if "created group" in lower or "created the group" in lower:
        return "create_group"
    if "created channel" in lower:
        return "create_channel"
    if "changed group title" in lower or "changed title" in lower:
        return "edit_group_title"
    if "changed group photo" in lower:
        return "edit_group_photo"
    if "removed group photo" in lower or "deleted group photo" in lower:
        return "delete_group_photo"
    if "pinned" in lower:
        return "pin_message"
    if "joined group by request" in lower:
        return "join_group_by_request"
    if "joined" in lower and "link" in lower:
        return "join_group_by_link"
    if "invited" in lower or "added " in lower:
        return "invite_members"
    if "removed " in lower or "left group" in lower:
        return "remove_members"
    if "migrated" in lower:
        return "migrate_group"
    if "call" in lower:
        return "group_call"
    return "service_event"


def _normalize_multiline(raw: str) -> str:
    """Clean horizontal whitespace while preserving intentional line breaks."""
    lines = [_clean_text(line).strip() for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    # Collapse 3+ consecutive blank lines down to 2, trim outer blank lines.
    result = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return result.strip()


class _TelegramHTMLExtractor(HTMLParser):
    """Extract messages, service events, media, and metadata from Telegram Desktop HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.messages: list[dict[str, Any]] = []
        self.current: dict[str, Any] | None = None
        self.group_name = ""
        self.last_sender = ""
        self.invalid_entries = 0

        # Nesting stacks so inner <div> tags never truncate active fields prematurely.
        self._tag_stack: list[tuple[str, set[str]]] = []
        self._in_page_header_title = False
        self._page_header_depth = 0
        self._header_buffer: list[str] = []

        self._active_field: str | None = None  # "sender" | "message" | "service"
        self._field_depth = 0
        self._text_buffer: list[str] = []

        self._msg_depth = 0
        self._in_reply_to = False
        self._reply_depth = 0

        # Track anchor inside message text so hyperlink URLs stay visible.
        self._active_text_link_href: str | None = None
        self._active_text_link_label: list[str] = []

        # Track active media wrapper (<a class="photo_wrap" ...>) to enrich with child <img>.
        self._active_media_index: int | None = None
        self._media_wrap_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        class_set = set((attributes.get("class") or "").split())
        is_void = tag in _VOID_TAGS

        if not is_void:
            self._tag_stack.append((tag, class_set))
            if self._active_field is not None:
                self._field_depth += 1
            if self._in_page_header_title:
                self._page_header_depth += 1
            if self._in_reply_to:
                self._reply_depth += 1
            if self._active_media_index is not None:
                self._media_wrap_depth += 1
            if self.current is not None:
                self._msg_depth += 1

        # Group/chat title: real Telegram Desktop uses .page_header .text; also accept data-title.
        if tag == "div" and "history" in class_set:
            title = _clean_text(attributes.get("data-title"), collapse_whitespace=True)
            if title and not self.group_name:
                self.group_name = title

        if (
            tag == "div"
            and "text" in class_set
            and any("page_header" in cls for _, cls in self._tag_stack[:-1])
            and not self.group_name
        ):
            self._in_page_header_title = True
            self._page_header_depth = 1
            self._header_buffer = []
            return

        # Start of a new message or service event block.
        if tag == "div" and "message" in class_set and self._msg_depth <= 1:
            self._finish_message()
            is_service = "service" in class_set
            is_joined = "joined" in class_set
            raw_msg_id = attributes.get("id")
            parsed_msg_id = _extract_numeric_id(raw_msg_id)
            if raw_msg_id and parsed_msg_id is None:
                logger.debug("Unrecognized message id attribute: %r", raw_msg_id)

            self.current = {
                "timestamp": None,
                "sender": "",
                "message": "",
                "group": self.group_name,
                "sender_id": None,
                "message_id": parsed_msg_id,
                "message_type": "service" if is_service else "message",
                "event": None,
                "reply_to": None,
                "edited_at": None,
                "media": [],
                "is_joined": is_joined,
                "is_service": is_service,
            }
            self._msg_depth = 1
            return

        if self.current is None:
            return

        # Line breaks inside text / service details must stay as newlines.
        if tag == "br" and self._active_field in ("message", "service"):
            self._text_buffer.append("\n")
            return

        # Separate nested block elements (e.g., quotes/previews) cleanly with a newline.
        if (
            tag in ("div", "p", "blockquote")
            and self._active_field in ("message", "service")
            and self._field_depth > 1
            and self._text_buffer
            and not self._text_buffer[-1].endswith("\n")
        ):
            self._text_buffer.append("\n")

        # Field entry: sender name, message body, or service details.
        if tag == "div" and "from_name" in class_set and self._active_field is None:
            self._active_field = "sender"
            self._field_depth = 1
            self._text_buffer = []
            return

        if tag == "div" and "text" in class_set and self._active_field is None:
            self._active_field = "message"
            self._field_depth = 1
            self._text_buffer = []
            return

        if (
            tag == "div"
            and "details" in class_set
            and self.current["is_service"]
            and self._active_field is None
        ):
            self._active_field = "service"
            self._field_depth = 1
            self._text_buffer = []
            return

        # Timestamp element (standard Telegram Desktop uses <div class="pull_right date details" title="...">).
        if tag == "div" and "date" in class_set:
            ts_value = (
                attributes.get("title")
                or attributes.get("datetime")
                or attributes.get("data-timestamp")
            )
            if ts_value:
                self.current["timestamp"] = ts_value
            return

        # Edited marker (Telegram Desktop often renders <span class="details" title="...">edited</span>).
        if tag == "span" and "details" in class_set:
            edited_title = attributes.get("title")
            if edited_title:
                self.current["edited_at"] = edited_title

        # Reply-to wrapper (Telegram puts href="#go_to_message..." on child <a>).
        if tag == "div" and "reply_to" in class_set:
            self._in_reply_to = True
            self._reply_depth = 1
            href = attributes.get("href")
            if href:
                self.current["reply_to"] = _extract_numeric_id(href)
            return

        if tag == "a":
            href = attributes.get("href")
            if self._in_reply_to and href and self.current["reply_to"] is None:
                self.current["reply_to"] = _extract_numeric_id(href)
                return

            # Hyperlink inside message body text -> preserve href for forensics.
            if self._active_field == "message" and href:
                self._active_text_link_href = _clean_text(href, collapse_whitespace=True)
                self._active_text_link_label = []
                return

            # Media wrapper anchor (relative paths like photos/..., video_files/..., files/...).
            media_kind = next(
                (kind for cls, kind in _MEDIA_WRAP_CLASS_TO_KIND.items() if cls in class_set),
                None,
            )
            if media_kind is not None or (href and href.startswith("file://")):
                safe_ref = _normalize_media_path(href or "")
                if safe_ref:
                    self.current["media"].append({
                        "kind": media_kind or "document",
                        "path": safe_ref,
                    })
                    if not is_void:
                        self._active_media_index = len(self.current["media"]) - 1
                        self._media_wrap_depth = 1
                return

        if tag == "img":
            src = _normalize_media_path(attributes.get("src") or "")
            if src:
                if self._active_media_index is not None:
                    media_entry = self.current["media"][self._active_media_index]
                    media_entry.setdefault("thumbnail", src)
                else:
                    self.current["media"].append({
                        "kind": "image",
                        "path": src,
                    })

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS:
            return

        # Close hyperlink inside message body and append href if distinct from link text.
        if tag == "a" and self._active_text_link_href is not None:
            label = "".join(self._active_text_link_label).strip()
            href = self._active_text_link_href
            if href and href not in label and not href.startswith("#"):
                self._text_buffer.append(f" ({href})")
            self._active_text_link_href = None
            self._active_text_link_label = []

        if self._in_page_header_title:
            self._page_header_depth -= 1
            if self._page_header_depth <= 0:
                self.group_name = _clean_text("".join(self._header_buffer), collapse_whitespace=True)
                self._in_page_header_title = False
                self._header_buffer = []

        if self._in_reply_to:
            self._reply_depth -= 1
            if self._reply_depth <= 0:
                self._in_reply_to = False

        if self._active_media_index is not None:
            self._media_wrap_depth -= 1
            if self._media_wrap_depth <= 0:
                self._active_media_index = None

        if self._active_field is not None:
            self._field_depth -= 1
            if self._field_depth <= 0:
                raw_value = "".join(self._text_buffer)
                if self.current is not None:
                    if self._active_field == "sender":
                        self.current["sender"] = _clean_text(raw_value, collapse_whitespace=True)
                    elif self._active_field == "message":
                        self.current["message"] = _normalize_multiline(raw_value)
                    elif self._active_field == "service":
                        self.current["message"] = _normalize_multiline(raw_value)
                        self.current["event"] = _infer_service_event(self.current["message"])
                self._active_field = None
                self._text_buffer = []

        if self.current is not None:
            self._msg_depth -= 1
            if self._msg_depth <= 0:
                self._finish_message()

        # Pop matching tag from stack defensively (handles malformed HTML cleanly).
        for idx in range(len(self._tag_stack) - 1, -1, -1):
            if self._tag_stack[idx][0] == tag:
                del self._tag_stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_page_header_title:
            self._header_buffer.append(data)
            return

        if self.current is not None and self._active_field is not None:
            self._text_buffer.append(data)
            if self._active_text_link_href is not None:
                self._active_text_link_label.append(data)

    def _finish_message(self) -> None:
        if self.current is None:
            return

        if self._active_field is not None:
            raw_value = "".join(self._text_buffer)
            if self._active_field == "sender":
                self.current["sender"] = _clean_text(raw_value, collapse_whitespace=True)
            elif self._active_field in ("message", "service"):
                self.current["message"] = _normalize_multiline(raw_value)
                if self._active_field == "service":
                    self.current["event"] = _infer_service_event(self.current["message"])

        is_service = bool(self.current.pop("is_service", False))
        is_joined = bool(self.current.pop("is_joined", False))

        self.current["group"] = self.current["group"] or self.group_name

        if is_service:
            # Service events have no regular sender; reset joined-message inheritance.
            self.last_sender = ""
            if not self.current["sender"]:
                self.current["sender"] = "System"
        else:
            if self.current["sender"]:
                self.last_sender = self.current["sender"]
            elif is_joined and self.last_sender:
                self.current["sender"] = self.last_sender
            else:
                self.last_sender = ""

        has_content = bool(
            self.current["message"]
            or self.current["media"]
            or (is_service and self.current["event"])
        )
        if has_content:
            if not self.current["message"] and self.current["media"]:
                first_media = self.current["media"][0]
                first_path = first_media.get("path")
                media_label = (
                    Path(first_path).name
                    if isinstance(first_path, str) and first_path
                    else (first_media.get("kind") or "media")
                )
                self.current["message"] = f"[{media_label}]"
            self.messages.append(self.current)
        elif self.current["timestamp"] or self.current["message_id"] is not None:
            self.invalid_entries += 1

        self.current = None
        self._active_field = None
        self._field_depth = 0
        self._text_buffer = []
        self._msg_depth = 0
        self._in_reply_to = False
        self._reply_depth = 0
        self._active_text_link_href = None
        self._active_text_link_label = []
        self._active_media_index = None
        self._media_wrap_depth = 0

    def close(self) -> None:
        super().close()
        self._finish_message()


def _read_text_with_fallback(
    file_path: Path, encodings: tuple[str, ...] = _DEFAULT_ENCODINGS
) -> tuple[str, str]:
    """Read an HTML export file strictly using supported Unicode encodings.

    UTF-16 is attempted only when a valid UTF-16 BOM (not UTF-32) is present,
    and silent ``latin-1`` fallback is disallowed to avoid mojibake.
    """
    raw_bytes = file_path.read_bytes()
    has_utf16_bom = (
        raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff"))
        and not raw_bytes.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"))
    )

    last_error: UnicodeDecodeError | None = None
    for encoding in encodings:
        if encoding.lower() == "utf-16" and not has_utf16_bom:
            continue
        try:
            return raw_bytes.decode(encoding, errors="strict"), encoding
        except UnicodeDecodeError as exc:
            last_error = exc
            logger.debug("Failed decoding %s with %s: %s", file_path, encoding, exc)
        except UnicodeError as exc:
            logger.debug("Encoding check failed for %s with %s: %s", file_path, encoding, exc)

    raise UnicodeDecodeError(
        last_error.encoding if last_error else "utf-8",
        last_error.object if last_error else raw_bytes,
        last_error.start if last_error else 0,
        last_error.end if last_error else min(len(raw_bytes), 1),
        (
            f"Unable to decode '{file_path}' strictly using encodings {encodings}. "
            "Refusing silent latin-1 fallback to prevent corrupted text."
        ),
    )


def _validate_html_path(file_path: str | Path) -> Path:
    """Validate that ``file_path`` points to an existing ``.html`` / ``.htm`` file."""
    if not isinstance(file_path, (str, Path)):
        raise TypeError(f"file_path must be a str or Path, got {type(file_path).__name__}.")
    if isinstance(file_path, str) and not file_path.strip():
        raise ValueError("file_path must not be empty.")

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Telegram HTML export file not found: '{path}'.")
    if path.is_dir():
        raise IsADirectoryError(f"Expected an HTML file, but got a directory: '{path}'.")
    if path.suffix.lower() not in _SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{path.suffix or '<none>'}'. "
            f"Expected one of {_SUPPORTED_EXTENSIONS}."
        )
    return path


def parse_telegram_html(
    html_content: str,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], TelegramHTMLParseStats]:
    """Parse Telegram Desktop HTML export content into structured message records.

    Args:
        html_content: Raw HTML string from a Telegram Desktop ``messages.html`` export.
        mask_senders: When ``True``, mask phone numbers in ``sender``, ``group``,
            ``stats.chat_name``, and service-event text (matching ``telegram_parser.py``).
        return_stats: When ``True``, return ``(records, TelegramHTMLParseStats)``.

    Returns:
        A list of dicts matching ``OUTPUT_COLUMNS``, or ``(records, stats)`` when
        ``return_stats=True``.

    Raises:
        TypeError: If ``html_content`` is not a ``str``.
    """
    if not isinstance(html_content, str):
        raise TypeError(f"html_content must be a str, got {type(html_content).__name__}.")

    if not html_content.strip():
        stats = TelegramHTMLParseStats(encoding_used="provided_string")
        logger.warning("Telegram HTML input is empty; returning no messages.")
        return ([], stats) if return_stats else []

    extractor = _TelegramHTMLExtractor()
    extractor.feed(html_content)
    extractor.close()

    # Detect a consistent export offset (from first UTC±HH:MM / GMT±HH:MM header).
    export_offset: timedelta | None = None
    for item in extractor.messages:
        _, detected = _parse_timestamp_raw(item["timestamp"])
        if detected is not None:
            export_offset = detected
            break

    raw_group = extractor.group_name or None
    group_display = (
        mask_phone_numbers(raw_group) if mask_senders and raw_group is not None else raw_group
    )

    stats = TelegramHTMLParseStats(
        total_entries=len(extractor.messages) + extractor.invalid_entries,
        invalid_entries=extractor.invalid_entries,
        chat_name=group_display,
        encoding_used="provided_string",
    )

    records: list[dict[str, Any]] = []
    for item in extractor.messages:
        is_service = item["message_type"] == "service"
        sender = item["sender"] or ("System" if is_service else "Unknown")
        message = item["message"]

        if mask_senders:
            sender = mask_phone_numbers(sender)
            if is_service:
                message = mask_phone_numbers(message)

        timestamp, _ = _parse_timestamp_raw(item["timestamp"], fallback_offset=export_offset)
        if timestamp is None:
            stats.invalid_timestamps += 1

        edited_at, _ = _parse_timestamp_raw(item["edited_at"], fallback_offset=export_offset)
        if edited_at is not None:
            stats.edited_messages += 1

        if item["reply_to"] is not None:
            stats.reply_messages += 1

        media = item["media"] or None
        if media is not None:
            stats.media_messages += 1

        if is_service:
            stats.service_events += 1
        else:
            stats.parsed_messages += 1

        records.append({
            "timestamp": timestamp,
            "sender": sender,
            "message": message,
            "group": group_display,
            "sender_id": item["sender_id"],
            "message_id": item["message_id"],
            "message_type": item["message_type"],
            "event": item["event"],
            "reply_to": item["reply_to"],
            "edited_at": edited_at,
            "media": media,
        })

    return (records, stats) if return_stats else records


def parse_telegram_html_file(
    file_path: str | Path,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], TelegramHTMLParseStats]:
    """Read and parse a Telegram Desktop HTML export file (e.g., ``messages.html``).

    Raises:
        TypeError: If ``file_path`` is not a ``str`` or ``Path``.
        ValueError: If path is empty or not an ``.html`` / ``.htm`` file.
        FileNotFoundError: If ``file_path`` does not exist.
        IsADirectoryError: If ``file_path`` points to a directory.
        UnicodeDecodeError: If file bytes cannot be decoded strictly as UTF-8 or UTF-16.
    """
    path = _validate_html_path(file_path)
    content, encoding_used = _read_text_with_fallback(path)
    records, stats = parse_telegram_html(
        content,
        mask_senders=mask_senders,
        return_stats=True,
    )
    stats.encoding_used = encoding_used
    return (records, stats) if return_stats else records


# ---------------------------------------------------------------------------
# Fictional Test Data & Self-Test Suite (Investment Group Forensics)
# ---------------------------------------------------------------------------

def _build_fictional_telegram_html() -> str:
    """Create realistic fictional Telegram Desktop HTML mimicking real exports."""
    return """<!DOCTYPE html>
<html>
  <head><meta charset="utf-8"><title>Exported Data</title></head>
  <body>
    <div class="page_wrap">
      <div class="page_header">
        <div class="content">
          <div class="text bold">Alpha Circle (+91 90000 55555)</div>
        </div>
      </div>
      <div class="page_body chat_page">
        <div class="history">
          <div class="message service" id="message-1">
            <div class="body details">15 January 2026</div>
          </div>
          <div class="message service" id="message1000">
            <div class="body details">Demo Mentor (+91 98765 43210) created group «Alpha Circle»</div>
          </div>
          <div class="message default clearfix" id="message1001">
            <div class="body">
              <div class="pull_right date details" title="15.01.2026 09:00:00 UTC+05:30">09:00</div>
              <div class="from_name">Demo Mentor (+91 9876543210)</div>
              <div class="text">Welcome to our group.<br>Check the <a href="https://example.invalid/vip">portal</a> for notes.<div class="quote">Quoted rule line</div></div>
            </div>
          </div>
          <div class="message default clearfix joined" id="message1002">
            <div class="body">
              <div class="pull_right date details" title="15.01.2026 09:01:00 UTC+05:30">09:01</div>
              <span class="details" title="15.01.2026 09:02:30 UTC+05:30">edited</span>
              <div class="text">Limited seats today!</div>
              <div class="media_wrap clearfix">
                <a class="photo_wrap clearfix pull_left" href="photos/photo_1@15-01-2026_09-01-00.jpg">
                  <img class="photo" src="photos/photo_1_thumb.jpg" />
                </a>
              </div>
            </div>
          </div>
          <div class="message default clearfix" id="message1003">
            <div class="body">
              <div class="pull_right date details" title="15.01.2026 09:05:00 UTC+05:30">09:05</div>
              <div class="from_name">Rohan</div>
              <div class="reply_to details">In reply to <a href="#go_to_message1001" onclick="return GoToMessage(1001)">this message</a></div>
              <div class="text">Can we verify the advisor first?</div>
            </div>
          </div>
          <div class="message default clearfix" id="message1004">
            <div class="body">
              <div class="pull_right date details" title="bad-timestamp">09:06</div>
              <div class="from_name">Asha</div>
              <div class="media_wrap clearfix">
                <a class="media_wrap clearfix pull_left" href="files/checklist.pdf">checklist.pdf</a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </body>
</html>
"""


def _run_self_tests() -> tuple[list[dict[str, Any]], TelegramHTMLParseStats]:
    """Run comprehensive self-tests covering real Telegram Desktop HTML features."""
    sample_html = _build_fictional_telegram_html()
    records, stats = parse_telegram_html(sample_html, return_stats=True)

    assert len(records) == 6
    assert stats.total_entries == 6
    assert stats.service_events == 2
    assert stats.parsed_messages == 4
    assert stats.edited_messages == 1
    assert stats.reply_messages == 1
    assert stats.media_messages == 2
    assert stats.invalid_timestamps == 3  # message-1, message1000 (no date attr), and message1004 ("bad-timestamp")
    assert stats.chat_name == "Alpha Circle (+91 ******5555)"

    for rec in records:
        assert tuple(rec.keys()) == OUTPUT_COLUMNS
        assert rec["group"] == "Alpha Circle (+91 ******5555)"
        if rec["timestamp"] is not None:
            assert isinstance(rec["timestamp"], datetime)
            assert rec["timestamp"].tzinfo is None

    # Service event preserved & phone masked.
    assert records[1]["message_type"] == "service"
    assert records[1]["event"] == "create_group"
    assert "98765 43210" not in records[1]["message"]
    assert "+91 ******3210" in records[1]["message"]

    # Real Telegram date format with UTC+05:30, <br>, nested <div>, and text link URL.
    assert records[2]["message_id"] == 1001
    assert records[2]["sender"] == "Demo Mentor (+91 ******3210)"
    assert records[2]["timestamp"] == datetime(2026, 1, 15, 9, 0, 0)
    assert (
        "Welcome to our group.\nCheck the portal (https://example.invalid/vip) for notes.\nQuoted rule line"
        == records[2]["message"]
    )

    # Joined consecutive message inherits sender, preserves edited_at & photo metadata.
    assert records[3]["message_id"] == 1002
    assert records[3]["sender"] == "Demo Mentor (+91 ******3210)"
    assert records[3]["edited_at"] == datetime(2026, 1, 15, 9, 2, 30)
    assert records[3]["media"] == [{
        "kind": "photo",
        "path": "photos/photo_1@15-01-2026_09-01-00.jpg",
        "thumbnail": "photos/photo_1_thumb.jpg",
    }]

    # Reply link extracted from child <a> with #go_to_message1001.
    assert records[4]["sender"] == "Rohan"
    assert records[4]["reply_to"] == 1001

    # Invalid timestamp kept gracefully; media-only document produces readable placeholder.
    assert records[5]["timestamp"] is None
    assert records[5]["media"] == [{"kind": "document", "path": "files/checklist.pdf"}]
    assert records[5]["message"] == "[checklist.pdf]"

    # Unmasked option preserves phone numbers in sender, group, and service event text.
    unmasked, unmasked_stats = parse_telegram_html(sample_html, mask_senders=False, return_stats=True)
    assert unmasked[2]["sender"] == "Demo Mentor (+91 9876543210)"
    assert unmasked[2]["group"] == "Alpha Circle (+91 90000 55555)"
    assert unmasked_stats.chat_name == "Alpha Circle (+91 90000 55555)"
    assert "+91 98765 43210" in unmasked[1]["message"]

    # Empty input.
    empty_records, empty_stats = parse_telegram_html("   ", return_stats=True)
    assert empty_records == []
    assert empty_stats.total_entries == 0

    # File-based checks (UTF-8, UTF-16 BOM, rejecting latin-1/corrupt/invalid extensions).
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        utf8_file = tmp_path / "messages.html"
        utf8_file.write_text(sample_html, encoding="utf-8")
        f_records, f_stats = parse_telegram_html_file(utf8_file, return_stats=True)
        assert len(f_records) == 6
        assert f_stats.encoding_used == "utf-8-sig"

        utf16_file = tmp_path / "messages_utf16.html"
        utf16_file.write_text(sample_html, encoding="utf-16")
        u16_records, u16_stats = parse_telegram_html_file(utf16_file, return_stats=True)
        assert len(u16_records) == 6
        assert u16_stats.encoding_used == "utf-16"

        latin1_file = tmp_path / "bad_latin1.html"
        latin1_file.write_bytes(b'<div class="text">Caf\xe9</div>')

        corrupt_utf16 = tmp_path / "bad_utf16.html"
        corrupt_utf16.write_bytes(b"\xff\xfe<")

        txt_file = tmp_path / "notes.txt"
        txt_file.write_text("hello", encoding="utf-8")

        for exc_type, action in [
            (UnicodeDecodeError, lambda: parse_telegram_html_file(latin1_file)),
            (UnicodeDecodeError, lambda: parse_telegram_html_file(corrupt_utf16)),
            (ValueError, lambda: parse_telegram_html_file(txt_file)),
            (ValueError, lambda: parse_telegram_html_file("  ")),
            (FileNotFoundError, lambda: parse_telegram_html_file(tmp_path / "missing.html")),
            (IsADirectoryError, lambda: parse_telegram_html_file(tmp_path)),
            (TypeError, lambda: parse_telegram_html(123)),  # type: ignore[arg-type]
            (TypeError, lambda: parse_telegram_html_file(123)),  # type: ignore[arg-type]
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
    print(f"Stats: {run_stats}\n")
    print("Sample records:")
    for record in extracted:
        preview = dict(record)
        preview["timestamp"] = record["timestamp"].isoformat() if record["timestamp"] else None
        preview["edited_at"] = record["edited_at"].isoformat() if record["edited_at"] else None
        print(json.dumps(preview, ensure_ascii=False))
