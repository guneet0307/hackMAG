"""Overall Risk Scoring & Investigation Report for Investment Group Forensics.

Combines findings from the existing project modules:
- `chat_parser.py`          -> `parse_chat_text` / `parse_chat_file`
- `similarity.py`           -> `find_similar_messages`
- `burst_detection.py`      -> `detect_bursts`
- `claim_checker.py`        -> `check_claims`
- `link_checker.py`         -> `check_links`

Produces a configurable, deduplicated numerical risk score (default 0–100),
an overall risk level (`Low`, `Medium`, or `High`), category-by-category
evidence, ranked suspicious senders, and a readable investigation report.

IMPORTANT:
The risk score produced by this module is an indicator to prioritize further
human investigation. It is NOT proof of fraud, illegal activity, or wrongdoing.

Run directly (`python3 risk_scoring.py`) to run automated tests on a fictional
Investment Group Forensics chat export and print the final investigation report.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import re
from typing import Any

# Default scoring weights and category caps (sum of *_max = 100 points).
DEFAULT_WEIGHTS: dict[str, float] = {
    # Category 1: Repeated / near-identical promotional messages
    "similarity_max": 25.0,
    "exact_duplicate_msg": 8.0,
    "near_duplicate_msg": 5.0,
    # Category 2: Suspicious message activity bursts
    "bursts_max": 20.0,
    "burst_window": 8.0,
    "burst_sender_standalone": 6.0,
    "burst_sender_in_window": 4.0,
    # Category 3: Guaranteed returns and unrealistic investment claims
    "claims_max": 30.0,
    "claim_high": 12.0,
    "claim_medium": 7.0,
    "claim_low": 3.0,
    # Category 4: Suspicious URLs and repeated link sharing
    "links_max": 25.0,
    "link_high": 12.0,
    "link_medium": 6.0,
    "link_low": 2.0,
    "repeated_link_bonus": 5.0,
}

# Default overall risk-level cutoffs on the 0–100 scale.
DEFAULT_THRESHOLDS: dict[str, float] = {
    "medium": 25.0,
    "high": 60.0,
}

RISK_DISCLAIMER = (
    "DISCLAIMER: This risk score is an automated indicator for further investigation "
    "and analyst review only — it is NOT proof of fraud or wrongdoing."
)

# Used to deduplicate identical claim texts ignoring casing/extra spacing/punctuation.
_NORM_TEXT_RE = re.compile(r"[a-z0-9]+")

# Ordering helper so we always keep the highest severity seen for a deduplicated item.
_RISK_RANK: dict[str, int] = {"Low": 1, "Medium": 2, "High": 3}


def _normalize_text_key(text: Any) -> str:
    """Create a lowercase alphanumeric key for deduplicating repeated message text."""
    if not isinstance(text, str):
        return ""
    return " ".join(_NORM_TEXT_RE.findall(text.lower()))


def _normalize_messages(parsed_messages: Any) -> list[dict[str, Any]]:
    """Accept parsed chat records (list of dicts) or a Pandas DataFrame safely."""
    if parsed_messages is None:
        return []
    if hasattr(parsed_messages, "to_dict") and callable(parsed_messages.to_dict):
        return parsed_messages.to_dict(orient="records")
    if isinstance(parsed_messages, list):
        return parsed_messages
    if isinstance(parsed_messages, tuple):
        return list(parsed_messages)
    raise TypeError(
        "parsed_messages must be a list of dicts (from chat_parser.py), a DataFrame, or None, "
        f"got {type(parsed_messages).__name__}."
    )


def _merge_and_validate_weights(custom_weights: dict[str, float] | None) -> dict[str, float]:
    """Merge user-supplied weight overrides with defaults and validate values."""
    weights = dict(DEFAULT_WEIGHTS)
    if custom_weights is not None:
        if not isinstance(custom_weights, dict):
            raise TypeError("weights must be a dict or None.")
        for key, value in custom_weights.items():
            if key not in DEFAULT_WEIGHTS:
                raise ValueError(f"Unknown weight key: {key!r}.")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Weight {key!r} must be a non-negative number, got {value!r}.")
            weights[key] = float(value)
    return weights


def _merge_and_validate_thresholds(
    custom_thresholds: dict[str, float] | None,
) -> dict[str, float]:
    """Merge user-supplied risk thresholds with defaults and validate ordering."""
    thresholds = dict(DEFAULT_THRESHOLDS)
    if custom_thresholds is not None:
        if not isinstance(custom_thresholds, dict):
            raise TypeError("thresholds must be a dict or None.")
        for key, value in custom_thresholds.items():
            if key not in DEFAULT_THRESHOLDS:
                raise ValueError(f"Unknown threshold key: {key!r}.")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"Threshold {key!r} must be a non-negative number, got {value!r}.")
            thresholds[key] = float(value)

    if thresholds["medium"] > thresholds["high"]:
        raise ValueError(
            f"'medium' threshold ({thresholds['medium']}) must be <= "
            f"'high' threshold ({thresholds['high']})."
        )
    return thresholds


def _classify_risk_level(score: float, thresholds: dict[str, float]) -> str:
    """Map an overall numerical score to Low, Medium, or High."""
    if score >= thresholds["high"]:
        return "High"
    if score >= thresholds["medium"]:
        return "Medium"
    return "Low"


def _ensure_sender_entry(sender_map: dict[str, dict[str, Any]], sender: str) -> dict[str, Any]:
    """Fetch or initialize a sender aggregation record."""
    clean_sender = (sender or "Unknown").strip() or "Unknown"
    if clean_sender not in sender_map:
        sender_map[clean_sender] = {
            "sender": clean_sender,
            "score": 0.0,
            "categories": set(),
            "duplicate_messages": set(),     # Unique message indices/keys in similarity matches
            "burst_windows_flagged": 0,      # Windows where this sender flooded
            "unique_claims": {},             # norm_text -> highest risk level
            "unique_suspicious_links": {},   # norm_url -> highest risk level
            "reasons": [],
        }
    return sender_map[clean_sender]


# ---------------------------------------------------------------------------
# Per-category scoring with deduplication
# ---------------------------------------------------------------------------

def _score_similarity(
    similarity_results: list[dict[str, Any]] | None,
    weights: dict[str, float],
    sender_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Score output from `similarity.find_similar_messages()`.

    Avoids pairwise inflation: if 3 identical messages produce 3 pairs
    (0,1), (0,2), and (1,2), we count only the 2 repeated copies beyond the
    first message instead of charging for all 3 pairs.
    """
    max_score = weights["similarity_max"]
    if similarity_results is None:
        return {
            "status": "not_provided",
            "score": 0.0,
            "max_score": max_score,
            "summary": "Similarity results were not provided.",
            "evidence": {
                "pair_count": 0,
                "exact_pairs": 0,
                "near_duplicate_pairs": 0,
                "unique_messages_involved": 0,
                "pairs": [],
            },
        }

    exact_pairs = 0
    near_pairs = 0
    # Track unique messages seen in exact vs near-duplicate groups.
    exact_groups: dict[str, set[int]] = defaultdict(set)
    near_msg_indices: set[int] = set()
    all_involved_indices: set[int] = set()

    for pair in similarity_results:
        match_type = pair.get("match_type", "near_duplicate")
        idx_1 = pair.get("index_1")
        idx_2 = pair.get("index_2")
        sender_1 = str(pair.get("sender_1", "Unknown"))
        sender_2 = str(pair.get("sender_2", "Unknown"))

        if idx_1 is not None:
            all_involved_indices.add(idx_1)
        if idx_2 is not None:
            all_involved_indices.add(idx_2)

        if match_type == "exact":
            exact_pairs += 1
            key = _normalize_text_key(pair.get("message_1", "")) or f"pair_{idx_1}_{idx_2}"
            if idx_1 is not None:
                exact_groups[key].add(idx_1)
            if idx_2 is not None:
                exact_groups[key].add(idx_2)
        else:
            near_pairs += 1
            if idx_1 is not None:
                near_msg_indices.add(idx_1)
            if idx_2 is not None:
                near_msg_indices.add(idx_2)

        # Record each involved message once per sender (using index if present).
        for sender, idx, fallback_msg in (
            (sender_1, idx_1, pair.get("message_1", "")),
            (sender_2, idx_2, pair.get("message_2", "")),
        ):
            entry = _ensure_sender_entry(sender_map, sender)
            entry["categories"].add("similarity")
            unique_ref = idx if idx is not None else _normalize_text_key(fallback_msg)
            entry["duplicate_messages"].add(unique_ref)

    # Extra exact copies = total messages in each exact-duplicate cluster minus 1 original.
    exact_msg_indices: set[int] = set()
    extra_exact_copies = 0
    for group_indices in exact_groups.values():
        exact_msg_indices.update(group_indices)
        if len(group_indices) > 1:
            extra_exact_copies += len(group_indices) - 1

    # Exclude messages already counted inside exact-duplicate clusters so they aren't charged twice.
    unique_near_only = near_msg_indices - exact_msg_indices

    raw_score = (
        extra_exact_copies * weights["exact_duplicate_msg"]
        + len(unique_near_only) * weights["near_duplicate_msg"]
    )
    score = round(min(max_score, raw_score), 2)

    if similarity_results:
        summary = (
            f"Found {len(similarity_results)} similar pair(s) involving "
            f"{len(all_involved_indices)} unique message(s) "
            f"({extra_exact_copies} extra exact copy/copies, "
            f"{len(unique_near_only)} additional near-duplicate message(s))."
        )
    else:
        summary = "No repeated or near-identical promotional messages detected."

    return {
        "status": "analyzed",
        "score": score,
        "max_score": max_score,
        "raw_score_before_cap": round(raw_score, 2),
        "summary": summary,
        "evidence": {
            "pair_count": len(similarity_results),
            "exact_pairs": exact_pairs,
            "near_duplicate_pairs": near_pairs,
            "unique_messages_involved": len(all_involved_indices),
            "extra_exact_copies_scored": extra_exact_copies,
            "unique_near_messages_scored": len(unique_near_only),
            "pairs": similarity_results,
        },
    }


