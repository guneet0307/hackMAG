"""Duplicate & Near-Duplicate Message Detector for Investment Group Forensics.

Takes parsed WhatsApp chat records (matching the output format of `chat_parser.py`:
`list[dict]` with keys `"timestamp"`, `"sender"`, and `"message"`) and flags
identical or near-identical promotional messages using TF-IDF and cosine similarity.

How the math works (in plain English):
1. Tokenize: Break each message into lowercase words and numbers.
2. TF (Term Frequency): Measure how often each word appears in a message.
3. IDF (Inverse Document Frequency): Give higher weight to rare, distinctive
   words (like "guaranteed" or "payout") and lower weight to common words
   (like "the" or "is").
4. Cosine Similarity: Measure the angle between two TF-IDF vectors.
   - 1.00 means the messages use the exact same words in the same proportions.
   - 0.00 means they share no words at all.

Run directly (`python3 similarity_detector.py`) to run the built-in tests on a
fictional Investment Group Forensics dataset and print the detected matches.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
import math
import re
from typing import Any

# Default threshold above which two messages are flagged as similar.
DEFAULT_SIMILARITY_THRESHOLD = 0.75

# Matches lowercase letters and numbers (keeps numbers like "35", "48", "500").
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Convert a message string into a list of lowercase word/number tokens.

    Example:
        "Guaranteed +35% in 48 hours!" -> ["guaranteed", "35", "in", "48", "hours"]
    """
    if not isinstance(text, str):
        return []

    cleaned = re.sub(
        r"https?://(?:www\.)?(?:sebi\.gov\.in|rbi\.org\.in|nseindia\.com|bseindia\.com)(?:/[^\s]*)?",
        " ",
        text.lower(),
    )

    return _TOKEN_RE.findall(cleaned)

