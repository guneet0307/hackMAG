"""WhatsApp Chat Parser for the Investment Group Forensics project.

Parses exported WhatsApp `.txt` chat logs into clean, Pandas-compatible
structured records (`list[dict[str, Any]]`) with timestamp normalization,
multiline message assembly, system notification filtering, resilient invalid-line
handling, and phone number masking for displayed sender identities.

Run directly (`python3 chat_parser.py`) to execute the built-in self-test suite
using fictional Investment Group Forensics chat exports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
from pathlib import Path
import re
import tempfile
from typing import Any, Iterable

logger = logging.getLogger(__name__)

# Invisible Unicode formatting/direction marks commonly injected by WhatsApp exports
# (especially iOS exports and phone numbers wrapped in LTR/RTL isolates).
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_NON_BREAKING_SPACE_RE = re.compile(r"[\u00a0\u202f]")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# WhatsApp export header formats:
#   iOS (bracketed):     [12/01/2026, 09:15:30] Alice: Hello
#   Android (dash sep):  12/01/2026, 09:15 - Alice: Hello
_DATE_PART = r"(?P<date>\d{1,4}[./-]\d{1,2}[./-]\d{1,4})"
_TIME_PART = r"(?P<time>\d{1,2}:\d{2}(?::\d{2})?(?:\s*[aApP]\.?[mM]\.?)?)"

_HEADER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"^\[{_DATE_PART}[,\s]+{_TIME_PART}\]\s+(?P<body>.*)$"),
    re.compile(rf"^{_DATE_PART}[,\s]+{_TIME_PART}(?:\s*[-–—]\s*|:\s+)(?P<body>.*)$"),
)

_HEADER_PREFIX_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\[{_DATE_PART}[,\s]+{_TIME_PART}\]\s+"),
    re.compile(rf"{_DATE_PART}[,\s]+{_TIME_PART}(?:\s*[-–—]\s*|:\s+)"),
)
_DATE_ONLY_TAIL_PATTERN = re.compile(rf"{_DATE_PART}\s*,?\s*$")
_BRACKETED_HEADER_TAIL_PATTERN = re.compile(
    rf"^\[{_DATE_PART}[,\s]+{_TIME_PART}\]\s*$"
)
_TIME_HEADER_LINE_PATTERN = re.compile(
    rf"^\s*{_TIME_PART}(?:\]\s*|\s*[-–—]\s*|:\s+)(?P<body>.*)$"
)
_HEADER_BOUNDARY_CHARS = frozenset(".!?;,|[])}")

# Splits "Sender: message" (also allows empty message right before a multiline body).
_SENDER_MESSAGE_RE = re.compile(r"^(?P<sender>[^:]+?)(?::\s(?P<message>.*)|:(?P<empty>))$")

# Phone number candidate matcher (ITU-T E.164 lengths 7-15 digits validated in callback).
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(\d{1,4}\)[\s.-]*)?\d(?:[\d\s().-]{5,18}\d)(?!\w)"
)
_ISO_DATE_LIKE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# System notification phrases that may still contain a colon inside the line
# (for example: 'Admin changed the group description: Follow pinned rules').
_SYSTEM_EVENT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^messages and calls are end-to-end encrypted\b", re.IGNORECASE),
    re.compile(r"^messages to this (?:group|chat) are now secured\b", re.IGNORECASE),
    re.compile(r"^your security code with .+ changed\b", re.IGNORECASE),
    re.compile(r"^you (?:were added|were removed|created group|created this group|joined using|left)\b", re.IGNORECASE),
    re.compile(r"^.+\b(?:created group|created this group)\s+[\"“']", re.IGNORECASE),
    re.compile(r"^.+\bchanged the subject\b", re.IGNORECASE),
    re.compile(r"^.+\bchanged the group (?:description|icon|settings)\b", re.IGNORECASE),
    re.compile(r"^.+\bchanged this group's (?:icon|settings|description)\b", re.IGNORECASE),
    re.compile(r"^.+\bdeleted this group's icon\b", re.IGNORECASE),
    re.compile(r"^.+\b(?:added|removed)\s+(?:you|\+?\d|\S)", re.IGNORECASE),
    re.compile(r"^.+\bjoined using (?:this group's )?(?:invite link|a group link)\b", re.IGNORECASE),
    re.compile(r"^.+\bpinned a message\b", re.IGNORECASE),
    re.compile(r"^.+\bturned (?:on|off) disappearing messages\b", re.IGNORECASE),
    re.compile(r"^.+\bupdated the message timer\b", re.IGNORECASE),
    re.compile(r"^.+\bchanged their phone number\b", re.IGNORECASE),
    re.compile(r"^.+\bstarted a call\b", re.IGNORECASE),
)

_SYSTEM_SENDER_VERBS_RE = re.compile(
    r"\b(?:"
    r"changed the (?:subject|group description|group icon|group settings)|"
    r"changed this group's|"
    r"created (?:group|this group)|"
    r"joined using|"
    r"pinned a message|"
    r"turned (?:on|off) disappearing messages|"
    r"updated the message timer|"
    r"changed their phone number|"
    r"messages and calls are end-to-end encrypted|"
    r"security code with"
    r")\b",
    re.IGNORECASE,
)

# Encodings tried in order when reading WhatsApp export files.
_DEFAULT_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "utf-16", "latin-1")

OUTPUT_COLUMNS: tuple[str, ...] = ("timestamp", "sender", "message")


@dataclass
class ParseStats:
    """Diagnostic counters collected while parsing a WhatsApp export."""

    total_lines: int = 0
    parsed_messages: int = 0
    multiline_continuations: int = 0
    system_notifications_ignored: int = 0
    invalid_lines_skipped: int = 0
    blank_lines_outside_messages: int = 0
    detected_dayfirst: bool = True
    encoding_used: str | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _HeaderPrefix:
    start: int
    end: int
    date: str
    time: str
    has_boundary: bool


def _clean_text(text: str, *, strip_controls: bool = True) -> str:
    """Remove invisible WhatsApp bidi marks and normalize special spaces."""
    cleaned = _INVISIBLE_CHARS_RE.sub("", text)
    cleaned = _NON_BREAKING_SPACE_RE.sub(" ", cleaned)
    if strip_controls:
        cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    return cleaned


def _match_header(line: str) -> re.Match[str] | None:
    """Match a line against supported WhatsApp timestamp header formats."""
    for pattern in _HEADER_PATTERNS:
        match = pattern.match(line)
        if match:
            return match
    return None


def _find_header_prefixes(line: str) -> list[_HeaderPrefix]:
    """Find timestamp prefixes anywhere in a line without splitting on text punctuation."""
    prefixes: dict[int, _HeaderPrefix] = {}
    for pattern in _HEADER_PREFIX_PATTERNS:
        for match in pattern.finditer(line):
            start = match.start()
            has_boundary = _has_header_boundary(line, start)
            prefixes[start] = _HeaderPrefix(
                start=start,
                end=match.end(),
                date=match.group("date"),
                time=match.group("time"),
                has_boundary=has_boundary,
            )
    return sorted(prefixes.values(), key=lambda prefix: prefix.start)


def _has_header_boundary(line: str, start: int) -> bool:
    previous = line[start - 1] if start else ""
    return start == 0 or previous.isspace() or previous in _HEADER_BOUNDARY_CHARS


def _match_sender_message(body: str) -> re.Match[str] | None:
    """Validate a sender/message separator after a timestamp prefix."""
    match = _SENDER_MESSAGE_RE.match(body.strip())
    if not match or not match.group("sender").strip():
        return None

    sender = match.group("sender").strip()
    message = match.group("message") or ""
    if (
        re.fullmatch(r"[a-z][a-z0-9+.-]*", sender, re.IGNORECASE)
        and message.lstrip().startswith("/")
    ):
        return None
    return match


def _split_date_tokens(date_str: str) -> tuple[int, int, int, bool] | None:
    """Split a date string into numeric parts and indicate if year-first.

    Returns ``(first, second, third, is_year_first)`` or ``None`` if malformed.
    """
    parts = re.split(r"[./-]", date_str.strip())
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    a, b, c = (int(p) for p in parts)
    is_year_first = len(parts[0]) == 4
    return a, b, c, is_year_first


def _detect_dayfirst(lines: Iterable[str], default_dayfirst: bool = True) -> bool:
    """Infer DD/MM vs MM/DD ordering across all candidate header dates.

    Falls back to ``default_dayfirst`` when every non-ISO date in the file is
    ambiguous (both day and month <= 12).
    """
    saw_dayfirst_only = False
    saw_monthfirst_only = False

    for raw_line in lines:
        line = _clean_text(raw_line).strip()
        for prefix in _find_header_prefixes(line):
            if not prefix.has_boundary or _match_sender_message(line[prefix.end :]) is None:
                continue
            tokens = _split_date_tokens(prefix.date)
            if not tokens:
                continue
            first, second, _third, is_year_first = tokens
            if is_year_first:
                continue
            if first > 12 and 1 <= second <= 12:
                saw_dayfirst_only = True
            elif second > 12 and 1 <= first <= 12:
                saw_monthfirst_only = True

    if saw_dayfirst_only and not saw_monthfirst_only:
        return True
    if saw_monthfirst_only and not saw_dayfirst_only:
        return False
    return default_dayfirst


def _normalize_time_string(time_str: str) -> tuple[str, bool]:
    """Normalize a WhatsApp time string and return ``(normalized, has_ampm)``."""
    t = _clean_text(time_str).strip()
    t = re.sub(r"\s+", " ", t)
    # Normalize dotted meridiem markers such as "a.m." / "p.m." -> "AM" / "PM".
    t = re.sub(r"(?i)\ba\.?m\.?$", "AM", t)
    t = re.sub(r"(?i)\bp\.?m\.?$", "PM", t)
    # Ensure a single space before AM/PM if omitted (e.g., "9:30PM").
    t = re.sub(r"(?i)(\d)(AM|PM)$", r"\1 \2", t)
    has_ampm = t.endswith(("AM", "PM"))
    return t, has_ampm


def _parse_timestamp(date_str: str, time_str: str, *, dayfirst: bool) -> datetime | None:
    """Parse common WhatsApp date and time strings into a ``datetime``.

    Returns ``None`` for malformed or impossible calendar dates/times.
    """
    tokens = _split_date_tokens(date_str)
    if not tokens:
        return None
    p1, p2, p3, is_year_first = tokens
    raw_parts = re.split(r"[./-]", date_str.strip())

    try:
        if is_year_first:
            year, month, day = p1, p2, p3
        else:
            if len(raw_parts[2]) == 4:
                year = p3
            elif len(raw_parts[2]) == 2:
                year = 2000 + p3
            else:
                return None

            if dayfirst:
                day, month = p1, p2
            else:
                month, day = p1, p2

        norm_time, has_ampm = _normalize_time_string(time_str)
        time_parts_count = norm_time.split(" ")[0].count(":")
        if has_ampm:
            time_fmt = "%I:%M:%S %p" if time_parts_count == 2 else "%I:%M %p"
        else:
            time_fmt = "%H:%M:%S" if time_parts_count == 2 else "%H:%M"

        parsed_time = datetime.strptime(norm_time, time_fmt)
        return datetime(
            year=year,
            month=month,
            day=day,
            hour=parsed_time.hour,
            minute=parsed_time.minute,
            second=parsed_time.second,
        )
    except ValueError:
        return None


def _is_valid_timestamp(date_str: str, time_str: str) -> bool:
    return any(
        _parse_timestamp(date_str, time_str, dayfirst=dayfirst) is not None
        for dayfirst in (True, False)
    )


def _join_wrapped_headers(
    lines: list[str],
) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """Join physical lines only when a wrapped timestamp and sender are verifiable."""
    logical_lines: list[tuple[int, str]] = []
    ambiguous_date_fragments: list[tuple[int, str]] = []
    line_index = 0

    while line_index < len(lines):
        line_number = line_index + 1
        current = _clean_text(lines[line_index]).strip()
        next_line = (
            _clean_text(lines[line_index + 1]).strip()
            if line_index + 1 < len(lines)
            else ""
        )

        if current and next_line:
            bracketed_tail = _BRACKETED_HEADER_TAIL_PATTERN.match(current)
            if (
                bracketed_tail is not None
                and _match_sender_message(next_line) is not None
                and _is_valid_timestamp(
                    bracketed_tail.group("date"),
                    bracketed_tail.group("time"),
                )
            ):
                logical_lines.append((line_number, f"{current} {next_line}"))
                line_index += 2
                continue

            trailing_prefix = next(
                (
                    prefix
                    for prefix in reversed(_find_header_prefixes(current))
                    if prefix.end == len(current) and prefix.has_boundary
                ),
                None,
            )
            if (
                trailing_prefix is not None
                and _match_sender_message(next_line) is not None
                and _is_valid_timestamp(trailing_prefix.date, trailing_prefix.time)
            ):
                logical_lines.append((line_number, f"{current} {next_line}"))
                line_index += 2
                continue

            date_match = _DATE_ONLY_TAIL_PATTERN.search(current)
            if date_match and _has_header_boundary(current, date_match.start()):
                time_match = _TIME_HEADER_LINE_PATTERN.match(next_line)
                if time_match:
                    sender_line = time_match.group("body")
                    if (
                        _match_sender_message(sender_line) is not None
                        and _is_valid_timestamp(
                            date_match.group("date"),
                            time_match.group("time"),
                        )
                    ):
                        logical_lines.append((line_number, f"{current} {next_line}"))
                        line_index += 2
                        continue
                    ambiguous_date_fragments.append((line_number, current))

        logical_lines.append((line_number, lines[line_index]))
        line_index += 1

    return logical_lines, ambiguous_date_fragments


def _is_system_notification(body: str, sender_candidate: str | None) -> bool:
    """Determine whether a timestamped WhatsApp entry is a system notification."""
    cleaned_body = body.strip()
    if not cleaned_body:
        return True

    # Lines without a "Sender: Message" separator are always system notices.
    if sender_candidate is None:
        return True

    cleaned_sender = sender_candidate.strip()
    if not cleaned_sender:
        return True

    # Catch system events that embed a colon (e.g., group description updates).
    if _SYSTEM_SENDER_VERBS_RE.search(cleaned_sender):
        return True

    for pattern in _SYSTEM_EVENT_PATTERNS:
        if pattern.match(cleaned_body):
            # Guard against rare normal user messages starting with "<Name>: ..."
            # where the user's message body itself merely mentions an action.
            if cleaned_body.startswith(f"{cleaned_sender}:"):
                # Only treat as system if the phrase occurs inside the sender prefix
                # (handled above) or matches an unambiguous encryption/security notice.
                lowered = cleaned_sender.lower()
                if any(
                    phrase in lowered
                    for phrase in (
                        "messages and calls",
                        "messages to this",
                        "security code",
                        "you were ",
                        "you created ",
                        "you joined ",
                    )
                ):
                    return True
                continue
            return True

    return False


def _replace_phone_match(match: re.Match[str]) -> str:
    """Mask digits in a matched phone number while preserving readability."""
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


def mask_phone_numbers(sender: str) -> str:
    """Mask phone numbers in a sender display identity.

    Examples:
        ``"+91 98765 43210"`` -> ``"+91 ******3210"``
        ``"+1 (415) 555-0199"`` -> ``"+1 ******0199"``
        ``"9876543210"`` -> ``"******3210"``
        ``"VIP Admin (+91 98765 43210)"`` -> ``"VIP Admin (+91 ******3210)"``
        ``"Aarav Mehta"`` -> ``"Aarav Mehta"``
    """
    if not isinstance(sender, str):
        return ""
    cleaned = _clean_text(sender).strip()
    return _PHONE_RE.sub(_replace_phone_match, cleaned)


def _read_text_with_fallback(
    file_path: Path, encodings: tuple[str, ...] = _DEFAULT_ENCODINGS
) -> tuple[str, str]:
    """Read a text file by trying common WhatsApp export encodings."""
    last_error: UnicodeDecodeError | None = None
    for encoding in encodings:
        try:
            content = file_path.read_text(encoding=encoding)
            return content, encoding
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


def _validate_chat_path(file_path: str | Path) -> Path:
    """Validate that ``file_path`` points to an existing `.txt` file."""
    if not isinstance(file_path, (str, Path)):
        raise TypeError(f"file_path must be a str or Path, got {type(file_path).__name__}.")
    if isinstance(file_path, str) and not file_path.strip():
        raise ValueError("file_path must not be empty.")

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"WhatsApp export file not found: '{path}'.")
    if path.is_dir():
        raise IsADirectoryError(f"Expected a .txt file, but got a directory: '{path}'.")
    if path.suffix.lower() != ".txt":
        raise ValueError(
            f"Unsupported file extension '{path.suffix or '<none>'}'. Expected a '.txt' export."
        )
    return path


def parse_chat_text(
    text: str,
    *,
    dayfirst: bool | None = None,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], ParseStats]:
    """Parse raw WhatsApp export text into Pandas-compatible message records.

    Args:
        text: Raw contents of a WhatsApp exported `.txt` chat file.
        dayfirst: Force DD/MM (`True`) or MM/DD (`False`) date parsing. If `None`,
            automatically infers ordering from dates in the chat (defaulting to
            `True` when all dates are ambiguous).
        mask_senders: When `True`, mask phone numbers in displayed sender identities.
        return_stats: When `True`, return ``(records, ParseStats)``.

    Returns:
        A list of dicts with keys ``("timestamp", "sender", "message")`` ready for
        ``pandas.DataFrame(records)``, or ``(records, stats)`` if ``return_stats=True``.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be a str, got {type(text).__name__}.")

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    logical_lines, ambiguous_date_fragments = _join_wrapped_headers(lines)

    resolved_dayfirst = (
        _detect_dayfirst((line for _, line in logical_lines), default_dayfirst=True)
        if dayfirst is None
        else bool(dayfirst)
    )
    stats = ParseStats(total_lines=len(lines), detected_dayfirst=resolved_dayfirst)

    if not normalized.strip():
        logger.warning("WhatsApp chat input is empty; returning no messages.")
        return ([], stats) if return_stats else []

    records: list[dict[str, Any]] = []
    current_message: dict[str, Any] | None = None
    pending_blanks: list[str] = []

    def add_warning(line_no: int, message: str, line: str) -> None:
        warning = f"Line {line_no}: {message}: {line[:120]!r}"
        stats.warnings.append(warning)
        logger.warning("%s", warning)

    for line_no, fragment in ambiguous_date_fragments:
        add_warning(
            line_no,
            "Possible wrapped timestamp could not be paired with a valid sender; retained as message text",
            fragment,
        )

    def finalize_current() -> None:
        nonlocal current_message, pending_blanks
        if current_message is not None:
            current_message["message"] = current_message["message"].strip()
            records.append(current_message)
            current_message = None
        pending_blanks = []

    for line_no, raw_line in logical_lines:
        cleaned_line = _clean_text(raw_line)
        stripped = cleaned_line.strip()

        # Preserve internal blank lines only inside an active multiline message.
        if not stripped:
            if current_message is not None:
                pending_blanks.append("")
            else:
                stats.blank_lines_outside_messages += 1
            continue

        prefixes = _find_header_prefixes(stripped)
        headers: list[tuple[_HeaderPrefix, datetime]] = []
        malformed_header_at_start = False
        system_notice_at_start = False

        for prefix in prefixes:
            timestamp = _parse_timestamp(
                prefix.date,
                prefix.time,
                dayfirst=resolved_dayfirst,
            )
            sender_match = _match_sender_message(stripped[prefix.end :])

            if timestamp is None:
                if prefix.has_boundary:
                    add_warning(line_no, "Possible message header has an invalid timestamp", stripped)
                    if prefix.start == 0:
                        malformed_header_at_start = True
                continue

            if prefix.start == 0 and sender_match is None:
                system_notice_at_start = True
                continue

            if sender_match is None:
                if prefix.has_boundary:
                    add_warning(
                        line_no,
                        "Timestamp-like text has no verifiable sender separator; retained as message text",
                        stripped,
                    )
                continue

            if not prefix.has_boundary:
                add_warning(
                    line_no,
                    "Possible message header has no clear boundary; retained as message text",
                    stripped,
                )
                continue

            headers.append((prefix, timestamp))

        if system_notice_at_start:
            finalize_current()
            stats.system_notifications_ignored += 1

        if malformed_header_at_start:
            finalize_current()
            stats.invalid_lines_skipped += 1

        for header_index, (prefix, timestamp) in enumerate(headers):
            body_end = (
                headers[header_index + 1][0].start
                if header_index + 1 < len(headers)
                else len(stripped)
            )
            body = stripped[prefix.end : body_end].strip()
            sender_match = _match_sender_message(body)
            sender_candidate = sender_match.group("sender") if sender_match else None

            if _is_system_notification(body, sender_candidate):
                finalize_current()
                stats.system_notifications_ignored += 1
                logger.debug("Line %d: ignored system notification: %r", line_no, body[:120])
                continue

            if sender_match is None:
                add_warning(
                    line_no,
                    "Message header could not be paired with a sender; content was not reassigned",
                    body,
                )
                continue

            message_body = sender_match.group("message")
            message_text = "" if message_body is None else message_body.strip()
            sender_display = sender_match.group("sender").strip()
            if mask_senders:
                sender_display = mask_phone_numbers(sender_display)

            finalize_current()
            current_message = {
                "timestamp": timestamp,
                "sender": sender_display,
                "message": message_text,
            }

        if headers:
            continue
        if malformed_header_at_start:
            continue
        if system_notice_at_start:
            continue

        # Non-header line: append as continuation if inside an active message,
        # otherwise skip cleanly as an invalid/orphan line.
        if current_message is not None:
            if pending_blanks:
                current_message["message"] += "\n" * len(pending_blanks)
                pending_blanks = []
            if current_message["message"]:
                current_message["message"] += "\n" + cleaned_line.rstrip()
            else:
                current_message["message"] = cleaned_line.rstrip()
            stats.multiline_continuations += 1
        else:
            stats.invalid_lines_skipped += 1
            logger.debug("Line %d: skipping invalid/orphan line: %r", line_no, stripped[:120])

    finalize_current()
    stats.parsed_messages = len(records)
    return (records, stats) if return_stats else records


