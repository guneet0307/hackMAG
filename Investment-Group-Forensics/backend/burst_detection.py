"""Message Burst & Sender Flood Detector for Investment Group Forensics.

Takes parsed WhatsApp chat records (matching the output format of `chat_parser.py`:
`list[dict]` with keys `"timestamp"`, `"sender"`, and `"message"`) and looks for
two suspicious activity patterns:

1. **Burst Windows**: Sudden spikes where total messages inside a fixed time
   window (default: 5 minutes) exceed `window_threshold` (default: 5 messages).
   This often happens during coordinated "pump" hype waves.
2. **Sender Floods (Burst Senders)**: Individual accounts that send more than
   `sender_threshold` (default: 3 messages) inside a single time window.
   This flags spammers or dominant promoters pushing urgency.

Note: Fixed clock-aligned windows (e.g., 09:00–09:05, 09:05–09:10) are used so
results are easy to read and reproduce. Zero external dependencies are required,
and Pandas DataFrames are also supported via duck typing.

Run directly (`python3 burst_detection.py`) to run the built-in tests on a
fictional Investment Group Forensics dataset and display the detected bursts.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

# Default settings for burst detection.
DEFAULT_WINDOW_MINUTES = 5
DEFAULT_WINDOW_THRESHOLD = 5  # Flag window when message_count > 5 (i.e., 6+).
DEFAULT_SENDER_THRESHOLD = 3  # Flag sender when sender's count > 3 (i.e., 4+).

# Reference epoch used to bucket timestamps into fixed-length windows cleanly.
_EPOCH_NAIVE = datetime(1970, 1, 1)
_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _normalize_records(messages: Any) -> list[dict[str, Any]]:
    """Accept a list of chat dicts (or a Pandas DataFrame) as a list of dicts.

    Matches the output of `chat_parser.parse_chat_file()` /
    `chat_parser.parse_chat_text()`:
        {"timestamp": datetime, "sender": str, "message": str}
    """
    # Support Pandas DataFrames without requiring pandas to be installed.
    if hasattr(messages, "to_dict") and callable(messages.to_dict):
        records = messages.to_dict(orient="records")
    elif isinstance(messages, list):
        records = messages
    elif isinstance(messages, tuple):
        records = list(messages)
    else:
        raise TypeError(
            "messages must be a list of dicts (from chat_parser.py) or a Pandas DataFrame, "
            f"got {type(messages).__name__}."
        )

    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(
                f"Message at index {index} must be a dict, got {type(record).__name__}."
            )
        if "timestamp" not in record:
            raise ValueError(
                f"Message at index {index} is missing the required 'timestamp' key."
            )

    return records


def _parse_timestamp_value(value: Any) -> datetime | None:
    """Convert a timestamp field into a `datetime`, or return `None` if invalid."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            # Handle ISO strings like "2026-01-14 09:05:00" or "2026-01-14T09:05:00Z".
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            return datetime.fromisoformat(text)
        except ValueError:
            return None
    return None