def _normalize_records(messages: Any) -> list[dict[str, Any]]:
    """Accept a list of chat dicts (or a Pandas DataFrame) as a list of dicts.

    This matches the output of `chat_parser.parse_chat_file()` /
    `chat_parser.parse_chat_text()`, where each record looks like:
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


def compute_tfidf_vectors(
    token_lists: list[list[str]],
) -> list[dict[str, float]]:
    """Build L2-normalized TF-IDF vectors for a list of tokenized messages.

    Returns a list of sparse dictionaries: `{word: normalized_weight}`.
    Empty token lists produce an empty dictionary `{}`.
    """
    num_docs = len(token_lists)
    if num_docs == 0:
        return []

    # Step 1: Count in how many messages each word appears (Document Frequency).
    doc_freq: Counter[str] = Counter()
    for tokens in token_lists:
        # Using set(tokens) ensures a word is counted at most once per message.
        for word in set(tokens):
            doc_freq[word] += 1

    # Step 2: Compute smooth IDF weight for every word in the vocabulary.
    # Formula: ln((1 + N) / (1 + df)) + 1
    # Adding 1 avoids division by zero and matches scikit-learn's smooth_idf=True.
    idf: dict[str, float] = {
        word: math.log((1 + num_docs) / (1 + df)) + 1.0
        for word, df in doc_freq.items()
    }

    # Step 3: Build an L2-normalized TF-IDF vector for each message.
    vectors: list[dict[str, float]] = []
    for tokens in token_lists:
        if not tokens:
            vectors.append({})
            continue

        term_counts = Counter(tokens)
        total_terms = len(tokens)

        # Raw TF-IDF weight: (word count / message length) * IDF weight.
        raw_weights: dict[str, float] = {
            word: (count / total_terms) * idf[word]
            for word, count in term_counts.items()
        }

        # Divide each weight by the vector length (L2 norm) so cosine similarity
        # becomes a simple dot product and message length doesn't skew scores.
        norm = math.sqrt(sum(weight * weight for weight in raw_weights.values()))
        if norm == 0.0:
            vectors.append({})
        else:
            vectors.append({word: weight / norm for word, weight in raw_weights.items()})

    return vectors


def cosine_similarity(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
    """Compute cosine similarity between two L2-normalized sparse vectors.

    Because both vectors already have length 1.0, cosine similarity equals
    their dot product (sum of products for words that appear in both messages).
    """
    if not vec_a or not vec_b:
        return 0.0

    # Iterate over the smaller vector for better speed on long messages.
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a

    score = sum(weight * vec_b[word] for word, weight in vec_a.items() if word in vec_b)

    # Clamp to [0.0, 1.0] to remove tiny floating-point rounding drift (e.g. 1.0000000000000002).
    return min(1.0, max(0.0, score))


def find_similar_messages(
    messages: Any,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    *,
    min_words: int = 1,
) -> list[dict[str, Any]]:
    """Find identical and near-identical message pairs above a similarity threshold.

    Args:
        messages: Parsed chat records from `chat_parser.py` (list of dicts with
            `"timestamp"`, `"sender"`, and `"message"`), or a Pandas DataFrame.
        threshold: Minimum cosine similarity score (0.0 to 1.0) required to flag
            a pair. Defaults to `0.75`.
        min_words: Skip messages with fewer than this many tokens. Defaults to `1`
            (skips only empty / punctuation-only messages).

    Returns:
        A list of dicts sorted by similarity (highest first). Each dict contains:
        - `similarity`: Rounded cosine similarity score (0.0–1.0).
        - `match_type`: `"exact"` for identical normalized messages, else `"near_duplicate"`.
        - `index_1`, `timestamp_1`, `sender_1`, `message_1`
        - `index_2`, `timestamp_2`, `sender_2`, `message_2`
    """
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError(f"threshold must be a number between 0.0 and 1.0, got {threshold!r}.")
    if not 0.0 <= float(threshold) <= 1.0:
        raise ValueError(f"threshold must be between 0.0 and 1.0, got {threshold}.")
    if isinstance(min_words, bool) or not isinstance(min_words, int) or min_words < 1:
        raise ValueError(f"min_words must be an integer >= 1, got {min_words!r}.")

    records = _normalize_records(messages)

    # Need at least 2 messages to form a pair.
    if len(records) < 2:
        return []

    # Tokenize every message once so we don't repeat regex work during pair comparison.
    token_lists = [tokenize(str(record.get("message") or "")) for record in records]

    # Build TF-IDF vectors using all eligible messages (blank/too-short ones stay empty).
    eligible_tokens = [tokens if len(tokens) >= min_words else [] for tokens in token_lists]
    tfidf_vectors = compute_tfidf_vectors(eligible_tokens)

    # Precompute normalized text strings to distinguish exact duplicates from near-duplicates.
    normalized_texts = [" ".join(tokens) for tokens in eligible_tokens]

    matches: list[dict[str, Any]] = []

    # Compare every unique unordered pair (i, j) where i < j so we never compare
    # a message with itself or emit duplicate (A, B) / (B, A) pairs.
    for i in range(len(records)):
        if not tfidf_vectors[i]:
            continue

        for j in range(i + 1, len(records)):
            if not tfidf_vectors[j]:
                continue

            score = cosine_similarity(tfidf_vectors[i], tfidf_vectors[j])
            if score >= float(threshold):
                is_exact = normalized_texts[i] == normalized_texts[j]
                msg_1 = records[i]
                msg_2 = records[j]

                matches.append(
                    {
                        "similarity": round(score, 4),
                        "match_type": "exact" if is_exact else "near_duplicate",
                        "index_1": i,
                        "timestamp_1": msg_1.get("timestamp"),
                        "sender_1": msg_1.get("sender", "Unknown"),
                        "message_1": msg_1.get("message", ""),
                        "index_2": j,
                        "timestamp_2": msg_2.get("timestamp"),
                        "sender_2": msg_2.get("sender", "Unknown"),
                        "message_2": msg_2.get("message", ""),
                    }
                )

    # Show the strongest matches first.
    matches.sort(key=lambda item: item["similarity"], reverse=True)
    return matches


# ---------------------------------------------------------------------------
# Fictional Test Dataset & Self-Test Suite
# ---------------------------------------------------------------------------

def _build_fictional_messages() -> list[dict[str, Any]]:
    """Create fictional parsed chat messages matching `chat_parser.py`'s output."""
    return [
        {
            "timestamp": datetime(2026, 1, 14, 9, 5, 0),
            "sender": "+91 ******3210",
            "message": "Guaranteed 35% profit in 48 hours! Join our VIP stock signals group now before seats close.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 12, 0),
            "sender": "Rohan Mehta",
            "message": "Is this SEBI registered? Please share audited performance reports.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 15, 0),
            "sender": "+91 ******7788",
            "message": "Guaranteed 35% profit in 48 hours! Join our VIP stock signals group now before seats close.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 20, 0),
            "sender": "VIP Admin (+1 ******0199)",
            "message": "Guaranteed 40% profit in 48 hours! Join our VIP stock signals group today before seats close.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 25, 0),
            "sender": "Priya Nair",
            "message": "I am checking the company filings before investing anything.",
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 30, 0),
            "sender": "******9901",
            "message": "   ",  # Blank message should be ignored safely.
        },
        {
            "timestamp": datetime(2026, 1, 14, 9, 35, 0),
            "sender": "Desk 42",
            "message": "Always verify advisor credentials on the official regulator website.",
        },
    ]


