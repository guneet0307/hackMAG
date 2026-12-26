"""Train and use a pure-Python Multinomial Naive Bayes text classifier."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import re
from typing import Any, Sequence


BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BACKEND_DIR.parent
DEFAULT_DATASET = PROJECT_DIR / "data" / "processed" / "sentinel_dataset_multiclass_cleaned.csv"
DEFAULT_MODEL = BACKEND_DIR / "models" / "sentinel_multinomial_nb.json"
DEFAULT_REPORT = BACKEND_DIR / "models" / "sentinel_training_report.json"

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def _features(text: str) -> Counter[str]:
    tokens = [token.casefold() for token in _TOKEN_RE.findall(text)]
    features = Counter(f"w:{token}" for token in tokens)
    features.update(
        f"b:{first}_{second}"
        for first, second in zip(tokens, tokens[1:])
    )
    return features


class MultinomialNBTextClassifier:
    """Multinomial Naive Bayes classifier with word and adjacent-word features."""

    def __init__(self, alpha: float = 1.0) -> None:
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or alpha <= 0:
            raise ValueError("alpha must be a positive number.")
        self.alpha = float(alpha)
        self.classes: list[str] = []
        self.class_counts: Counter[str] = Counter()
        self.feature_counts: dict[str, Counter[str]] = {}
        self.feature_totals: Counter[str] = Counter()
        self.vocabulary_size = 0

    def fit(self, texts: Sequence[str], labels: Sequence[str]) -> "MultinomialNBTextClassifier":
        if len(texts) != len(labels):
            raise ValueError("texts and labels must have the same number of items.")
        if not texts:
            raise ValueError("At least one training example is required.")
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Training texts must be non-empty strings.")
        if any(not isinstance(label, str) or not label.strip() for label in labels):
            raise ValueError("Training labels must be non-empty strings.")

        class_counts: Counter[str] = Counter(labels)
        feature_counts: dict[str, Counter[str]] = defaultdict(Counter)
        feature_totals: Counter[str] = Counter()
        vocabulary: set[str] = set()

        for text, label in zip(texts, labels):
            message_features = _features(text)
            feature_counts[label].update(message_features)
            feature_totals[label] += sum(message_features.values())
            vocabulary.update(message_features)

        self.classes = sorted(class_counts)
        self.class_counts = class_counts
        self.feature_counts = dict(feature_counts)
        self.feature_totals = feature_totals
        self.vocabulary_size = len(vocabulary)
        return self

    def predict_proba(self, text: str) -> dict[str, float]:
        if not self.classes:
            raise ValueError("The classifier has not been trained.")
        if not isinstance(text, str):
            raise ValueError("text must be a string.")

        message_features = _features(text)
        total_examples = sum(self.class_counts.values())
        vocabulary_size = max(self.vocabulary_size, 1)
        scores: dict[str, float] = {}

        for label in self.classes:
            score = math.log(self.class_counts[label] / total_examples)
            denominator = self.feature_totals[label] + self.alpha * vocabulary_size
            counts = self.feature_counts[label]
            for feature, count in message_features.items():
                probability = (counts[feature] + self.alpha) / denominator
                score += count * math.log(probability)
            scores[label] = score

        max_score = max(scores.values())
        exp_scores = {
            label: math.exp(score - max_score)
            for label, score in scores.items()
        }
        normalization = sum(exp_scores.values())
        return {
            label: exp_scores[label] / normalization
            for label in self.classes
        }

    def predict(self, text: str) -> str:
        probabilities = self.predict_proba(text)
        return max(self.classes, key=probabilities.__getitem__)

    def to_dict(self) -> dict[str, Any]:
        if not self.classes:
            raise ValueError("The classifier has not been trained.")
        return {
            "format_version": 1,
            "algorithm": "multinomial_naive_bayes",
            "alpha": self.alpha,
            "classes": self.classes,
            "class_counts": dict(self.class_counts),
            "feature_totals": dict(self.feature_totals),
            "vocabulary_size": self.vocabulary_size,
            "feature_counts": {
                label: dict(self.feature_counts[label])
                for label in self.classes
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MultinomialNBTextClassifier":
        if data.get("format_version") != 1 or data.get("algorithm") != "multinomial_naive_bayes":
            raise ValueError("Unsupported or invalid classifier model format.")

        classifier = cls(alpha=data["alpha"])
        classifier.classes = list(data["classes"])
        classifier.class_counts = Counter(data["class_counts"])
        classifier.feature_totals = Counter(data["feature_totals"])
        classifier.vocabulary_size = int(data["vocabulary_size"])
        classifier.feature_counts = {
            label: Counter(data["feature_counts"][label])
            for label in classifier.classes
        }
        if (
            not classifier.classes
            or classifier.vocabulary_size < 0
            or any(classifier.class_counts[label] <= 0 for label in classifier.classes)
        ):
            raise ValueError("Classifier model contains invalid class statistics.")
        return classifier


def _read_dataset(path: Path) -> tuple[list[str], list[str]]:
    import csv

    texts: list[str] = []
    labels: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not reader.fieldnames or not {"text", "label"}.issubset(reader.fieldnames):
            raise ValueError(f"{path} must contain 'text' and 'label' columns.")

        for row_number, row in enumerate(reader, start=2):
            text = (row.get("text") or "").strip()
            label = (row.get("label") or "").strip()
            if not text or not label:
                raise ValueError(f"{path} contains empty text or label at row {row_number}.")
            texts.append(text)
            labels.append(label)

    if not texts:
        raise ValueError(f"{path} contains no training examples.")
    return texts, labels


def _stratified_split(
    labels: Sequence[str],
    *,
    test_fraction: float,
    random_seed: int,
) -> tuple[list[int], list[int]]:
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0.0 and 1.0.")

    by_class: dict[str, list[int]] = defaultdict(list)
    for index, label in enumerate(labels):
        by_class[label].append(index)

    rng = random.Random(random_seed)
    train_indices: list[int] = []
    test_indices: list[int] = []
    for label in sorted(by_class):
        indices = by_class[label]
        if len(indices) < 2:
            raise ValueError(
                f"Class {label!r} needs at least two examples for a stratified split."
            )
        rng.shuffle(indices)
        test_count = max(1, round(len(indices) * test_fraction))
        test_count = min(test_count, len(indices) - 1)
        test_indices.extend(indices[:test_count])
        train_indices.extend(indices[test_count:])

    rng.shuffle(train_indices)
    rng.shuffle(test_indices)
    return train_indices, test_indices


def _evaluate(
    expected: Sequence[str],
    predicted: Sequence[str],
    labels: Sequence[str],
) -> dict[str, Any]:
    confusion = {label: {other: 0 for other in labels} for label in labels}
    for actual, guess in zip(expected, predicted):
        confusion[actual][guess] += 1

    per_class: dict[str, dict[str, float | int]] = {}
    precisions: list[float] = []
    recalls: list[float] = []
    f1_scores: list[float] = []
    for label in labels:
        true_positive = confusion[label][label]
        predicted_count = sum(confusion[actual][label] for actual in labels)
        actual_count = sum(confusion[label].values())
        precision = true_positive / predicted_count if predicted_count else 0.0
        recall = true_positive / actual_count if actual_count else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        per_class[label] = {
            "support": actual_count,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
        precisions.append(precision)
        recalls.append(recall)
        f1_scores.append(f1)

    correct = sum(confusion[label][label] for label in labels)
    total = len(expected)
    return {
        "accuracy": round(correct / total, 4) if total else 0.0,
        "macro_precision": round(sum(precisions) / len(labels), 4),
        "macro_recall": round(sum(recalls) / len(labels), 4),
        "macro_f1": round(sum(f1_scores) / len(labels), 4),
        "per_class": per_class,
        "confusion_matrix": confusion,
    }


def train_and_save(
    dataset_path: Path = DEFAULT_DATASET,
    model_path: Path = DEFAULT_MODEL,
    report_path: Path = DEFAULT_REPORT,
    *,
    test_fraction: float = 0.2,
    random_seed: int = 42,
) -> dict[str, Any]:
    texts, labels = _read_dataset(dataset_path)
    train_indices, test_indices = _stratified_split(
        labels,
        test_fraction=test_fraction,
        random_seed=random_seed,
    )
    training_model = MultinomialNBTextClassifier().fit(
        [texts[index] for index in train_indices],
        [labels[index] for index in train_indices],
    )
    predictions = [
        training_model.predict(texts[index])
        for index in test_indices
    ]
    classes = sorted(set(labels))
    metrics = _evaluate(
        [labels[index] for index in test_indices],
        predictions,
        classes,
    )

    # Evaluate on a held-out split, then fit the saved model on all available data.
    final_model = MultinomialNBTextClassifier().fit(texts, labels)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text(
        json.dumps(final_model.to_dict(), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    report = {
        "algorithm": "multinomial_naive_bayes",
        "feature_types": ["word_unigrams", "word_bigrams"],
        "dataset": str(dataset_path),
        "examples": len(texts),
        "training_examples_for_evaluation": len(train_indices),
        "held_out_examples": len(test_indices),
        "test_fraction": test_fraction,
        "random_seed": random_seed,
        "classes": classes,
        "class_counts": dict(sorted(Counter(labels).items())),
        "evaluation": metrics,
        "saved_model": str(model_path),
        "saved_model_training_examples": len(texts),
        "note": (
            "Metrics are from a stratified random holdout. Labels retain their "
            "dataset IDs; class meanings were not provided."
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--test-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = train_and_save(
        args.dataset,
        args.model,
        args.report,
        test_fraction=args.test_fraction,
        random_seed=args.seed,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