def _score_bursts(
    burst_results: dict[str, Any] | None,
    weights: dict[str, float],
    sender_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Score output from `burst_detection.detect_bursts()`.

    Avoids double-charging a sender flood that already triggered a burst window
    by using a smaller bonus (`burst_sender_in_window`) than a standalone sender
    flood (`burst_sender_standalone`).
    """
    max_score = weights["bursts_max"]
    if burst_results is None:
        return {
            "status": "not_provided",
            "score": 0.0,
            "max_score": max_score,
            "summary": "Burst detection results were not provided.",
            "evidence": {
                "burst_window_count": 0,
                "burst_sender_count": 0,
                "burst_windows": [],
                "burst_senders": [],
            },
        }

    burst_windows = burst_results.get("burst_windows", []) or []
    burst_senders = burst_results.get("burst_senders", []) or []

    # Remember which window start times were already counted as burst windows.
    burst_window_starts = {win.get("window_start") for win in burst_windows}

    raw_score = len(burst_windows) * weights["burst_window"]

    for entry in burst_senders:
        win_start = entry.get("window_start")
        sender = str(entry.get("sender", "Unknown"))
        if win_start in burst_window_starts:
            raw_score += weights["burst_sender_in_window"]
        else:
            raw_score += weights["burst_sender_standalone"]

        sender_entry = _ensure_sender_entry(sender_map, sender)
        sender_entry["categories"].add("bursts")
        sender_entry["burst_windows_flagged"] += 1

    score = round(min(max_score, raw_score), 2)

    if burst_windows or burst_senders:
        summary = (
            f"Detected {len(burst_windows)} burst window(s) and "
            f"{len(burst_senders)} sender-flood event(s)."
        )
    else:
        summary = "No unusual message activity bursts detected."

    return {
        "status": "analyzed",
        "score": score,
        "max_score": max_score,
        "raw_score_before_cap": round(raw_score, 2),
        "summary": summary,
        "evidence": {
            "burst_window_count": len(burst_windows),
            "burst_sender_count": len(burst_senders),
            "window_minutes": burst_results.get("window_minutes"),
            "average_messages_per_window": burst_results.get("average_messages_per_window"),
            "burst_windows": burst_windows,
            "burst_senders": burst_senders,
        },
    }


def _score_claims(
    claim_results: list[dict[str, Any]] | None,
    weights: dict[str, float],
    sender_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Score output from `claim_checker.check_claims()`.

    Deduplicates identical normalized claim texts so a copy-pasted scam pitch
    is scored once under claims (its repetition is already handled by similarity).
    """
    max_score = weights["claims_max"]
    if claim_results is None:
        return {
            "status": "not_provided",
            "score": 0.0,
            "max_score": max_score,
            "summary": "Claim checker results were not provided.",
            "evidence": {
                "flagged_message_count": 0,
                "unique_claims_scored": 0,
                "duplicates_deduplicated": 0,
                "claims_by_risk": {"High": 0, "Medium": 0, "Low": 0},
                "flagged_messages": [],
            },
        }

    # Map normalized message text -> highest risk level seen across duplicates.
    unique_claim_risk: dict[str, str] = {}
    duplicates_deduplicated = 0
    unique_categories: set[str] = set()

    for item in claim_results:
        level = str(item.get("risk_level", "Low"))
        if level not in _RISK_RANK:
            level = "Low"

        text_key = _normalize_text_key(item.get("message", ""))
        if not text_key:
            continue

        for category in item.get("detected_claims", []) or []:
            unique_categories.add(category)

        if text_key in unique_claim_risk:
            duplicates_deduplicated += 1
            if _RISK_RANK[level] > _RISK_RANK[unique_claim_risk[text_key]]:
                unique_claim_risk[text_key] = level
        else:
            unique_claim_risk[text_key] = level

        sender_entry = _ensure_sender_entry(sender_map, str(item.get("sender", "Unknown")))
        sender_entry["categories"].add("claims")
        prev_level = sender_entry["unique_claims"].get(text_key)
        if prev_level is None or _RISK_RANK[level] > _RISK_RANK[prev_level]:
            sender_entry["unique_claims"][text_key] = level

    claims_by_risk = {"High": 0, "Medium": 0, "Low": 0}
    raw_score = 0.0
    for level in unique_claim_risk.values():
        claims_by_risk[level] += 1
        if level == "High":
            raw_score += weights["claim_high"]
        elif level == "Medium":
            raw_score += weights["claim_medium"]
        else:
            raw_score += weights["claim_low"]

    score = round(min(max_score, raw_score), 2)

    if claim_results:
        summary = (
            f"Flagged {len(claim_results)} message(s) ({len(unique_claim_risk)} unique claim text(s): "
            f"{claims_by_risk['High']} High, {claims_by_risk['Medium']} Medium, "
            f"{claims_by_risk['Low']} Low; {duplicates_deduplicated} duplicate(s) deduplicated)."
        )
    else:
        summary = "No suspicious investment claims or urgency tactics detected."

    return {
        "status": "analyzed",
        "score": score,
        "max_score": max_score,
        "raw_score_before_cap": round(raw_score, 2),
        "summary": summary,
        "evidence": {
            "flagged_message_count": len(claim_results),
            "unique_claims_scored": len(unique_claim_risk),
            "duplicates_deduplicated": duplicates_deduplicated,
            "unique_claim_categories": sorted(unique_categories),
            "claims_by_risk": claims_by_risk,
            "flagged_messages": claim_results,
        },
    }


def _score_links(
    link_results: dict[str, Any] | None,
    weights: dict[str, float],
    sender_map: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Score output from `link_checker.check_links()`.

    Scores each unique normalized suspicious URL once (highest risk seen) and
    applies `repeated_link_bonus` once per link shared across multiple senders.
    """
    max_score = weights["links_max"]
    if link_results is None:
        return {
            "status": "not_provided",
            "score": 0.0,
            "max_score": max_score,
            "summary": "Link checker results were not provided.",
            "evidence": {
                "total_links_found": 0,
                "suspicious_link_occurrences": 0,
                "unique_suspicious_urls": 0,
                "repeated_link_count": 0,
                "repeated_domain_count": 0,
                "suspicious_links": [],
                "repeated_links": [],
                "repeated_domains": [],
            },
        }

    suspicious_links = link_results.get("suspicious_links", []) or []
    repeated_links = link_results.get("repeated_links", []) or []
    repeated_domains = link_results.get("repeated_domains", []) or []

    unique_url_risk: dict[str, str] = {}
    duplicates_deduplicated = 0

    for item in suspicious_links:
        norm_url = str(item.get("normalized_url") or item.get("original_url") or "").lower().strip()
        if not norm_url:
            continue

        level = str(item.get("risk_level", "Low"))
        if level not in _RISK_RANK:
            level = "Low"

        if norm_url in unique_url_risk:
            duplicates_deduplicated += 1
            if _RISK_RANK[level] > _RISK_RANK[unique_url_risk[norm_url]]:
                unique_url_risk[norm_url] = level
        else:
            unique_url_risk[norm_url] = level

        sender_entry = _ensure_sender_entry(sender_map, str(item.get("sender", "Unknown")))
        sender_entry["categories"].add("links")
        prev_level = sender_entry["unique_suspicious_links"].get(norm_url)
        if prev_level is None or _RISK_RANK[level] > _RISK_RANK[prev_level]:
            sender_entry["unique_suspicious_links"][norm_url] = level

    links_by_risk = {"High": 0, "Medium": 0, "Low": 0}
    raw_score = 0.0
    for level in unique_url_risk.values():
        links_by_risk[level] += 1
        if level == "High":
            raw_score += weights["link_high"]
        elif level == "Medium":
            raw_score += weights["link_medium"]
        else:
            raw_score += weights["link_low"]

    # Bonus for each unique URL coordinated across 2+ distinct senders.
    raw_score += len(repeated_links) * weights["repeated_link_bonus"]
    score = round(min(max_score, raw_score), 2)

    if suspicious_links or repeated_links:
        summary = (
            f"Found {len(suspicious_links)} suspicious link occurrence(s) "
            f"({len(unique_url_risk)} unique URL(s): {links_by_risk['High']} High, "
            f"{links_by_risk['Medium']} Medium, {links_by_risk['Low']} Low), "
            f"{len(repeated_links)} link(s) shared by multiple senders, and "
            f"{len(repeated_domains)} repeated domain(s)."
        )
    else:
        summary = "No suspicious URLs or coordinated link sharing detected."

    return {
        "status": "analyzed",
        "score": score,
        "max_score": max_score,
        "raw_score_before_cap": round(raw_score, 2),
        "summary": summary,
        "evidence": {
            "total_links_found": link_results.get("total_links_found", 0),
            "suspicious_link_occurrences": len(suspicious_links),
            "unique_suspicious_urls": len(unique_url_risk),
            "duplicates_deduplicated": duplicates_deduplicated,
            "links_by_risk": links_by_risk,
            "repeated_link_count": len(repeated_links),
            "repeated_domain_count": len(repeated_domains),
            "suspicious_links": suspicious_links,
            "repeated_links": repeated_links,
            "repeated_domains": repeated_domains,
        },
    }


def _rank_suspicious_senders(
    sender_map: dict[str, dict[str, Any]],
    weights: dict[str, float],
) -> list[dict[str, Any]]:
    """Compute a deduplicated risk score for each sender across all categories."""
    ranked: list[dict[str, Any]] = []

    for sender, info in sender_map.items():
        dup_count = len(info["duplicate_messages"])
        burst_count = info["burst_windows_flagged"]

        claim_score = 0.0
        for level in info["unique_claims"].values():
            if level == "High":
                claim_score += weights["claim_high"]
            elif level == "Medium":
                claim_score += weights["claim_medium"]
            else:
                claim_score += weights["claim_low"]

        link_score = 0.0
        for level in info["unique_suspicious_links"].values():
            if level == "High":
                link_score += weights["link_high"]
            elif level == "Medium":
                link_score += weights["link_medium"]
            else:
                link_score += weights["link_low"]

        # Weight each sender's deduplicated contributions fairly.
        sender_score = (
            dup_count * weights["near_duplicate_msg"]
            + burst_count * weights["burst_sender_standalone"]
            + claim_score
            + link_score
        )

        reasons: list[str] = []
        if dup_count:
            reasons.append(f"involved in {dup_count} repeated/near-identical message(s)")
        if burst_count:
            reasons.append(f"flagged for flooding in {burst_count} time window(s)")
        if info["unique_claims"]:
            reasons.append(f"posted {len(info['unique_claims'])} unique suspicious claim message(s)")
        if info["unique_suspicious_links"]:
            reasons.append(f"shared {len(info['unique_suspicious_links'])} unique suspicious URL(s)")

        if sender_score <= 0:
            continue

        ranked.append(
            {
                "sender": sender,
                "sender_score": round(sender_score, 2),
                "categories_triggered": sorted(info["categories"]),
                "evidence_counts": {
                    "duplicate_messages": dup_count,
                    "burst_windows_flagged": burst_count,
                    "unique_claims": len(info["unique_claims"]),
                    "unique_suspicious_links": len(info["unique_suspicious_links"]),
                },
                "summary": "; ".join(reasons).capitalize() + ".",
            }
        )

    ranked.sort(key=lambda item: (-item["sender_score"], item["sender"]))
    return ranked


def _build_explanation(
    overall_score: float,
    max_possible_score: float,
    risk_level: str,
    categories: dict[str, dict[str, Any]],
    missing_categories: list[str],
    top_senders: list[dict[str, Any]],
) -> str:
    """Create a plain-English explanation of why the chat received its risk level."""
    active_reasons: list[str] = []
    for name, data in categories.items():
        if data["status"] == "analyzed" and data["score"] > 0:
            active_reasons.append(f"{name} ({data['score']}/{data['max_score']} pts)")

    if not active_reasons:
        explanation = (
            f"Overall risk is {risk_level} ({overall_score:.1f}/{max_possible_score:.1f}). "
            "No suspicious evidence was triggered across the available modules."
        )
    else:
        explanation = (
            f"Overall risk is {risk_level} ({overall_score:.1f}/{max_possible_score:.1f}), "
            f"driven by: {', '.join(active_reasons)}."
        )

    if top_senders:
        leader = top_senders[0]
        explanation += (
            f" Highest-risk sender by combined evidence: {leader['sender']} "
            f"(sender score {leader['sender_score']:.1f})."
        )

    if missing_categories:
        explanation += (
            f" Note: missing module results for {', '.join(missing_categories)} "
            "(treated as 0 points)."
        )

    return explanation


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def assess_risk(
    parsed_messages: Any = None,
    similarity_results: list[dict[str, Any]] | None = None,
    burst_results: dict[str, Any] | None = None,
    claim_results: list[dict[str, Any]] | None = None,
    link_results: dict[str, Any] | None = None,
    *,
    weights: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Combine outputs from the detection modules into an overall risk assessment.

    Missing module results may be passed as `None` and are safely recorded with
    status `"not_provided"` and 0 points.
    """
    resolved_weights = _merge_and_validate_weights(weights)
    resolved_thresholds = _merge_and_validate_thresholds(thresholds)
    messages = _normalize_messages(parsed_messages)

    sender_map: dict[str, dict[str, Any]] = {}

    categories = {
        "similarity": _score_similarity(similarity_results, resolved_weights, sender_map),
        "bursts": _score_bursts(burst_results, resolved_weights, sender_map),
        "claims": _score_claims(claim_results, resolved_weights, sender_map),
        "links": _score_links(link_results, resolved_weights, sender_map),
    }

    missing_categories = [
        name for name, data in categories.items() if data["status"] == "not_provided"
    ]

    max_possible_score = round(
        resolved_weights["similarity_max"]
        + resolved_weights["bursts_max"]
        + resolved_weights["claims_max"]
        + resolved_weights["links_max"],
        2,
    )
    overall_score = round(sum(data["score"] for data in categories.values()), 2)
    risk_level = _classify_risk_level(overall_score, resolved_thresholds)
    top_senders = _rank_suspicious_senders(sender_map, resolved_weights)

    explanation = _build_explanation(
        overall_score,
        max_possible_score,
        risk_level,
        categories,
        missing_categories,
        top_senders,
    )

    return {
        "overall_score": overall_score,
        "max_possible_score": max_possible_score,
        "risk_level": risk_level,
        "total_messages": len(messages),
        "explanation": explanation,
        "disclaimer": RISK_DISCLAIMER,
        "categories": categories,
        "missing_categories": missing_categories,
        "top_suspicious_senders": top_senders,
        "weights_used": resolved_weights,
        "thresholds_used": resolved_thresholds,
    }


def run_full_assessment(
    parsed_messages: Any,
    *,
    similarity_threshold: float = 0.75,
    window_minutes: int = 5,
    window_threshold: int = 5,
    sender_threshold: int = 3,
    repeated_domain_min_count: int = 2,
    weights: dict[str, float] | None = None,
    thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run all four detector modules on parsed chat messages and score overall risk."""
    from burst_detection import detect_bursts
    from claim_checker import check_claims
    from link_checker import check_links
    from similarity_detector import find_similar_messages

    messages = _normalize_messages(parsed_messages)

    similarity_results = find_similar_messages(
    messages, threshold=similarity_threshold, min_words=5
)
    burst_results = detect_bursts(
        messages,
        window_minutes=window_minutes,
        window_threshold=window_threshold,
        sender_threshold=sender_threshold,
    )
    claim_results = check_claims(messages)
    link_results = check_links(messages, repeated_domain_min_count=repeated_domain_min_count)

    return assess_risk(
        parsed_messages=messages,
        similarity_results=similarity_results,
        burst_results=burst_results,
        claim_results=claim_results,
        link_results=link_results,
        weights=weights,
        thresholds=thresholds,
    )


def format_report(report: dict[str, Any]) -> str:
    """Format the risk assessment dictionary into a readable investigation report."""
    lines = [
        "=" * 76,
        "INVESTMENT GROUP FORENSICS — FINAL RISK ASSESSMENT REPORT",
        "=" * 76,
        f"Overall Risk Level : {report['risk_level'].upper()}",
        f"Overall Risk Score : {report['overall_score']:.1f} / {report['max_possible_score']:.1f}",
        f"Messages Analyzed  : {report['total_messages']}",
        f"Explanation        : {report['explanation']}",
        "",
        "EVIDENCE BY CATEGORY:",
        "-" * 76,
    ]

    category_labels = {
        "similarity": "Repeated / Near-Identical Messages",
        "bursts": "Message Activity Bursts",
        "claims": "Suspicious Claims & Urgency",
        "links": "Suspicious URLs & Shared Links",
    }

    for key, label in category_labels.items():
        cat = report["categories"][key]
        status_tag = "" if cat["status"] == "analyzed" else " [NOT PROVIDED]"
        lines.append(
            f"  * {label}{status_tag}: {cat['score']:.1f} / {cat['max_score']:.1f} pts"
        )
        lines.append(f"    {cat['summary']}")

    lines.extend(["", "MOST SUSPICIOUS SENDERS (COMBINED EVIDENCE):", "-" * 76])
    if not report["top_suspicious_senders"]:
        lines.append("  (none flagged)")
    else:
        for idx, sender in enumerate(report["top_suspicious_senders"], start=1):
            lines.append(
                f"  [{idx}] {sender['sender']} | score={sender['sender_score']:.1f} | "
                f"categories={', '.join(sender['categories_triggered'])}"
            )
            lines.append(f"      {sender['summary']}")

    lines.extend(["", "-" * 76, report["disclaimer"], "=" * 76])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Fictional Test Data & Automated Tests
# ---------------------------------------------------------------------------

def _build_fictional_chat_export() -> str:
    """Create a realistic fictional WhatsApp export triggering all four modules."""
    return "\n".join(
        [
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted.",
            "14/01/2026, 09:01 - Rohan Mehta: Good morning everyone, remember to check SEBI filings.",
            "14/01/2026, 09:02 - Priya Nair: Agreed! Official portal: https://www.sebi.gov.in/filings.html",
            # Coordinated promotional burst (09:15–09:20): 6 messages, duplicates, claims, and suspicious links
            "14/01/2026, 09:15 - +91 98765 43210: Guaranteed 35% profit in 48 hours! Risk-free investment — join now via bit.ly/alpha-demo-vip",
            "14/01/2026, 09:16 - +91 98765 43210: Guaranteed 35% profit in 48 hours! Risk-free investment — join now via bit.ly/alpha-demo-vip",
            "14/01/2026, 09:16 - +91 98765 43210: Limited seats! Act now before registrations close!",
            "14/01/2026, 09:17 - +91 98765 43210: Claim bonus & verify wallet: http://alpha-bonus-portal.xyz/login?verify=1",
            "14/01/2026, 09:18 - +91 91234 56789: Guaranteed 40% profit in 48 hours! Risk-free investment — join now via https://bit.ly/alpha-demo-vip",
            "14/01/2026, 09:19 - VIP Admin (+1 (415) 555-0199): Direct payout panel: http://192.0.2.45:8080/wallet/connect",
            # Follow-up normal message
            "14/01/2026, 09:30 - Rohan Mehta: This looks risky. I am not transferring money.",
        ]
    )


def _run_tests() -> dict[str, Any]:
    """Run automated unit and full-pipeline integration tests."""
    from chat_parser import parse_chat_text

    parsed = parse_chat_text(_build_fictional_chat_export())
    assert len(parsed) == 9

    # 1. Full end-to-end assessment using all 5 modules together.
    report = run_full_assessment(parsed)

    assert report["risk_level"] == "High", f"Expected High, got {report['risk_level']} ({report['overall_score']})"
    assert report["overall_score"] >= DEFAULT_THRESHOLDS["high"]
    assert report["overall_score"] <= report["max_possible_score"] == 100.0
    assert report["missing_categories"] == []
    assert "NOT proof of fraud" in report["disclaimer"]

    # Every category should have analyzed evidence and non-zero points on the scam fixture.
    for cat_name in ("similarity", "bursts", "claims", "links"):
        cat = report["categories"][cat_name]
        assert cat["status"] == "analyzed"
        assert cat["score"] > 0, f"Expected positive score for {cat_name}"

    # Verify deduplication actually prevented inflation:
    # - The repeated exact claim ("Guaranteed 35% profit...") was posted twice -> 1 deduplicated.
    assert report["categories"]["claims"]["evidence"]["duplicates_deduplicated"] >= 1
    # - bit.ly/alpha-demo-vip was posted 3 times -> deduplicated inside links.
    assert report["categories"]["links"]["evidence"]["duplicates_deduplicated"] >= 2

    # Most suspicious sender should be +91 ******3210 (masked by chat_parser.py).
    assert len(report["top_suspicious_senders"]) >= 1
    assert report["top_suspicious_senders"][0]["sender"] == "+91 ******3210"
    assert len(report["top_suspicious_senders"][0]["categories_triggered"]) >= 3

    # 2. Clean benign chat should score Low (0.0).
    clean_chat = parse_chat_text(
        "\n".join(
            [
                "14/01/2026, 10:00 - Rohan Mehta: Reading the annual report today.",
                "14/01/2026, 10:05 - Priya Nair: Great, let's discuss valuation ratios next week.",
            ]
        )
    )
    clean_report = run_full_assessment(clean_chat)
    assert clean_report["overall_score"] == 0.0
    assert clean_report["risk_level"] == "Low"
    assert clean_report["top_suspicious_senders"] == []

    # 3. Empty input and missing module results should be handled safely.
    empty_report = assess_risk([])
    assert empty_report["overall_score"] == 0.0
    assert empty_report["risk_level"] == "Low"
    assert len(empty_report["missing_categories"]) == 4

    partial_report = assess_risk(
        parsed_messages=parsed,
        claim_results=[
            {
                "timestamp": datetime(2026, 1, 14, 9, 15, 0),
                "sender": "+91 ******3210",
                "message": "Guaranteed returns for everyone!",
                "detected_claims": ["guaranteed_returns"],
                "risk_level": "High",
                "risk_score": 3,
                "indicator_count": 1,
                "reasons": ["Promises guaranteed returns."],
                "matched_phrases": ["Guaranteed returns"],
            }
        ],
    )
    assert partial_report["categories"]["claims"]["status"] == "analyzed"
    assert partial_report["categories"]["claims"]["score"] == DEFAULT_WEIGHTS["claim_high"]
    assert set(partial_report["missing_categories"]) == {"similarity", "bursts", "links"}

    # 4. Configurable weights and thresholds.
    strict_report = run_full_assessment(
        parsed,
        weights={"claims_max": 10.0, "similarity_max": 10.0, "bursts_max": 10.0, "links_max": 10.0},
        thresholds={"medium": 15.0, "high": 50.0},
    )
    assert strict_report["max_possible_score"] == 40.0
    assert strict_report["overall_score"] <= 40.0
    assert strict_report["risk_level"] == "Medium"  # 40 < custom high threshold of 50

    # 5. Parameter validation errors.
    for exc_type, action in [
        (TypeError, lambda: assess_risk("not a list")),
        (ValueError, lambda: assess_risk([], weights={"unknown_key": 5.0})),
        (ValueError, lambda: assess_risk([], weights={"claim_high": -1.0})),
        (ValueError, lambda: assess_risk([], thresholds={"medium": 70.0, "high": 50.0})),
        (ValueError, lambda: assess_risk([], thresholds={"high": True})),  # type: ignore[dict-item]
    ]:
        try:
            action()
        except exc_type:
            pass
        else:
            raise AssertionError(f"Expected {exc_type.__name__} to be raised.")

    # 6. Pairwise similarity deduplication check (3 identical msgs = 3 pairs, but only 2 extra copies).
    three_exact_pairs = [
        {"index_1": 0, "index_2": 1, "sender_1": "A", "sender_2": "B", "match_type": "exact", "message_1": "Buy now!", "message_2": "Buy now!"},
        {"index_1": 0, "index_2": 2, "sender_1": "A", "sender_2": "C", "match_type": "exact", "message_1": "Buy now!", "message_2": "Buy now!"},
        {"index_1": 1, "index_2": 2, "sender_1": "B", "sender_2": "C", "match_type": "exact", "message_1": "Buy now!", "message_2": "Buy now!"},
    ]
    dedup_sim = assess_risk(parsed_messages=[], similarity_results=three_exact_pairs)
    assert dedup_sim["categories"]["similarity"]["evidence"]["extra_exact_copies_scored"] == 2
    assert dedup_sim["categories"]["similarity"]["score"] == 2 * DEFAULT_WEIGHTS["exact_duplicate_msg"]

    return report


if __name__ == "__main__":
    final_report = _run_tests()
    print("ALL TESTS PASSED\n")
    print(format_report(final_report))