def _format_matches(matches: list[dict[str, Any]]) -> str:
    """Format matched pairs in a compact, readable layout for terminal output."""
    if not matches:
        return "(no similar message pairs found)"

    lines: list[str] = []
    for idx, match in enumerate(matches, start=1):
        ts1 = (
            match["timestamp_1"].strftime("%Y-%m-%d %H:%M:%S")
            if isinstance(match["timestamp_1"], datetime)
            else str(match["timestamp_1"])
        )
        ts2 = (
            match["timestamp_2"].strftime("%Y-%m-%d %H:%M:%S")
            if isinstance(match["timestamp_2"], datetime)
            else str(match["timestamp_2"])
        )
        lines.append(
            f"Pair #{idx} | similarity={match['similarity']:.4f} | type={match['match_type']}\n"
            f"  [1] {ts1} | {match['sender_1']}: {match['message_1']}\n"
            f"  [2] {ts2} | {match['sender_2']}: {match['message_2']}"
        )
    return "\n\n".join(lines)


def _run_tests() -> list[dict[str, Any]]:
    """Run unit and integration tests for the similarity detector."""
    messages = _build_fictional_messages()

    # 1. Default threshold (0.75) should find the 3 promo pairs among messages 0, 2, and 3:
    #    - (0, 2): exact duplicate
    #    - (0, 3): near-duplicate ("35%"->"40%", "now"->"today")
    #    - (2, 3): near-duplicate
    matches = find_similar_messages(messages)
    assert len(matches) == 3, f"Expected 3 matching pairs at threshold 0.75, got {len(matches)}"

    # Exact duplicate should appear first with score 1.0.
    top = matches[0]
    assert top["similarity"] == 1.0
    assert top["match_type"] == "exact"
    assert (top["index_1"], top["index_2"]) == (0, 2)
    assert top["sender_1"] == "+91 ******3210"
    assert top["sender_2"] == "+91 ******7788"
    assert top["timestamp_1"] == datetime(2026, 1, 14, 9, 5, 0)
    assert top["timestamp_2"] == datetime(2026, 1, 14, 9, 15, 0)

    # Near-duplicates should be flagged with match_type="near_duplicate" and score >= 0.75.
    for pair in matches[1:]:
        assert pair["match_type"] == "near_duplicate"
        assert 0.75 <= pair["similarity"] < 1.0

    # Verify results are sorted descending by similarity.
    scores = [m["similarity"] for m in matches]
    assert scores == sorted(scores, reverse=True)

    # 2. Stricter threshold (0.99) should return only the exact duplicate.
    strict_matches = find_similar_messages(messages, threshold=0.99)
    assert len(strict_matches) == 1
    assert strict_matches[0]["match_type"] == "exact"

    # 3. Empty and small datasets should return [] without crashing.
    assert find_similar_messages([]) == []
    assert find_similar_messages([messages[0]]) == []
    assert find_similar_messages([{"timestamp": None, "sender": "A", "message": "   "}]) == []
    assert (
        find_similar_messages(
            [
                {"timestamp": None, "sender": "A", "message": "!!!"},
                {"timestamp": None, "sender": "B", "message": "..."},
            ]
        )
        == []
    )

    # 4. Input validation checks.
    for bad_threshold in (-0.1, 1.5, "high", True):
        try:
            find_similar_messages(messages, threshold=bad_threshold)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected ValueError for threshold={bad_threshold!r}")

    try:
        find_similar_messages([{"sender": "A"}])  # Missing "message" key
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError when 'message' key is missing")

    # 5. Direct integration test with chat_parser.py output format.
    from chat_parser import parse_chat_text

    sample_export = "\n".join(
        [
            "14/01/2026, 09:00 - Messages and calls are end-to-end encrypted.",
            "14/01/2026, 09:05 - +91 98765 43210: Double your money in 7 days! DM now for exclusive IPO allocation.",
            "14/01/2026, 09:10 - +91 91234 56789: Double your money in 7 days! DM today for exclusive IPO allocation.",
            "14/01/2026, 09:15 - Ananya: Let's verify the prospectus first.",
        ]
    )
    parsed = parse_chat_text(sample_export)
    integrated_matches = find_similar_messages(parsed, threshold=0.75)
    assert len(integrated_matches) == 1
    assert integrated_matches[0]["sender_1"] == "+91 ******3210"
    assert integrated_matches[0]["sender_2"] == "+91 ******6789"
    assert integrated_matches[0]["similarity"] >= 0.75

    return matches


if __name__ == "__main__":
    detected = _run_tests()
    print("ALL TESTS PASSED\n")
    print(f"Detected {len(detected)} similar message pair(s) (threshold={DEFAULT_SIMILARITY_THRESHOLD}):\n")
    print(_format_matches(detected))
