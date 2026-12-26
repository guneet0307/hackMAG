"""Suspicious Investment Claim Checker for Investment Group Forensics.

Takes parsed WhatsApp chat records (matching the output format of `chat_parser.py`:
`list[dict]` with keys `"timestamp"`, `"sender"`, and `"message"`) and uses
rule-based regular expressions and keyword matching to flag suspicious claims
such as guaranteed returns, risk-free pitches, unrealistic short-term profits,
and urgency/pressure tactics.

No external APIs or third-party packages are required. Pandas DataFrames are
also supported via duck typing (`.to_dict(orient="records")`).

Run directly (`python3 claim_checker.py`) to run the built-in tests on a
fictional Investment Group Forensics dataset and print a readable summary.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any


@dataclass(frozen=True)
class ClaimRule:
    """A single rule-based detector for suspicious investment language."""

    category: str
    weight: int
    reason: str
    patterns: tuple[re.Pattern[str], ...]


def _compile_patterns(*raw_patterns: str) -> tuple[re.Pattern[str], ...]:
    """Compile case-insensitive regular expressions for a rule."""
    return tuple(re.compile(pattern, re.IGNORECASE) for pattern in raw_patterns)


# ---------------------------------------------------------------------------
# Rule definitions (keyword and regex matching — no external APIs)
# ---------------------------------------------------------------------------

CLAIM_RULES: tuple[ClaimRule, ...] = (
    ClaimRule(
        category="guaranteed_returns",
        weight=3,
        reason="Promises guaranteed or assured investment returns, which regulated markets cannot guarantee.",
        patterns=_compile_patterns(
    r"\bguaranteed?\s+(?:(?:\+?\d+(?:\.\d+)?\s*%|\w+)\s+){0,2}(?:return|profit|payout|income|gain|roi)s?\b",
    r"\b(?:we\s+)?guarantee\s+(?:(?:\+?\d+(?:\.\d+)?\s*%|\w+)\s+){0,3}(?:return|profit|payout|income|gain|roi)s?\b",
    r"\bassured\s+(?:(?:\+?\d+(?:\.\d+)?\s*%|\w+)\s+){0,2}(?:return|profit|payout|income|gain|roi)s?\b",
    r"\b(?:returns?|profits?|payouts?|income|gains?)\s+(?:is|are)\s+(?:fully\s+|100\s*%\s*)?(?:guaranteed|assured)\b",
    r"\b100\s*%\s*(?:guaranteed?|assured|sure\s*shot)\b",        ),
    ),
    ClaimRule(
        category="risk_free_investment",
        weight=3,
        reason="Claims an investment is risk-free or has zero risk, hiding real market downside.",
        patterns=_compile_patterns(
            r"\brisk[\s-]?free\b",
            r"\bzero[\s-]?risk\b",
            r"\bno[\s-]?risk\b",
            r"\b100\s*%\s*safe\s+(?:investment|return|profit|trading|capital)\b",
            r"\bzero\s+chance\s+of\s+loss\b",
            r"\bcapital\s+(?:is\s+)?100\s*%\s*(?:safe|protected|guaranteed?)\b",
        ),
    ),
    ClaimRule(
        category="double_your_money",
        weight=3,
        reason="Promises to multiply or double money rapidly, a common hallmark of investment scams.",
        patterns=_compile_patterns(
            r"\bdouble\s+(?:your|the)\s+(?:money|investment|capital|deposit|funds|portfolio)\b",
            r"\btriple\s+(?:your|the)\s+(?:money|investment|capital|deposit|funds|portfolio)\b",
            r"\b(?:money|investment|profit|capital|deposit)s?\s+(?:will\s+)?doubl(?:e|ed)\b",
            r"\b(?:2|3|4|5|10)x\s+(?:your\s+)?(?:money|return|investment|capital|profit)s?\b",
            r"\bmake\s+(?:2|3|4|5|10)x\b",
        ),
    ),
    ClaimRule(
        category="fixed_periodic_profit",
        weight=2,
        reason="Promises fixed or assured daily/weekly/monthly profits regardless of market conditions.",
        patterns=_compile_patterns(
            r"\bfixed\s+(?:daily|weekly|monthly)\s+(?:return|profit|payout|income|gain|interest)s?\b",
            r"\b(?:guaranteed?|assured)\s+(?:daily|weekly|monthly)\s+(?:return|profit|payout|income|gain)s?\b",
            r"\bsteady\s+\d+(?:\.\d+)?\s*%\s*(?:every\s+|per\s+)?(?:day|daily|week|weekly|month|monthly)\b",
            r"\b(?:return|profit|payout|income)s?\s+(?:every|each)\s+(?:day|week|month)\s+guaranteed?\b",
        ),
    ),
    ClaimRule(
        category="unrealistic_profit_percentage",
        weight=2,
        reason="Quotes unusually high profit/return percentage claims.",
        patterns=_compile_patterns(
            r"\+?\b(?:[3-9]\d|\d{3,})(?:\.\d+)?\s*%\s*(?:profit|return|roi|gain|payout|yield|upside)s?\b",
            r"\b(?:earn|get|make|target|profit|return|roi|gain|payout|yield)s?\s*(?:of\s+|up\s+to\s+|at\s+least\s+|[:\-]\s*)?\+?(?:[3-9]\d|\d{3,})(?:\.\d+)?\s*%",
        ),
    ),
    ClaimRule(
        category="urgency_tactic",
        weight=1,
        reason="Uses urgency or scarcity language to pressure members into acting quickly without verification.",
        patterns=_compile_patterns(
            r"\blimited\s+(?:seats?|spots?|slots?|offer|time)\b",
            r"\bonly\s+\d+\s+(?:seats?|spots?|slots?)\s+(?:left|remaining)\b",
            r"\b(?:seats?|spots?|slots?)\s+(?:are\s+)?filling\s+fast\b",
            r"\bact\s+(?:now|fast|immediately|before)\b",
            r"\boffer\s+(?:expires|ends|closes)\s+(?:today|tonight|soon|now)\b",
            r"\b(?:expires?|ends?|closes?)\s+(?:today|tonight)\b",
            r"\blast\s+(?:chance|call)(?:\s+to\s+(?:invest|join|book|enter|register))?\b",
            r"\bfinal\s+call\b",
            r"\bhurry\s*(?:up|now)?\b",
            r"\bdo\s*not\s+miss\b|\bdon't\s+miss\b",
            r"\bjoin\s+(?:now|immediately)\b",
            r"\bnow\s+or\s+never\b",
        ),
    ),
)

# Regex helpers for detecting high returns promised within unrealistic short timeframes.
_PERCENT_RE = re.compile(r"\+?\b(?P<pct>\d+(?:\.\d+)?)\s*%")
_RETURN_CONTEXT_RE = re.compile(
    r"\b(?:profit|return|roi|gain|payout|yield|earn|make|target|bonus|upside|double|triple|multiply)\w*\b",
    re.IGNORECASE,
)
_TIMEFRAME_PATTERNS: tuple[tuple[str, re.Pattern[str], float], ...] = (
    # (tier_name, regex, minimum percentage considered unrealistic for this timeframe)
    (
        "ultra_short",
        re.compile(
            r"\b(?:overnight|same\s+day|today|tonight|within\s+(?:an?\s+)?hour|"
            r"(?:in|within)\s+(?:[1-9]|[1-6]\d|7[0-2])\s*(?:hr|hrs|hour|hours)|"
            r"(?:in|within)\s+[1-3]\s*(?:day|days)|daily|per\s+day|every\s+day)\b",
            re.IGNORECASE,
        ),
        10.0,
    ),
    (
        "short",
        re.compile(
            r"\b(?:(?:in|within)\s+(?:[4-9]|1[0-4])\s*(?:day|days)|"
            r"(?:in|within)\s+(?:a|1|2)\s*(?:week|weeks)|weekly|per\s+week|every\s+week)\b",
            re.IGNORECASE,
        ),
        15.0,
    ),
    (
        "monthly",
        re.compile(
            r"\b(?:(?:in|within)\s+(?:1[5-9]|2\d|3[01])\s*(?:day|days)|"
            r"(?:in|within)\s+(?:a|1)\s*month|monthly|per\s+month|every\s+month)\b",
            re.IGNORECASE,
        ),
        25.0,
    ),
)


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
        if "message" not in record:
            raise ValueError(
                f"Message at index {index} is missing the required 'message' key."
            )

    return records


def _detect_unrealistic_return_timeframe(text: str) -> tuple[bool, list[str], str | None]:
    """Check if a message promises a high percentage return in a short time period.

    Returns ``(is_flagged, matched_phrases, reason_text)``.
    Requires investment/return context so harmless phrases like "20% discount today"
    are not falsely flagged.
    """
    if not _RETURN_CONTEXT_RE.search(text):
        return False, [], None

    percent_matches = list(_PERCENT_RE.finditer(text))
    if not percent_matches:
        return False, [], None

    # Find the highest percentage mentioned in the message.
    best_pct_match = max(percent_matches, key=lambda m: float(m.group("pct")))
    pct_value = float(best_pct_match.group("pct"))

    # Choose the timeframe closest to the percentage, rather than always
    # preferring the shortest regex tier. This distinguishes "30% weekly
    # returns" from "30% returns today" and avoids "today" winning merely
    # because it belongs to an earlier ordering tier.
    candidates: list[tuple[int, str, float, str]] = []
    for tier, time_pattern, min_pct in _TIMEFRAME_PATTERNS:
        for time_match in time_pattern.finditer(text):
            distance = abs(time_match.start() - best_pct_match.start())
            candidates.append((distance, tier, min_pct, time_match.group(0).strip()))

    if candidates:
        _distance, tier, min_pct, time_phrase = min(
            candidates,
            key=lambda candidate: (candidate[0], 0 if candidate[1] == "ultra_short" else 1),
        )
        if pct_value >= min_pct:
            pct_phrase = best_pct_match.group(0).strip()
            if tier == "ultra_short":
                timeframe_description = "an ultra-short timeframe"
            elif tier == "short":
                timeframe_description = "a short or weekly timeframe"
            else:
                timeframe_description = "a monthly timeframe"
            reason = (
                f"Promises an unusually high return ({pct_phrase}) over "
                f"{timeframe_description} ('{time_phrase}')."
            )
            return True, [pct_phrase, time_phrase], reason

    return False, [], None


def _calculate_risk_level(risk_score: int) -> str:
    """Map numeric risk score to a human-friendly label: Low, Medium, or High."""
    if risk_score >= 3:
        return "High"
    if risk_score == 2:
        return "Medium"
    return "Low"
_WARNING_RE = re.compile(
    r"\b(?:(?:never|don['’]?t|do not)\s+(?:trust|believe|fall for)|beware of)\s+"
    r"(?:(?:any|anyone|these|those|the|a|an|who|of|promis\w+)\s+){0,4}"
    r"(?:guaranteed|assured|risk[\s-]?free|zero[\s-]?risk)"
    r"(?:\s+(?:returns?|profits?|schemes?|tips?|offers?))?",
    re.IGNORECASE,
)

_QUESTION_RE = re.compile(
    r"^\s*(?:is|are|am|do|does|did|can|could|would|will|should|has|have|"
    r"what|which|who|why|how)\b",
    re.IGNORECASE,
)
_SKEPTICISM_RE = re.compile(
    r"\b(?:scam|legit|legitimate|verify|verified|verify this|really|true|"
    r"truth|skeptic|suspicious|beware|warning|fake|questionable)\b",
    re.IGNORECASE,
)
_NEGATION_RE = re.compile(
    r"\b(?:not|never|no)\s+(?:a\s+)?(?:risk[\s-]?free|guaranteed?|assured|safe)"
    r"|(?:isn['’]?t|aren['’]?t|doesn['’]?t|won['’]?t)\s+(?:risk[\s-]?free|guaranteed?|assured|safe)",
    re.IGNORECASE,
)
_QUOTED_CLAIM_RE = re.compile(r"[\"'“‘].+[\"'”’]")
_QUOTED_ATTRIBUTION_RE = re.compile(
    r"\b(?:claims?|claimed|says?|said|reported|rumor|rumour|alleged|allegedly|"
    r"according\s+to|he|she|they|someone)\b",
    re.IGNORECASE,
)

def _is_context_excluded(text: str) -> bool:
    """Return whether text is question/warning/negation context rather than a promotion."""
    if _NEGATION_RE.search(text) or _WARNING_RE.search(text):
        return True
    if _SKEPTICISM_RE.search(text):
        return True

    stripped = text.strip()
    if "?" in stripped and (_QUESTION_RE.search(stripped) or stripped.endswith("?")):
        return True
    if _QUOTED_CLAIM_RE.search(text) and (
        _QUOTED_ATTRIBUTION_RE.search(text)
        or _SKEPTICISM_RE.search(text)
    ):
        return True
    return False

def analyze_message(record: dict[str, Any]) -> dict[str, Any] | None:
    """Inspect a single parsed chat message and return findings if suspicious.

    Returns `None` for normal/clean messages or blank text.
    """
    raw_message = record.get("message")
    if not isinstance(raw_message, str):
        return None

    text = _WARNING_RE.sub(" ", raw_message).strip()
    if not text:
        return None
    if _is_context_excluded(text):
        return None

    detected_claims: list[str] = []
    reasons: list[str] = []
    matched_phrases: list[str] = []
    risk_score = 0

    # Step 1: Run all keyword and regex rules without stopping at the first match.
    for rule in CLAIM_RULES:
        rule_hits: list[str] = []
        for pattern in rule.patterns:
            for match in pattern.finditer(text):
                phrase = match.group(0).strip()
                if phrase and phrase not in rule_hits:
                    rule_hits.append(phrase)

        if rule_hits:
            detected_claims.append(rule.category)
            reasons.append(rule.reason)
            risk_score += rule.weight
            for phrase in rule_hits:
                if phrase not in matched_phrases:
                    matched_phrases.append(phrase)

    # Step 2: Check for high returns paired with unrealistic short timeframes.
    timeframe_hit, timeframe_phrases, timeframe_reason = _detect_unrealistic_return_timeframe(text)
    if timeframe_hit and timeframe_reason is not None:
        detected_claims.append("unrealistic_return_timeframe")
        reasons.append(timeframe_reason)
        risk_score += 3
        for phrase in timeframe_phrases:
            if phrase not in matched_phrases:
                matched_phrases.append(phrase)

    # If nothing suspicious was found, do not flag this message.
    if not detected_claims:
        return None

    # Step 3: Add a small combo bonus when urgency is paired with return promises.
    has_urgency = "urgency_tactic" in detected_claims
    has_return_claim = any(claim != "urgency_tactic" for claim in detected_claims)
    if has_urgency and has_return_claim:
        risk_score += 1

    return {
        "timestamp": record.get("timestamp"),
        "sender": record.get("sender", "Unknown"),
        "message": raw_message,
        "detected_claims": detected_claims,
        "reasons": reasons,
        "matched_phrases": matched_phrases,
        "risk_level": _calculate_risk_level(risk_score),
        "risk_score": risk_score,
        "indicator_count": len(detected_claims),
    }


def check_claims(messages: Any) -> list[dict[str, Any]]:
    """Scan parsed chat messages and return all flagged suspicious messages.

    Args:
        messages: Parsed chat records from `chat_parser.py` (list of dicts with
            `"timestamp"`, `"sender"`, and `"message"`), or a Pandas DataFrame.

    Returns:
        A list of flagged message dicts sorted by `risk_score` descending
        (highest risk first). Returns `[]` safely for empty inputs or when no
        suspicious claims are found.

    Note:
        Rule-based regex matching is designed for fast analyst triage and may
        occasionally flag someone quoting a suspicious phrase skeptically.
        Always review the original message context.
    """
    records = _normalize_records(messages)
    if not records:
        return []

    flagged: list[dict[str, Any]] = []
    for record in records:
        finding = analyze_message(record)
        if finding is not None:
            flagged.append(finding)

    # Sort highest risk first; break ties chronologically when timestamps exist.
    flagged.sort(
        key=lambda item: (
            -item["risk_score"],
            item["timestamp"] if isinstance(item["timestamp"], datetime) else datetime.max,
        )
    )
    return flagged


# ---------------------------------------------------------------------------
# Fictional Test Data & Automated Tests
# ---------------------------------------------------------------------------

def _build_fictional_messages() -> list[dict[str, Any]]:
    """Create fictional Investment Group Forensics messages matching `chat_parser.py`."""
    return [
        # Normal messages (should NOT be flagged)
        {
            "timestamp": datetime(2026, 1, 14, 9, 0, 0),
            "sender": "Rohan Mehta",
            "message": "Good morning! I will double-check the company's quarterly filings today.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 4, 0),
            "sender": "Priya Nair",
            "message": "My bank FD gives around 7% annual return. Slow, but regulated.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 7, 0),
            "sender": "Ananya Iyer",
            "message": "There is a 20% discount today at the bookstore near my office.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 9, 0),
            "sender": "******9901",
            "message": "   ",  # Blank message should be ignored safely.
        },

        # Standalone urgency tactic -> Low risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 12, 0),
            "sender": "+91 ******4455",
            "message": "Limited seats for our evening webinar. Offer expires today — act now!",
        },

        # Fixed periodic profit -> Medium risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 15, 0),
            "sender": "+91 ******7788",
            "message": "Join our pool for fixed monthly profits sent straight to your account.",
        },

        # Standalone high profit percentage (no timeframe) -> Medium risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 18, 0),
            "sender": "+91 ******5566",
            "message": "Members achieved 50% profit on our last swing trade.",
        },

        # Guaranteed returns -> High risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 22, 0),
            "sender": "+91 ******3210",
            "message": "We offer guaranteed returns with zero loss strategy for every member.",
        },

        # Risk-free investment -> High risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 26, 0),
            "sender": "VIP Admin (+1 ******0199)",
            "message": "This is a 100% risk-free investment with capital 100% protected.",
        },

        # Double your money + unrealistic timeframe -> High risk
        {
            "timestamp": datetime(2026, 1, 14, 9, 30, 0),
            "sender": "+91 ******3210",
            "message": "Double your money in 7 days! Earn 100% profit overnight.",
        },

        # Multiple indicators combined -> Very High risk score
        {
            "timestamp": datetime(2026, 1, 14, 9, 35, 0),
            "sender": "+91 ******3210",
            "message": (
                "Guaranteed 35% profit in 48 hours! Fixed weekly payouts and risk-free investment. "
                "Limited seats — last chance to invest, act now!"
            ),
        },
    ]


def _format_summary(flagged: list[dict[str, Any]], total_messages: int) -> str:
    """Format flagged claims into a clean, readable terminal summary."""
    risk_counts = Counter(item["risk_level"] for item in flagged)
    lines = [
        f"Summary: scanned={total_messages}, flagged={len(flagged)}, "
        f"High={risk_counts['High']}, Medium={risk_counts['Medium']}, Low={risk_counts['Low']}",
        "",
    ]

    if not flagged:
        lines.append("(no suspicious claims detected)")
        return "\n".join(lines)

    for idx, item in enumerate(flagged, start=1):
        ts = (
            item["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            if isinstance(item["timestamp"], datetime)
            else str(item["timestamp"])
        )
        categories = ", ".join(item["detected_claims"])
        phrases = ", ".join(repr(p) for p in item["matched_phrases"])
        lines.append(
            f"[{idx}] Risk: {item['risk_level']} (score={item['risk_score']}, "
            f"indicators={item['indicator_count']})\n"
            f"    Time     : {ts}\n"
            f"    Sender   : {item['sender']}\n"
            f"    Message  : {item['message']}\n"
            f"    Claims   : {categories}\n"
            f"    Matches  : {phrases}\n"
            f"    Reason(s): {' | '.join(item['reasons'])}"
        )
    return "\n".join(lines[:2]) + "\n" + "\n\n".join(lines[2:])


def _run_tests() -> tuple[list[dict[str, Any]], int]:
    """Run automated unit and integration tests for claim detection."""
    messages = _build_fictional_messages()
    flagged = check_claims(messages)

    # 1. Exactly 7 suspicious messages should be flagged; all 3 normal + 1 blank skipped.
    assert len(flagged) == 7, f"Expected 7 flagged messages, got {len(flagged)}"

    flagged_texts = {item["message"] for item in flagged}
    assert "Good morning! I will double-check the company's quarterly filings today." not in flagged_texts
    assert "My bank FD gives around 7% annual return. Slow, but regulated." not in flagged_texts
    assert "There is a 20% discount today at the bookstore near my office." not in flagged_texts

    # 2. Verify required output fields on every flagged record.
    required_keys = {
        "timestamp",
        "sender",
        "message",
        "detected_claims",
        "reasons",
        "matched_phrases",
        "risk_level",
        "risk_score",
        "indicator_count",
    }
    for item in flagged:
        assert required_keys.issubset(item.keys())
        assert item["risk_level"] in {"Low", "Medium", "High"}
        assert len(item["detected_claims"]) == item["indicator_count"] >= 1
        assert len(item["reasons"]) == item["indicator_count"]

    # 3. Verify descending risk score order and multi-indicator detection at top.
    scores = [item["risk_score"] for item in flagged]
    assert scores == sorted(scores, reverse=True)

    top = flagged[0]
    assert top["risk_level"] == "High"
    assert top["indicator_count"] >= 5
    for expected_claim in (
        "guaranteed_returns",
        "risk_free_investment",
        "fixed_periodic_profit",
        "unrealistic_profit_percentage",
        "unrealistic_return_timeframe",
        "urgency_tactic",
    ):
        assert expected_claim in top["detected_claims"], f"Missing {expected_claim} in {top['detected_claims']}"

    # 4. Verify risk-level separation: Low (urgency only) and Medium (fixed/percent only).
    by_sender = {item["sender"]: item for item in flagged if item["sender"] in {
        "+91 ******4455", "+91 ******7788", "+91 ******5566"
    }}
    assert by_sender["+91 ******4455"]["risk_level"] == "Low"
    assert by_sender["+91 ******4455"]["detected_claims"] == ["urgency_tactic"]

    assert by_sender["+91 ******7788"]["risk_level"] == "Medium"
    assert by_sender["+91 ******7788"]["detected_claims"] == ["fixed_periodic_profit"]

    assert by_sender["+91 ******5566"]["risk_level"] == "Medium"
    assert by_sender["+91 ******5566"]["detected_claims"] == ["unrealistic_profit_percentage"]

    # 5. Verify double-your-money and unrealistic timeframe detection.
    double_msg = next(item for item in flagged if "Double your money" in item["message"])
    assert "double_your_money" in double_msg["detected_claims"]
    assert "unrealistic_return_timeframe" in double_msg["detected_claims"]
    assert double_msg["risk_level"] == "High"

    # 6. Handle empty and small datasets safely.
    assert check_claims([]) == []
    assert check_claims([messages[0]]) == []
    assert len(check_claims([messages[7]])) == 1
    assert check_claims([{"timestamp": None, "sender": "A", "message": None}]) == []
    assert check_claims([{"timestamp": None, "sender": "A", "message": ""}]) == []

    # 7. Input validation checks.
    for exc_type, action in [
        (TypeError, lambda: check_claims("not a list")),
        (ValueError, lambda: check_claims([{"sender": "A"}])),  # Missing 'message'
        (ValueError, lambda: check_claims(["raw string"])),
    ]:
        try:
            action()
        except exc_type:
            pass
        else:
            raise AssertionError(f"Expected {exc_type.__name__} to be raised.")

    # 8. Duck-typed DataFrame support (without requiring pandas).
    class _FakeDataFrame:
        def to_dict(self, orient: str = "records") -> list[dict[str, Any]]:
            assert orient == "records"
            return [messages[7]]

    assert len(check_claims(_FakeDataFrame())) == 1

    # 9. Direct integration test with chat_parser.py output format.
    from chat_parser import parse_chat_text

    sample_export = "\n".join(
        [
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted.",
            "14/01/2026, 09:10 - +91 98765 43210: Risk-free investment! Earn 40% in 3 days. Hurry, only 2 spots left!",
            "14/01/2026, 09:12 - Kavya: Thanks, I prefer checking SEBI disclosures first.",
        ]
    )
    parsed = parse_chat_text(sample_export)
    integrated = check_claims(parsed)
    assert len(integrated) == 1
    assert integrated[0]["sender"] == "+91 ******3210"
    assert integrated[0]["risk_level"] == "High"
    assert "risk_free_investment" in integrated[0]["detected_claims"]
    assert "unrealistic_return_timeframe" in integrated[0]["detected_claims"]
    assert "urgency_tactic" in integrated[0]["detected_claims"]

    return flagged, len(messages)


if __name__ == "__main__":
    results, total = _run_tests()
    print("ALL TESTS PASSED\n")
    print(_format_summary(results, total))