def parse_chat_file(
    file_path: str | Path,
    *,
    dayfirst: bool | None = None,
    mask_senders: bool = True,
    return_stats: bool = False,
) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], ParseStats]:
    """Read and parse a WhatsApp exported `.txt` chat file.

    Args:
        file_path: Path to the exported `.txt` chat file.
        dayfirst: Force DD/MM (`True`) or MM/DD (`False`) date parsing, or `None`
            to auto-detect.
        mask_senders: Mask phone numbers in displayed sender identities.
        return_stats: When `True`, return ``(records, ParseStats)``.

    Returns:
        Structured list of dicts (keys: ``timestamp``, ``sender``, ``message``),
        or ``(records, stats)`` when ``return_stats=True``.

    Raises:
        TypeError: If ``file_path`` is not a ``str`` or ``Path``.
        ValueError: If ``file_path`` is empty or not a ``.txt`` file.
        FileNotFoundError: If ``file_path`` does not exist.
        IsADirectoryError: If ``file_path`` points to a directory.
        UnicodeDecodeError: If the file cannot be decoded with supported encodings.
        OSError: If the file cannot be read due to OS/permission errors.
    """
    path = _validate_chat_path(file_path)
    content, encoding_used = _read_text_with_fallback(path)
    records, stats = parse_chat_text(
        content,
        dayfirst=dayfirst,
        mask_senders=mask_senders,
        return_stats=True,
    )
    stats.encoding_used = encoding_used
    return (records, stats) if return_stats else records


