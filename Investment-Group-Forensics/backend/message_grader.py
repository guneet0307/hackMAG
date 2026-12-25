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

    reasons = []
    if promise:
        reasons.append(f"Return promise: '{promise}'")
    if urgency:
        reasons.append(f"Urgency wording: '{urgency}'")
    if proof:
        reasons.append(f"Social proof wording: '{proof}'")
    if detected_claims:
        reasons.append("Claim checker: " + ", ".join(map(str, detected_claims)))
    for label in sorted(labels):
        reasons.append(f"ML: {label} ({probabilities[label]:.0%})")
    if suspicious_link:
        reasons.append("Flagged link")
    if is_repeated:
        reasons.append("Similar to another message")

    rule_claim = bool(promise or detected_claims)
    ml_claim = "Guaranteed-return claim" in labels
    promo = bool(urgency or proof or labels - {"Guaranteed-return claim"})

    # High needs a rule or link hit plus a second kind of evidence.
    if (rule_claim and (suspicious_link or ml_claim or promo)) or (
        suspicious_link and (ml_claim or promo)
    ):
        grade = "High"
    elif rule_claim or ml_claim or promo or suspicious_link or is_repeated:
        grade = "Medium"
    else:
        grade = "Low"

    return {"grade": grade, "reasons": reasons, "ml_labels": sorted(labels),
            "is_repeated": is_repeated, "suspicious_link": suspicious_link}
