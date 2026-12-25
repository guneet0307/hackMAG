"""TF-IDF and one-vs-rest Logistic Regression for multi-label chat tagging."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import random
import re
from typing import Any, Sequence


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
DEFAULT_ANNOTATIONS = (
    PROJECT_DIR / "data" / "processed" / "message_classifier_annotations.csv"
)
DEFAULT_MODEL = BACKEND_DIR / "models" / "message_classifier.json"
DEFAULT_REPORT = BACKEND_DIR / "models" / "message_classifier_report.json"

LABELS = (
    "Investment promotion",
    "Guaranteed-return claim",
    "Urgency/pressure",
    "Suspicious social proof",
    "Normal conversation",
)
_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _term_counts(text: str) -> Counter[str]:
    tokens = [token.casefold() for token in _TOKEN_RE.findall(text)]
    counts = Counter(f"w:{token}" for token in tokens)
    counts.update(
        f"b:{first}_{second}"
        for first, second in zip(tokens, tokens[1:])
    )
    return counts


def _sigmoid(value: float) -> float:
    if value >= 0.0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


class MessageClassifier:
    """A standard-library implementation of TF-IDF one-vs-rest logistic regression."""

    def __init__(self, threshold: float = 0.5) -> None:
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
            raise ValueError("threshold must be a number between 0.0 and 1.0.")
        if not 0.0 < float(threshold) < 1.0:
            raise ValueError("threshold must be strictly between 0.0 and 1.0.")
        self.threshold = float(threshold)
        self.vocabulary: dict[str, int] = {}
        self.idf: list[float] = []
        self.weights: dict[str, list[float]] = {}
        self.biases: dict[str, float] = {}

    def _fit_vectorizer(self, texts: Sequence[str]) -> list[dict[int, float]]:
        documents = [_term_counts(text) for text in texts]
        document_frequency: Counter[str] = Counter()
        for terms in documents:
            document_frequency.update(terms.keys())

        vocabulary_terms = sorted(document_frequency)
        self.vocabulary = {
            term: index for index, term in enumerate(vocabulary_terms)
        }
        document_count = len(texts)
        self.idf = [
            math.log((1 + document_count) / (1 + document_frequency[term])) + 1.0
            for term in vocabulary_terms
        ]
        return [self._vectorize_terms(terms) for terms in documents]

    def _vectorize_terms(self, terms: Counter[str]) -> dict[int, float]:
        term_count = sum(terms.values())
        if term_count == 0:
            return {}

        raw: dict[int, float] = {}
        for term, count in terms.items():
            index = self.vocabulary.get(term)
            if index is not None:
                raw[index] = (count / term_count) * self.idf[index]

        norm = math.sqrt(sum(value * value for value in raw.values()))
        if norm == 0.0:
            return {}
        return {index: value / norm for index, value in raw.items()}

    def fit(
        self,
        texts: Sequence[str],
        annotations: Sequence[dict[str, int]],
        *,
        epochs: int = 400,
        learning_rate: float = 0.5,
        l2: float = 0.1,
    ) -> "MessageClassifier":
        if len(texts) != len(annotations):
            raise ValueError("texts and annotations must have the same length.")
        if not texts:
            raise ValueError("At least one annotated message is required.")
        if isinstance(epochs, bool) or not isinstance(epochs, int) or epochs < 1:
            raise ValueError("epochs must be a positive integer.")
        if learning_rate <= 0 or l2 < 0:
            raise ValueError("learning_rate must be positive and l2 cannot be negative.")
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Training messages must be non-empty strings.")

        targets: dict[str, list[int]] = {label: [] for label in LABELS}
        for row_number, annotation in enumerate(annotations):
            if set(annotation) != set(LABELS):
                raise ValueError(
                    f"Annotation at index {row_number} must contain exactly the agreed labels."
                )
            for label in LABELS:
                value = annotation[label]
                if isinstance(value, bool):
                    value = int(value)
                if value not in (0, 1):
                    raise ValueError(
                        f"Annotation {label!r} at index {row_number} must be 0 or 1."
                    )
                targets[label].append(int(value))
            if annotation["Normal conversation"] and any(
                annotation[label] for label in LABELS if label != "Normal conversation"
            ):
                raise ValueError(
                    f"Annotation at index {row_number} combines normal conversation "
                    "with another tag."
                )

        for label in LABELS:
            if len(set(targets[label])) != 2:
                raise ValueError(
                    f"Training data needs positive and negative examples for {label!r}."
                )

        vectors = self._fit_vectorizer(texts)
        feature_count = len(self.vocabulary)
        if feature_count == 0:
            raise ValueError("Training messages contain no usable word features.")

        sample_count = len(texts)
        self.weights = {}
        self.biases = {}
        for label in LABELS:
            label_targets = targets[label]
            positives = sum(label_targets)
            negatives = sample_count - positives
            positive_weight = sample_count / (2.0 * positives)
            negative_weight = sample_count / (2.0 * negatives)
            weights = [0.0] * feature_count
            bias = 0.0

            for _ in range(epochs):
                gradients = [0.0] * feature_count
                bias_gradient = 0.0
                for vector, expected in zip(vectors, label_targets):
                    score = bias + sum(
                        weights[index] * value
                        for index, value in vector.items()
                    )
                    example_weight = positive_weight if expected else negative_weight
                    error = (_sigmoid(score) - expected) * example_weight
                    bias_gradient += error
                    for index, value in vector.items():
                        gradients[index] += error * value

                for index in range(feature_count):
                    gradient = gradients[index] / sample_count + l2 * weights[index]
                    weights[index] -= learning_rate * gradient
                bias -= learning_rate * bias_gradient / sample_count

            self.weights[label] = weights
            self.biases[label] = bias
        return self

    def predict_proba(self, text: str) -> dict[str, float]:
        if not self.vocabulary or set(self.weights) != set(LABELS):
            raise ValueError("The classifier has not been trained.")
        if not isinstance(text, str):
            raise ValueError("text must be a string.")

        vector = self._vectorize_terms(_term_counts(text))
        return {
            label: _sigmoid(
                self.biases[label]
                + sum(
                    self.weights[label][index] * value
                    for index, value in vector.items()
                )
            )
            for label in LABELS
        }

    def predict(self, text: str) -> list[str]:
        probabilities = self.predict_proba(text)
        predictions = [
            label for label in LABELS
            if probabilities[label] >= self.threshold
        ]
        if any(label != "Normal conversation" for label in predictions):
            predictions = [
                label for label in predictions
                if label != "Normal conversation"
            ]
        return predictions

    def to_dict(self) -> dict[str, Any]:
        if not self.vocabulary or set(self.weights) != set(LABELS):
            raise ValueError("The classifier has not been trained.")
        return {
            "format_version": 1,
            "algorithm": "one_vs_rest_logistic_regression",
            "features": "l2_normalized_tfidf_word_unigrams_and_bigrams",
            "threshold": self.threshold,
            "labels": list(LABELS),
            "vocabulary": self.vocabulary,
            "idf": self.idf,
            "weights": self.weights,
            "biases": self.biases,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MessageClassifier":
        if (
            data.get("format_version") != 1
            or data.get("algorithm") != "one_vs_rest_logistic_regression"
            or tuple(data.get("labels", ())) != LABELS
        ):
            raise ValueError("Unsupported or invalid message-classifier model format.")

        model = cls(threshold=data["threshold"])
        model.vocabulary = {
            str(term): int(index)
            for term, index in data["vocabulary"].items()
        }
        model.idf = [float(value) for value in data["idf"]]
        model.weights = {
            label: [float(value) for value in data["weights"][label]]
            for label in LABELS
        }
        model.biases = {
            label: float(data["biases"][label])
            for label in LABELS
        }

        feature_count = len(model.vocabulary)
        if (
            len(model.idf) != feature_count
            or any(len(model.weights[label]) != feature_count for label in LABELS)
            or sorted(model.vocabulary.values()) != list(range(feature_count))
            or any(not math.isfinite(value) for value in model.idf)
            or any(
                not math.isfinite(value)
                for values in model.weights.values()
                for value in values
            )
            or any(not math.isfinite(value) for value in model.biases.values())
        ):
            raise ValueError("Model contains invalid feature weights.")
        return model


def _read_annotations(
    path: Path,
) -> tuple[list[str], list[dict[str, int]], int, list[str]]:
    texts: list[str] = []
    annotations: list[dict[str, int]] = []
    sources: list[str] = []
    excluded_count = 0
    required_columns = {
        "text",
        "annotation_status",
        "exclude_from_training",
        *LABELS,
    }

    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not required_columns.issubset(reader.fieldnames):
            raise ValueError(
                f"{path} must contain text, approval, exclusion, and all agreed label columns."
            )
        for row_number, row in enumerate(reader, start=2):
            if row["annotation_status"] != "approved":
                raise ValueError(
                    f"Annotation row {row_number} has not been approved."
                )
            if row["exclude_from_training"] == "1":
                excluded_count += 1
                continue
            text = (row.get("text") or "").strip()
            if not text:
                raise ValueError(f"Annotation row {row_number} has empty text.")
            try:
                annotation = {label: int(row[label]) for label in LABELS}
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Annotation row {row_number} has a missing or invalid tag."
                ) from exc
            texts.append(text)
            annotations.append(annotation)
            sources.append((row.get("annotation_source") or "sentinel").strip())

    if not texts:
        raise ValueError("No approved in-scope annotations were found.")
    return texts, annotations, excluded_count, sources


def _multilabel_split(
    annotations: Sequence[dict[str, int]],
    *,
    test_fraction: float,
    random_seed: int,
) -> tuple[list[int], list[int]]:
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0.0 and 1.0.")
    if len(annotations) < 3:
        raise ValueError("At least three annotated examples are needed for evaluation.")

    rng = random.Random(random_seed)
    test_count = min(
        max(1, round(len(annotations) * test_fraction)),
        len(annotations) - 2,
    )
    remaining = set(range(len(annotations)))
    test_indices: list[int] = []
    uncovered = {
        label for label in LABELS
        if sum(row[label] for row in annotations) >= 2
    }

    while uncovered and len(test_indices) < test_count:
        candidates = list(remaining)
        rng.shuffle(candidates)
        selected = max(
            candidates,
            key=lambda index: sum(
                annotations[index][label]
                for label in uncovered
            ),
        )
        covered = {
            label for label in uncovered
            if annotations[selected][label]
        }
        if not covered:
            break
        test_indices.append(selected)
        remaining.remove(selected)
        uncovered -= covered

    fill = list(remaining)
    rng.shuffle(fill)
    test_indices.extend(fill[:test_count - len(test_indices)])
    test_set = set(test_indices)
    train_indices = [
        index for index in range(len(annotations))
        if index not in test_set
    ]
    return train_indices, test_indices


def _evaluate(
    expected: Sequence[dict[str, int]],
    predicted: Sequence[Sequence[str]],
) -> dict[str, Any]:
    if len(expected) != len(predicted):
        raise ValueError("expected and predicted must have the same length.")
    if not expected:
        raise ValueError("At least one evaluation example is required.")

    per_label: dict[str, dict[str, float | int]] = {}
    class_f1: list[float] = []
    tp_total = fp_total = fn_total = exact_matches = 0

    for label in LABELS:
        true_positive = false_positive = false_negative = support = 0
        for actual, guessed in zip(expected, predicted):
            is_actual = bool(actual[label])
            is_guessed = label in guessed
            support += int(is_actual)
            if is_actual and is_guessed:
                true_positive += 1
            elif is_guessed:
                false_positive += 1
            elif is_actual:
                false_negative += 1

        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive else 0.0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative else 0.0
        )
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0.0
        )
        per_label[label] = {
            "support": support,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
        class_f1.append(f1)
        tp_total += true_positive
        fp_total += false_positive
        fn_total += false_negative

    for actual, guessed in zip(expected, predicted):
        expected_labels = {label for label in LABELS if actual[label]}
        exact_matches += int(expected_labels == set(guessed))

    micro_precision = (
        tp_total / (tp_total + fp_total)
        if tp_total + fp_total else 0.0
    )
    micro_recall = (
        tp_total / (tp_total + fn_total)
        if tp_total + fn_total else 0.0
    )
    micro_f1 = (
        2 * micro_precision * micro_recall / (micro_precision + micro_recall)
        if micro_precision + micro_recall else 0.0
    )
    return {
        "exact_match_accuracy": round(exact_matches / len(expected), 4),
        "macro_f1": round(sum(class_f1) / len(class_f1), 4),
        "micro_precision": round(micro_precision, 4),
        "micro_recall": round(micro_recall, 4),
        "micro_f1": round(micro_f1, 4),
        "per_label": per_label,
    }


def train_and_save(
    annotations_path: Path = DEFAULT_ANNOTATIONS,
    model_path: Path = DEFAULT_MODEL,
    report_path: Path = DEFAULT_REPORT,
    *,
    test_fraction: float = 0.2,
    random_seed: int = 42,
) -> dict[str, Any]:
    texts, annotations, excluded_count, sources = _read_annotations(annotations_path)
    evaluation_indices = [
        index for index, source in enumerate(sources)
        if source == "sentinel"
    ]
    supplemental_indices = [
        index for index, source in enumerate(sources)
        if source != "sentinel"
    ]
    if len(evaluation_indices) < 3:
        raise ValueError("At least three Sentinel annotations are required for evaluation.")

    evaluation_train_indices, evaluation_test_indices = _multilabel_split(
        [annotations[index] for index in evaluation_indices],
        test_fraction=test_fraction,
        random_seed=random_seed,
    )
    train_indices = (
        [evaluation_indices[index] for index in evaluation_train_indices]
        + supplemental_indices
    )
    test_indices = [
        evaluation_indices[index] for index in evaluation_test_indices
    ]

    evaluation_model = MessageClassifier().fit(
        [texts[index] for index in train_indices],
        [annotations[index] for index in train_indices],
    )
    predictions = [
        evaluation_model.predict(texts[index])
        for index in test_indices
    ]
    metrics = _evaluate(
        [annotations[index] for index in test_indices],
        predictions,
    )

    final_model = MessageClassifier().fit(texts, annotations)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text(
        json.dumps(final_model.to_dict(), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    positive_counts = {
        label: sum(row[label] for row in annotations)
        for label in LABELS
    }
    report = {
        "algorithm": "one_vs_rest_logistic_regression",
        "features": "l2_normalized_tfidf_word_unigrams_and_bigrams",
        "annotations_file": str(annotations_path),
        "approved_in_scope_examples": len(texts),
        "out_of_scope_examples_excluded": excluded_count,
        "sentinel_examples_for_evaluation": len(evaluation_indices),
        "supplemental_approved_examples_for_training": len(supplemental_indices),
        "training_examples_for_evaluation": len(train_indices),
        "held_out_examples": len(test_indices),
        "test_fraction": test_fraction,
        "random_seed": random_seed,
        "labels": list(LABELS),
        "positive_examples_per_label": positive_counts,
        "evaluation": metrics,
        "saved_model": str(model_path),
        "saved_model_training_examples": len(texts),
        "status": "experimental",
        "limitation": (
            "The approved annotation set is small; holdout metrics are descriptive "
            "and are not a reliable estimate of deployment performance."
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report


def load_model(path: Path = DEFAULT_MODEL) -> MessageClassifier:
    return MessageClassifier.from_dict(
        json.loads(path.read_text(encoding="utf-8"))
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, default=DEFAULT_ANNOTATIONS)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = train_and_save(
        args.annotations,
        args.model,
        args.report,
        test_fraction=args.test_fraction,
        random_seed=args.seed,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()