def to_dataframe(records: list[dict[str, Any]]) -> Any:
    """Convert parsed message records into a ``pandas.DataFrame``.

    Raises:
        ImportError: If ``pandas`` is not installed in the active environment.
    """
    try:
        import pandas as pd
    except ImportError as exc:
        raise ImportError(
            "pandas is required for to_dataframe(). Install it with 'pip install pandas', "
            "or use the list[dict] returned directly by parse_chat_file()."
        ) from exc

    return pd.DataFrame(records, columns=list(OUTPUT_COLUMNS))


# ---------------------------------------------------------------------------
# Fictional Test Data & Self-Test Suite (Investment Group Forensics)
# ---------------------------------------------------------------------------

def _build_fictional_android_chat() -> str:
    """Create fictional Android-style WhatsApp export test data."""
    return "\n".join(
        [
            "\ufeffCORRUPTED HEADER LINE BEFORE CHAT START",
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted. No one outside of this chat, not even WhatsApp, can read or listen to them.",
            '14/01/2026, 09:01 - \u200e+91 98765 43210 created group "Alpha Wealth VIP Signals"',
            "14/01/2026, 09:02 - +91 98765 43210 added +91 91234 56789",
            "14/01/2026, 09:03 - +91 98765 43210 changed the group description: Daily tips only. Do not DM admins!",
            "14/01/2026, 09:05 - +91 98765 43210: Welcome everyone to Alpha Wealth VIP Signals!",
            "Today's special pick goes live at 10:30 sharp.",
            "",
            "Target: +35% within 48 hours.",
            "Details: https://example.invalid/alpha-brief",
            "14/01/2026, 09:12 - Rohan Mehta: Is this SEBI registered? Do we have audited returns?",
            "14/01/2026, 09:13 - VIP Admin (+1 (415) 555-0199): All paperwork is inside the private portal.",
            "Guaranteed weekly payout — limited seats!",
            "14/01/2026, 09:15 - +91 98765 43210 pinned a message",
            "ORPHAN GARBAGE AFTER SYSTEM NOTICE MUST BE SKIPPED",
            "14/01/2026, 09:18 - Priya Nair: Looks suspicious... I am checking company filings first.",
            "14/01/2026, 09:20 - 9876543210: Screenshots posted! Profits doubled overnight!",
            "31/02/2026, 25:61 - Ghost: Impossible date and time should fail gracefully",
            "14/01/2026, 09:25 - +91 91234 56789 left",
            "14/01/2026, 09:26 - +91 98765 43210: Act before 11:00 or your slot will be released.",
            "14/01/2026, 09:30 - Desk 42: Reminder: always verify advisor credentials independently.",
        ]
    )


