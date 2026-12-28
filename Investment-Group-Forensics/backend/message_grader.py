"""Explainable per-message grading. Does not change the group risk score."""

import re
from typing import Any

# Starting patterns (English + Hinglish). Add to these as you find misses.
RETURN_PROMISE = (
    r"\bguaranteed?\b|\b(pakka|fixed|assured)\s+(profit|returns?|income)\b"
    r"|\d+\s*(%|percent)\s*(daily|weekly|monthly)"
)
URGENCY = r"\b(last chance|hurry|limited (slots?|seats?)|today only|join (now|today)|act now|aaj hi|jaldi|entry band)\b"
SOCIAL_PROOF = r"\b\d+\+?\s+(members|people|log)\b.*\b(profit|earn|kama)|\bsabko\b.*\bpayout\b"

# Separate message-level indicator patterns. These do not affect group risk
# scoring weights; they only make the explainable per-message grade more precise.
WITHDRAWAL_RESTRICTION = (
    r"\b(withdraw(?:al)?s?\s+(?:locked|restricted|blocked|disabled)|"
    r"cannot\s+withdraw|can't\s+withdraw|no\s+withdrawals?\s+(?:until|before)|"
    r"release\s+(?:fee|charge)|unlock\s+(?:fee|deposit))\b"
)
IMPERSONATION = (
    r"\b(?:we\s+are|i\s+am)\s+(?:the\s+)?(?:official|verified|regulator|sebi|admin)\b|"
    r"\b(?:official|verified)\s+(?:support|account|advisor|representative|admin)\b"
)
PAYMENT_REQUEST = (
    r"\b(?:send|pay|deposit|transfer|upi|paytm|gpay)\b.{0,50}"
    r"\b(?:upi|paytm|gpay|account|fee|payment|₹|rs\.?|inr)\b"
)

SEVERITY_THRESHOLDS = {
    "low": 24,
    "medium": 49,
    "high": 84,
    "critical": 85,
}


def _find(pattern: str, text: str) -> str:
    """Return the first non-negated match, or an empty string."""
    text = text.lower()
    for m in re.finditer(pattern, text):
        negated = (re.search(r"\b(no|not|never)\s+$", text[:m.start()])
                   or re.match(r"\s*(nahi|nahin)\b", text[m.end():]))
        if not negated:
            return m.group()
    return ""


def grade_message(
    text: str,
    probabilities: dict[str, float],
    is_repeated: bool,
    detected_claims: list[str],
    suspicious_link: bool,
) -> dict[str, Any]:
    labels = {l for l, p in probabilities.items()
              if p >= 0.5 and l != "Normal conversation"}

    promise = _find(RETURN_PROMISE, text)
    urgency = _find(URGENCY, text)
    proof = _find(SOCIAL_PROOF, text)
    withdrawal = _find(WITHDRAWAL_RESTRICTION, text)
    impersonation = _find(IMPERSONATION, text)
    payment_request = _find(PAYMENT_REQUEST, text)

    reasons = []
    risk_points = 0
    if promise:
        reasons.append(f"Return promise: '{promise}'")
        risk_points += 25
    if urgency:
        reasons.append(f"Urgency wording: '{urgency}'")
        risk_points += 15
    if proof:
        reasons.append(f"Social proof wording: '{proof}'")
        risk_points += 15
    if withdrawal:
        reasons.append(f"Withdrawal restriction: '{withdrawal}'")
        risk_points += 25
    if impersonation:
        reasons.append(f"Impersonation/official-identity claim: '{impersonation}'")
        risk_points += 20
    if payment_request:
        reasons.append(f"Payment request: '{payment_request}'")
        risk_points += 15
    if detected_claims:
        reasons.append("Claim checker: " + ", ".join(map(str, detected_claims)))
        severe_claims = {
            "guaranteed_returns",
            "unrealistic_profit_percentage",
            "unrealistic_return_timeframe",
            "double_your_money",
        }
        risk_points += 25 if any(claim in severe_claims for claim in detected_claims) else 10
    for label in sorted(labels):
        reasons.append(f"ML: {label} ({probabilities[label]:.0%})")
        risk_points += 8
    if suspicious_link:
        reasons.append("Flagged link")
        risk_points += 25
    if is_repeated:
        reasons.append("Similar to another message")
        risk_points += 15

    # Critical requires a substantial evidence combination, not a weak keyword.
    # The one-keyword guard prevents a single urgency or claim phrase from
    # reaching Critical even if future point tuning changes.
    risk_points = min(100, risk_points)
    if risk_points >= SEVERITY_THRESHOLDS["critical"] and len(reasons) >= 3:
        grade = "Critical"
    elif risk_points >= 50:
        grade = "High"
    elif risk_points >= 25:
        grade = "Medium"
    else:
        grade = "Low"

    return {
        "grade": grade,
        "risk_score": risk_points,
        "severity_thresholds": {"Low": "0-24", "Medium": "25-49", "High": "50-84", "Critical": "85-100 (3+ evidence reasons)"},
        "reasons": reasons,
        "ml_labels": sorted(labels),
        "is_repeated": is_repeated,
        "suspicious_link": suspicious_link,
    }