def _floor_to_window(timestamp: datetime, window_minutes: int) -> datetime:
    """Round a timestamp down to the start of its fixed time window.

    Example (window_minutes=5):
        2026-01-14 09:17:42 -> 2026-01-14 09:15:00
        2026-01-14 09:20:00 -> 2026-01-14 09:20:00
    """
    window_seconds = window_minutes * 60

    # Use UTC epoch for timezone-aware timestamps and naive epoch for naive ones.
    if timestamp.tzinfo is not None:
        anchor = _EPOCH_UTC
        ts_aligned = timestamp.astimezone(timezone.utc)
        elapsed_seconds = (ts_aligned - anchor).total_seconds()
        bucket_start_seconds = (int(elapsed_seconds) // window_seconds) * window_seconds
        floored_utc = anchor + timedelta(seconds=bucket_start_seconds)
        return floored_utc.astimezone(timestamp.tzinfo)

    elapsed_seconds = (timestamp - _EPOCH_NAIVE).total_seconds()
    bucket_start_seconds = (int(elapsed_seconds) // window_seconds) * window_seconds
    return _EPOCH_NAIVE + timedelta(seconds=bucket_start_seconds)


def _validate_positive_int(name: str, value: Any) -> int:
    """Ensure a configuration value is an integer >= 1 (and not a bool)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1, got {value!r}.")
    return value


def _validate_non_negative_int(name: str, value: Any) -> int:
    """Ensure a threshold value is an integer >= 0 (and not a bool)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be an integer >= 0, got {value!r}.")
    return value


def _empty_result(
    window_minutes: int,
    window_threshold: int,
    sender_threshold: int,
) -> dict[str, Any]:
    """Return a consistent empty result structure for empty/invalid inputs."""
    return {
        "window_minutes": window_minutes,
        "window_threshold": window_threshold,
        "sender_threshold": sender_threshold,
        "total_messages": 0,
        "total_windows": 0,
        "average_messages_per_window": 0.0,
        "windows": [],
        "burst_windows": [],
        "burst_senders": [],
    }


def detect_bursts(
    messages: Any,
    window_minutes: int = DEFAULT_WINDOW_MINUTES,
    window_threshold: int = DEFAULT_WINDOW_THRESHOLD,
    sender_threshold: int = DEFAULT_SENDER_THRESHOLD,
) -> dict[str, Any]:
    """Group chat messages into time windows and flag activity bursts.

    Args:
        messages: Parsed chat records from `chat_parser.py` (list of dicts with
            `"timestamp"`, `"sender"`, and `"message"`), or a Pandas DataFrame.
        window_minutes: Size of each time window in minutes (default: 5).
        window_threshold: Flag a window when its total message count is strictly
            greater than this value (default: 5, meaning 6+ messages).
        sender_threshold: Flag a sender inside a window when their message count
            is strictly greater than this value (default: 3, meaning 4+ messages).

    Returns:
        A dictionary containing summary metrics and Pandas-compatible lists:
        - `window_minutes`, `window_threshold`, `sender_threshold`
        - `total_messages`, `total_windows`, `average_messages_per_window`
        - `windows`: Metrics for every active window, in chronological order.
        - `burst_windows`: Subset of `windows` where `message_count > window_threshold`.
        - `burst_senders`: Per-window records for senders exceeding `sender_threshold`.
    """
    window_minutes = _validate_positive_int("window_minutes", window_minutes)
    window_threshold = _validate_non_negative_int("window_threshold", window_threshold)
    sender_threshold = _validate_non_negative_int("sender_threshold", sender_threshold)

    raw_records = _normalize_records(messages)
    if not raw_records:
        return _empty_result(window_minutes, window_threshold, sender_threshold)

    # Step 1: Clean and validate timestamps, skipping any unparseable entries safely.
    valid_events: list[tuple[datetime, str]] = []
    seen_aware = False
    seen_naive = False

    for record in raw_records:
        ts = _parse_timestamp_value(record.get("timestamp"))
        if ts is None:
            continue

        if ts.tzinfo is not None:
            seen_aware = True
        else:
            seen_naive = True

        sender = str(record.get("sender") or "Unknown").strip() or "Unknown"
        valid_events.append((ts, sender))

    if not valid_events:
        return _empty_result(window_minutes, window_threshold, sender_threshold)

    if seen_aware and seen_naive:
        raise ValueError(
            "Cannot mix timezone-aware and timezone-naive timestamps in the same chat."
        )

    # Sort events chronologically so window analysis works even if input was unsorted.
    valid_events.sort(key=lambda item: item[0])

    
    # Step 2: Start each window at a message instead of a fixed clock time.
    window_delta = timedelta(minutes=window_minutes)
    buckets = defaultdict(list)
    total = len(valid_events)

    def start_of(i):
        return valid_events[i][0].replace(second=0, microsecond=0)

    def end_of(i):
        j = i
        while j < total and valid_events[j][0] < start_of(i) + window_delta:
            j += 1
        return j

    i = 0
    while i < total:
        j = end_of(i)
        # If starting at the next message catches more, leave this one alone.
        if i + 1 < total and end_of(i + 1) - (i + 1) > j - i:
            j = i + 1
        buckets[start_of(i)].extend(valid_events[i:j])
        i = j

    windows: list[dict[str, Any]] = []
    burst_windows: list[dict[str, Any]] = []
    burst_senders: list[dict[str, Any]] = []

    # Step 3: Calculate counts and check burst thresholds for each window.
    for window_start in sorted(buckets.keys()):
        events = buckets[window_start]
        window_end = window_start + window_delta
        message_count = len(events)

        # Count how many messages each sender posted inside this window.
        sender_counter = Counter(sender for _, sender in events)
        # Order sender counts from most active to least active (alphabetical tie-break).
        ordered_sender_counts = dict(
            sorted(sender_counter.items(), key=lambda item: (-item[1], item[0]))
        )
        unique_senders = len(ordered_sender_counts)

        # Because ordered_sender_counts is sorted descending, the first item is the top sender.
        top_sender, top_sender_count = next(iter(ordered_sender_counts.items()))

        # Identify senders who sent unusually many messages in this window.
        flagged_senders_in_window: list[str] = []
        sender_times: dict[str, list[datetime]] = defaultdict(list)
        for ts, sender in events:
            sender_times[sender].append(ts)

        for sender, count in ordered_sender_counts.items():
            if count > sender_threshold:
                flagged_senders_in_window.append(sender)
                times = sender_times[sender]
                burst_senders.append(
                    {
                        "window_start": window_start,
                        "window_end": window_end,
                        "sender": sender,
                        "message_count": count,
                        "window_total_messages": message_count,
                        "share_of_window": round(count / message_count, 4),
                        "first_message_time": min(times),
                        "last_message_time": max(times),
                    }
                )

        is_burst = message_count > window_threshold
        window_summary = {
            "window_start": window_start,
            "window_end": window_end,
            "message_count": message_count,
            "unique_senders": unique_senders,
            "is_burst": is_burst,
            "sender_counts": ordered_sender_counts,
            "top_sender": top_sender,
            "top_sender_count": top_sender_count,
            "flagged_senders": flagged_senders_in_window,
        }

        windows.append(window_summary)
        if is_burst:
            burst_windows.append(window_summary)

    total_messages = len(valid_events)
    total_windows = len(windows)
    avg_messages = round(total_messages / total_windows, 2) if total_windows > 0 else 0.0

    return {
        "window_minutes": window_minutes,
        "window_threshold": window_threshold,
        "sender_threshold": sender_threshold,
        "total_messages": total_messages,
        "total_windows": total_windows,
        "average_messages_per_window": avg_messages,
        "windows": windows,
        "burst_windows": burst_windows,
        "burst_senders": burst_senders,
    }


# ---------------------------------------------------------------------------
# Fictional Test Data & Self-Test Suite
# ---------------------------------------------------------------------------

def _build_fictional_messages() -> list[dict[str, Any]]:
    """Create fictional parsed chat messages matching `chat_parser.py`'s output.

    Includes four distinct scenarios:
    - 09:00–09:05: Quiet baseline (2 messages, 2 senders).
    - 09:15–09:20: Coordinated burst (7 messages, 5 senders -> burst window only).
    - 09:40–09:45: Single-sender flood + burst (6 messages, 5 from one sender).
    - 10:00–10:05: Sender flood below window threshold (4 messages, all from one sender).
    """
    return [
        # Baseline quiet window (09:00–09:05)
        {"timestamp": datetime(2026, 1, 14, 9, 1, 0), "sender": "Rohan Mehta", "message": "Good morning everyone."},
        {"timestamp": datetime(2026, 1, 14, 9, 3, 0), "sender": "Priya Nair", "message": "Any updates on Q3 results?"},

        # Coordinated multi-sender hype burst (09:15–09:20) — 7 messages, 5 unique senders
        # Intentionally placed slightly out of order to verify chronological sorting.
        {"timestamp": datetime(2026, 1, 14, 9, 17, 10), "sender": "+91 ******4455", "message": "Just bought 500 shares!"},
        {"timestamp": datetime(2026, 1, 14, 9, 15, 5), "sender": "+91 ******3210", "message": "ALERT: Breakout starting right now!"},
        {"timestamp": datetime(2026, 1, 14, 9, 15, 45), "sender": "+91 ******7788", "message": "Loading up immediately!"},
        {"timestamp": datetime(2026, 1, 14, 9, 16, 20), "sender": "VIP Admin (+1 ******0199)", "message": "Target hit by lunch, do not miss!"},
        {"timestamp": datetime(2026, 1, 14, 9, 18, 0), "sender": "+91 ******3210", "message": "Volume is exploding, buy before circuit!"},
        {"timestamp": datetime(2026, 1, 14, 9, 18, 30), "sender": "******9901", "message": "In with 1L, thank you sir!"},
        {"timestamp": datetime(2026, 1, 14, 9, 19, 15), "sender": "+91 ******7788", "message": "Best group ever!!"},

        # Single-sender flooding + window burst (09:40–09:45) — 6 messages, 5 from +91 ******3210
        {"timestamp": datetime(2026, 1, 14, 9, 40, 10), "sender": "+91 ******3210", "message": "LAST CALL: VIP seats closing in 5 min"},
        {"timestamp": datetime(2026, 1, 14, 9, 40, 40), "sender": "+91 ******3210", "message": "DM now to lock guaranteed profits"},
        {"timestamp": datetime(2026, 1, 14, 9, 41, 15), "sender": "Priya Nair", "message": "Is there any official registration number?"},
        {"timestamp": datetime(2026, 1, 14, 9, 41, 50), "sender": "+91 ******3210", "message": "Only 2 spots left!"},
        {"timestamp": datetime(2026, 1, 14, 9, 42, 20), "sender": "+91 ******3210", "message": "Transfer token amount now!"},
        {"timestamp": datetime(2026, 1, 14, 9, 43, 0), "sender": "+91 ******3210", "message": "Closing registrations at 09:45 sharp!"},

        # Sender flood WITHOUT triggering window burst (10:00–10:05) — 4 messages, 1 sender
        {"timestamp": datetime(2026, 1, 14, 10, 0, 10), "sender": "+91 ******7788", "message": "Anyone else transferring?"},
        {"timestamp": datetime(2026, 1, 14, 10, 1, 0), "sender": "+91 ******7788", "message": "I doubled my deposit last week"},
        {"timestamp": datetime(2026, 1, 14, 10, 2, 15), "sender": "+91 ******7788", "message": "Hurry before the link expires"},
        {"timestamp": datetime(2026, 1, 14, 10, 3, 45), "sender": "+91 ******7788", "message": "DM me if you need the UPI link"},
    ]


def _format_report(result: dict[str, Any]) -> str:
    """Format burst detection results as a readable terminal report."""
    lines = [
        f"Summary: total_messages={result['total_messages']}, "
        f"total_windows={result['total_windows']}, "
        f"avg_per_window={result['average_messages_per_window']}, "
        f"window={result['window_minutes']}m (>{result['window_threshold']}), "
        f"sender_limit=>{result['sender_threshold']}",
        "",
        "BURST WINDOWS:",
    ]

    if not result["burst_windows"]:
        lines.append("  (none)")
    else:
        for win in result["burst_windows"]:
            start = win["window_start"].strftime("%Y-%m-%d %H:%M")
            end = win["window_end"].strftime("%H:%M")
            lines.append(
                f"  - {start}–{end} | messages={win['message_count']} | "
                f"unique_senders={win['unique_senders']} | "
                f"top_sender={win['top_sender']} ({win['top_sender_count']}) | "
                f"senders={win['sender_counts']}"
            )

    lines.append("")
    lines.append("FLAGGED BURST SENDERS:")
    if not result["burst_senders"]:
        lines.append("  (none)")
    else:
        for entry in result["burst_senders"]:
            start = entry["window_start"].strftime("%Y-%m-%d %H:%M")
            end = entry["window_end"].strftime("%H:%M")
            first_ts = entry["first_message_time"].strftime("%H:%M:%S")
            last_ts = entry["last_message_time"].strftime("%H:%M:%S")
            pct = entry["share_of_window"] * 100
            lines.append(
                f"  - {start}–{end} | {entry['sender']} | "
                f"count={entry['message_count']}/{entry['window_total_messages']} ({pct:.1f}%) | "
                f"span={first_ts}–{last_ts}"
            )

    return "\n".join(lines)


def _run_tests() -> dict[str, Any]:
    """Run unit and integration tests for burst detection."""
    messages = _build_fictional_messages()

    # 1. Default settings: 5-min window, window_threshold=5, sender_threshold=3.
    result = detect_bursts(messages)
    assert result["total_messages"] == 19
    assert result["total_windows"] == 4
    assert len(result["burst_windows"]) == 2
    assert len(result["burst_senders"]) == 2

    # First burst window (09:15–09:20): coordinated hype wave (7 msgs, 5 senders).
    w1 = result["burst_windows"][0]
    assert w1["window_start"] == datetime(2026, 1, 14, 9, 15, 0)
    assert w1["window_end"] == datetime(2026, 1, 14, 9, 20, 0)
    assert w1["message_count"] == 7
    assert w1["unique_senders"] == 5
    assert w1["is_burst"] is True
    assert w1["flagged_senders"] == []

    # Second burst window (09:40–09:45): single-sender flood (6 msgs, 2 senders).
    w2 = result["burst_windows"][1]
    assert w2["window_start"] == datetime(2026, 1, 14, 9, 40, 0)
    assert w2["message_count"] == 6
    assert w2["unique_senders"] == 2
    assert w2["top_sender"] == "+91 ******3210"
    assert w2["top_sender_count"] == 5
    assert w2["flagged_senders"] == ["+91 ******3210"]

    # Check flagged burst sender details (both 09:40–09:45 and 10:00–10:05).
    s1, s2 = result["burst_senders"]
    assert s1["sender"] == "+91 ******3210"
    assert s1["message_count"] == 5
    assert s1["window_total_messages"] == 6
    assert s1["share_of_window"] == round(5 / 6, 4)
    assert s2["sender"] == "+91 ******7788"
    assert s2["message_count"] == 4
    assert s2["window_total_messages"] == 4
    assert s2["share_of_window"] == 1.0

    # 2. Custom window size & thresholds (10-min window, higher threshold).
    wider = detect_bursts(messages, window_minutes=10, window_threshold=6, sender_threshold=4)
    assert len(wider["burst_windows"]) == 1  # Only 09:10–09:20 has 7 messages (> 6).
    assert len(wider["burst_senders"]) == 1  # Only +91 ******3210 sent 5 messages (> 4).

    # 3. Empty and small datasets should return safely without crashing.
    empty = detect_bursts([])
    assert empty["total_messages"] == 0
    assert empty["burst_windows"] == []
    assert empty["burst_senders"] == []

    single = detect_bursts([messages[0]])
    assert single["total_messages"] == 1
    assert single["total_windows"] == 1
    assert single["burst_windows"] == []
    assert single["burst_senders"] == []

    # Invalid/missing timestamp values are skipped safely.
    bad_ts = detect_bursts(
        [
            {"timestamp": None, "sender": "A", "message": "No time"},
            {"timestamp": "not-a-date", "sender": "B", "message": "Bad time"},
            {"timestamp": "2026-01-14T11:02:00", "sender": "C", "message": "ISO string works"},
        ]
    )
    assert bad_ts["total_messages"] == 1
    assert bad_ts["windows"][0]["window_start"] == datetime(2026, 1, 14, 11, 2, 0)

    # 4. Parameter and schema validation checks.
    for action in [
        lambda: detect_bursts(messages, window_minutes=0),
        lambda: detect_bursts(messages, window_minutes=True),  # type: ignore[arg-type]
        lambda: detect_bursts(messages, window_threshold=-1),
        lambda: detect_bursts(messages, sender_threshold=-2),
        lambda: detect_bursts([{"sender": "A", "message": "missing timestamp"}]),
    ]:
        try:
            action()
        except ValueError:
            pass
        else:
            raise AssertionError("Expected ValueError for invalid input.")

    # 5. Duck-typed DataFrame support (without requiring pandas).
    class _FakeDataFrame:
        def to_dict(self, orient: str = "records") -> list[dict[str, Any]]:
            assert orient == "records"
            return messages[:2]

    df_result = detect_bursts(_FakeDataFrame())
    assert df_result["total_messages"] == 2
    assert df_result["total_windows"] == 1

    # 6. Direct integration test with chat_parser.py output format.
    from chat_parser import parse_chat_text

    sample_export = "\n".join(
        [
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted.",
            "14/01/2026, 09:15 - +91 98765 43210: Buy ABC now!",
            "14/01/2026, 09:15 - +91 98765 43210: Target +50%!",
            "14/01/2026, 09:16 - +91 98765 43210: Hurry up!",
            "14/01/2026, 09:16 - +91 98765 43210: Seats filling fast!",
            "14/01/2026, 09:17 - +91 91234 56789: Bought 200 shares!",
            "14/01/2026, 09:18 - Priya Nair: Please verify filings first.",
        ]
    )
    parsed = parse_chat_text(sample_export)
    integrated = detect_bursts(parsed, window_minutes=5, window_threshold=5, sender_threshold=3)
    assert len(integrated["burst_windows"]) == 1
    assert integrated["burst_windows"][0]["message_count"] == 6
    assert integrated["burst_windows"][0]["unique_senders"] == 3
    assert len(integrated["burst_senders"]) == 1
    assert integrated["burst_senders"][0]["sender"] == "+91 ******3210"
    assert integrated["burst_senders"][0]["message_count"] == 4

    return result


if __name__ == "__main__":
    report = _run_tests()
    print("ALL TESTS PASSED\n")
    print(_format_report(report))
