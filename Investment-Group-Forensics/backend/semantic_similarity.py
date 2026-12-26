"""Find semantically similar chat messages with Sentence Transformers."""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any, Protocol, Sequence

from typing import Any, Protocol, Sequence


DEFAULT_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_SIMILARITY_THRESHOLD = 0.75
_WORD_RE = re.compile(r"\w+", re.UNICODE)


class Encoder(Protocol):
    def encode(
        self,
        sentences: list[str],
        *,
        convert_to_numpy: bool,
        normalize_embeddings: bool,
        show_progress_bar: bool,
    ) -> Any: ...


def _normalize_records(messages: Any) -> list[dict[str, Any]]:
    """Accept parsed chat records or a Pandas DataFrame."""
    if hasattr(messages, "to_dict") and callable(messages.to_dict):
        records = messages.to_dict(orient="records")
    elif isinstance(messages, (list, tuple)):
        records = list(messages)
    else:
        raise TypeError(
            "messages must be a list of chat dictionaries or a Pandas DataFrame, "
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


def cosine_similarity(
    vector_a: Sequence[float],
    vector_b: Sequence[float],
) -> float:
    """Return cosine similarity for two embedding vectors."""
    if len(vector_a) != len(vector_b):
        raise ValueError("Embedding vectors must have the same number of dimensions.")
    if not vector_a:
        return 0.0

    values_a = [float(value) for value in vector_a]
    values_b = [float(value) for value in vector_b]
    norm_a = math.sqrt(sum(value * value for value in values_a))
    norm_b = math.sqrt(sum(value * value for value in values_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    score = sum(a * b for a, b in zip(values_a, values_b)) / (norm_a * norm_b)
    return min(1.0, max(-1.0, score))


@lru_cache(maxsize=2)
def _load_encoder(model_name: str) -> Encoder:
    try:
        from sentence_transformers import SentenceTransformer
    except ModuleNotFoundError as exc:
        if exc.name != "sentence_transformers":
            raise
        raise ImportError(
            "Semantic matching requires Sentence Transformers. "
            "Install backend dependencies with `pip install -r requirements.txt`."
        ) from exc

    return SentenceTransformer(model_name)

    return SentenceTransformer(model_name)


def _to_vectors(raw_embeddings: Any, expected_count: int) -> list[list[float]]:
    if hasattr(raw_embeddings, "tolist"):
        raw_embeddings = raw_embeddings.tolist()

    try:
        vectors = [
            [float(value) for value in embedding]
            for embedding in raw_embeddings
        ]
    except (TypeError, ValueError) as exc:
        raise ValueError("Encoder returned invalid embedding vectors.") from exc

    if len(vectors) != expected_count:
        raise ValueError(
            f"Encoder returned {len(vectors)} embeddings for {expected_count} messages."
        )
    if vectors:
        dimensions = len(vectors[0])
        if dimensions == 0 or any(len(vector) != dimensions for vector in vectors):
            raise ValueError("Encoder returned embeddings with inconsistent dimensions.")
        if any(not math.isfinite(value) for vector in vectors for value in vector):
            raise ValueError("Encoder returned a non-finite embedding value.")
    return vectors


def find_semantically_similar_messages(
    messages: Any,
    threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
    *,
    min_words: int = 1,
    model_name: str = DEFAULT_MODEL_NAME,
    encoder: Encoder | None = None,
) -> list[dict[str, Any]]:
    """Return chat-message pairs whose embedding cosine similarity meets threshold.

    The default multilingual Sentence Transformer runs locally. Its model files
    may be downloaded from Hugging Face the first time it is used. Tests and
    offline callers can inject an encoder that implements ``encode``.
    """
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError("threshold must be a number between 0.0 and 1.0.")
    if not 0.0 <= float(threshold) <= 1.0:
        raise ValueError("threshold must be between 0.0 and 1.0.")
    if isinstance(min_words, bool) or not isinstance(min_words, int) or min_words < 1:
        raise ValueError("min_words must be an integer greater than or equal to 1.")
    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("model_name must be a non-empty string.")

    records = _normalize_records(messages)
    texts = [str(record.get("message") or "") for record in records]
    eligible_indices = [
        index for index, text in enumerate(texts)
        if len(_WORD_RE.findall(text)) >= min_words
    ]
    if len(eligible_indices) < 2:
        return []

    eligible_texts = [texts[index] for index in eligible_indices]
    active_encoder = encoder if encoder is not None else _load_encoder(model_name)
    raw_embeddings = active_encoder.encode(
        eligible_texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    vectors = _to_vectors(raw_embeddings, len(eligible_texts))

    matches: list[dict[str, Any]] = []
    for left_position, index_1 in enumerate(eligible_indices):
        for right_position in range(left_position + 1, len(eligible_indices)):
            index_2 = eligible_indices[right_position]
            score = cosine_similarity(
                vectors[left_position],
                vectors[right_position],
            )
            if score < float(threshold):
                continue

            first = records[index_1]
            second = records[index_2]
            matches.append(
                {
                    "similarity": round(score, 4),
                    "match_type": "semantic",
                    "index_1": index_1,
                    "timestamp_1": first.get("timestamp"),
                    "sender_1": first.get("sender", "Unknown"),
                    "message_1": first.get("message", ""),
                    "index_2": index_2,
                    "timestamp_2": second.get("timestamp"),
                    "sender_2": second.get("sender", "Unknown"),
                    "message_2": second.get("message", ""),
                }
            )

    matches.sort(key=lambda match: (-match["similarity"], match["index_1"], match["index_2"]))
    return matches
