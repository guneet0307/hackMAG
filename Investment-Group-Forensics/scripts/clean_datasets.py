"""Clean the project's raw text datasets without modifying the source files."""

from __future__ import annotations

import csv
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import unicodedata
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"

DATASETS = (
    {
        "input": "sentinel_dataset_multiclass_clean.csv",
        "output": "sentinel_dataset_multiclass_cleaned.csv",
        "text_column": "text",
        "label_column": "label",
    },
    {
        "input": "hinglish_financial_scam.csv",
        "output": "hinglish_financial_scam_cleaned.csv",
        "text_column": "message",
        "label_column": "label",
    },
)

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    """Normalize encoding artifacts and whitespace while preserving wording."""
    text = unicodedata.normalize("NFC", unescape(value))
    text = text.replace("\ufeff", "").replace("\u00a0", " ")
    return _WHITESPACE_RE.sub(" ", text).strip()


def clean_dataset(
    input_path: Path,
    output_path: Path,
    *,
    text_column: str,
    label_column: str,
) -> dict[str, Any]:
    """Clean one CSV, excluding blanks and text duplicates with conflicting labels."""
    grouped: dict[str, dict[str, Any]] = {}
    rows_read = 0
    blank_text_rows = 0
    invalid_label_rows = 0

    with input_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fieldnames = reader.fieldnames or []
        missing_columns = [
            column for column in (text_column, label_column)
            if column not in fieldnames
        ]
        if missing_columns:
            raise ValueError(
                f"{input_path.name} is missing required column(s): "
                f"{', '.join(missing_columns)}"
            )

        for row in reader:
            rows_read += 1
            text = normalize_text(row.get(text_column) or "")
            label = normalize_text(row.get(label_column) or "")

            if not text:
                blank_text_rows += 1
                continue
            if not label:
                invalid_label_rows += 1
                continue

            # Case-only variations are duplicates, but punctuation and numbers
            # remain significant because they may change a message's meaning.
            key = text.casefold()
            if key not in grouped:
                grouped[key] = {"text": text, "labels": set(), "duplicate_rows": 0}
            else:
                grouped[key]["duplicate_rows"] += 1
            grouped[key]["labels"].add(label)

    conflicting_duplicates = 0
    duplicate_rows_removed = 0
    cleaned_rows: list[dict[str, str]] = []

    for item in grouped.values():
        labels = item["labels"]
        if len(labels) > 1:
            conflicting_duplicates += 1
            duplicate_rows_removed += item["duplicate_rows"] + 1
            continue

        duplicate_rows_removed += item["duplicate_rows"]
        cleaned_rows.append({"text": item["text"], "label": next(iter(labels))})

    cleaned_rows.sort(key=lambda row: (row["label"], row["text"].casefold()))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=("text", "label"))
        writer.writeheader()
        writer.writerows(cleaned_rows)

    return {
        "input_file": str(input_path.relative_to(PROJECT_ROOT)),
        "output_file": str(output_path.relative_to(PROJECT_ROOT)),
        "rows_read": rows_read,
        "rows_written": len(cleaned_rows),
        "blank_text_rows_removed": blank_text_rows,
        "invalid_label_rows_removed": invalid_label_rows,
        "duplicate_rows_removed": duplicate_rows_removed,
        "conflicting_duplicate_texts_removed": conflicting_duplicates,
        "label_counts": dict(sorted(Counter(row["label"] for row in cleaned_rows).items())),
    }


def main() -> None:
    reports = []
    for dataset in DATASETS:
        reports.append(
            clean_dataset(
                RAW_DATA_DIR / dataset["input"],
                PROCESSED_DATA_DIR / dataset["output"],
                text_column=dataset["text_column"],
                label_column=dataset["label_column"],
            )
        )

    report_path = PROCESSED_DATA_DIR / "cleaning_report.json"
    report_path.write_text(
        json.dumps({"datasets": reports}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"datasets": reports, "report_file": str(report_path)}, indent=2))


if __name__ == "__main__":
    main()