def _format_table(records: list[dict[str, Any]]) -> str:
    """Format parsed records as a compact readable table for terminal output."""
    if not records:
        return "(no messages extracted)"

    lines = [
        f"{'TIMESTAMP':<19} | {'SENDER':<30} | MESSAGE",
        "-" * 92,
    ]
    for row in records:
        ts = row["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
        sender = row["sender"]
        msg_preview = row["message"].replace("\n", " \\n ")
        lines.append(f"{ts:<19} | {sender:<30} | {msg_preview}")
    return "\n".join(lines)


def _run_self_tests() -> list[dict[str, Any]]:
    """Run comprehensive tests covering all parser requirements."""
    # 1. Android DD/MM/YYYY 24-hour file test (with BOM, bidi marks, system events, invalid lines).
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        android_file = tmp_path / "fictional_investment_group.txt"
        android_file.write_text(_build_fictional_android_chat(), encoding="utf-8")

        records, stats = parse_chat_file(android_file, return_stats=True)

        assert len(records) == 7, f"Expected 7 messages, got {len(records)}"
        assert stats.system_notifications_ignored == 6, (
            f"Expected 6 system notifications ignored, got {stats.system_notifications_ignored}"
        )
        assert stats.invalid_lines_skipped == 3, (
            f"Expected 3 invalid lines skipped, got {stats.invalid_lines_skipped}"
        )
        assert stats.detected_dayfirst is True
        assert stats.encoding_used == "utf-8-sig"

        # Verify schema for Pandas compatibility.
        for rec in records:
            assert tuple(rec.keys()) == OUTPUT_COLUMNS
            assert isinstance(rec["timestamp"], datetime)
            assert isinstance(rec["sender"], str)
            assert isinstance(rec["message"], str)

        # Verify multiline message assembly (including preserved blank line + URL/time lines).
        assert records[0]["sender"] == "+91 ******3210"
        assert "\n\nTarget: +35% within 48 hours.\nDetails: https://example.invalid/alpha-brief" in records[0]["message"]
        assert "10:30 sharp." in records[0]["message"]

        # Verify phone masking rules.
        assert records[1]["sender"] == "Rohan Mehta"
        assert records[2]["sender"] == "VIP Admin (+1 ******0199)"
        assert records[3]["sender"] == "Priya Nair"
        assert "ORPHAN GARBAGE" not in records[2]["message"]
        assert records[4]["sender"] == "******3210"
        assert records[5]["sender"] == "+91 ******3210"
        assert records[6]["sender"] == "Desk 42"  # Short numeric label must stay intact.

        # 2. Additional common WhatsApp date/time formats.
        format_cases = [
            (
                "iOS bracketed 12-hour",
                "[15/02/2026, 9:05:12\u202fpm] \u200e+44 7700 900123: Buy now before close",
                datetime(2026, 2, 15, 21, 5, 12),
                "+44 ******0123",
            ),
            (
                "US MM/DD/YY 12-hour auto-detect",
                "02/22/26, 8:45 AM - Analyst Joe: Volume spike detected",
                datetime(2026, 2, 22, 8, 45, 0),
                "Analyst Joe",
            ),
            (
                "Android dotted a.m. format",
                "19/03/26, 7:15 a.m. - Maya: Wait for confirmation",
                datetime(2026, 3, 19, 7, 15, 0),
                "Maya",
            ),
            (
                "European dot date format",
                "25.04.26, 18:30 - Arjun: Chart looks overextended",
                datetime(2026, 4, 25, 18, 30, 0),
                "Arjun",
            ),
            (
                "ISO YYYY-MM-DD format",
                "[2026-05-06, 14:22:09] Compliance Bot: Alert logged",
                datetime(2026, 5, 6, 14, 22, 9),
                "Compliance Bot",
            ),
        ]
        for label, sample, expected_ts, expected_sender in format_cases:
            parsed = parse_chat_text(sample)
            assert len(parsed) == 1, f"{label}: expected 1 message, got {len(parsed)}"
            assert parsed[0]["timestamp"] == expected_ts, f"{label}: bad timestamp {parsed[0]['timestamp']}"
            assert parsed[0]["sender"] == expected_sender, f"{label}: bad sender {parsed[0]['sender']}"

        # 3. False-positive guard: user messages mentioning system-like words must be kept.
        tricky_user_chat = "\n".join(
            [
                "14/01/2026, 10:00 - Aarav: I added 500 shares after the breakout",
                "14/01/2026, 10:01 - Meera: Why did someone say they changed the group description?",
            ]
        )
        tricky_records = parse_chat_text(tricky_user_chat)
        assert len(tricky_records) == 2, f"Expected 2 user messages kept, got {len(tricky_records)}"

        # 4. Unmasked sender option when explicitly disabled.
        unmasked = parse_chat_text(
            "14/01/2026, 10:05 - +91 98765 43210: Raw check",
            mask_senders=False,
        )
        assert unmasked[0]["sender"] == "+91 98765 43210"

        # 5. UTF-16 and Latin-1 file decoding fallbacks.
        utf16_file = tmp_path / "utf16_chat.txt"
        utf16_file.write_text("01/06/2026, 10:00 - Kabir: Testing UTF-16 export\n", encoding="utf-16")
        utf16_records, utf16_stats = parse_chat_file(utf16_file, return_stats=True)
        assert len(utf16_records) == 1
        assert utf16_stats.encoding_used == "utf-16"

        latin1_file = tmp_path / "latin1_chat.txt"
        latin1_file.write_bytes("01/06/2026, 10:15 - René: Café meeting confirmed\n".encode("latin-1"))
        latin1_records, latin1_stats = parse_chat_file(latin1_file, return_stats=True)
        assert len(latin1_records) == 1
        assert latin1_records[0]["sender"] == "René"
        assert latin1_stats.encoding_used == "latin-1"

        # 6. Empty file handling.
        empty_file = tmp_path / "empty_chat.txt"
        empty_file.write_text("   \n\n  ", encoding="utf-8")
        assert parse_chat_file(empty_file) == []

        # 7. Error handling checks.
        non_txt = tmp_path / "notes.csv"
        non_txt.write_text("a,b\n1,2\n", encoding="utf-8")

        for exc_type, action in [
            (FileNotFoundError, lambda: parse_chat_file(tmp_path / "missing.txt")),
            (IsADirectoryError, lambda: parse_chat_file(tmp_path)),
            (ValueError, lambda: parse_chat_file(non_txt)),
            (ValueError, lambda: parse_chat_file("   ")),
            (TypeError, lambda: parse_chat_file(123)),  # type: ignore[arg-type]
        ]:
            try:
                action()
            except exc_type:
                pass
            else:
                raise AssertionError(f"Expected {exc_type.__name__} to be raised.")

        # 8. Optional pandas DataFrame bridge check (supports environments with or without pandas).
        try:
            import pandas as _pd  # noqa: F401
        except ImportError:
            try:
                to_dataframe(records)
            except ImportError:
                pass
            else:
                raise AssertionError("Expected ImportError when pandas is unavailable.")
        else:
            df = to_dataframe(records)
            assert list(df.columns) == list(OUTPUT_COLUMNS)
            assert len(df) == len(records)

        return records, stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    extracted, run_stats = _run_self_tests()
    print("ALL TESTS PASSED\n")
    print(
        f"Stats: total_lines={run_stats.total_lines}, "
        f"parsed_messages={run_stats.parsed_messages}, "
        f"multiline_continuations={run_stats.multiline_continuations}, "
        f"system_ignored={run_stats.system_notifications_ignored}, "
        f"invalid_skipped={run_stats.invalid_lines_skipped}, "
        f"dayfirst={run_stats.detected_dayfirst}, "
        f"encoding={run_stats.encoding_used}\n"
    )
    print("Extracted messages from fictional Investment Group Forensics chat:")
    print(_format_table(extracted))
