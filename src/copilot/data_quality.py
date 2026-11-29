"""Class balance, drift and label review of the data sets, from the files as they are.

    uv run python -m copilot.data_quality

Balance is each label's share of a set. Drift is the total variation distance between two
label distributions: half the sum of the absolute differences, 0 for the same mix and 1 for
no overlap. It compares the training mix with the held-out mix, and V1 training with V2.
Nothing is trained or changed.
"""

import csv
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.datasets.heldout import language_of
from copilot.domain.errors import DataError

HEADS = {"router": ("intent", "data_need", "risk", "language"),
         "judge": ("label", "language"), "writer": ("status", "language")}
EXTRA = {"router": "extra", "judge": "extra_judge", "writer": "extra_writer"}
OUT = paths.EVAL_DIR / "data_quality"
COLUMNS = ("model", "set", "field", "value", "rows", "share")


def _rows(*files: Path) -> list[dict]:
    return [json.loads(line) for file in files
            for line in file.read_text(encoding="utf-8").splitlines() if line]


def sets(model: str, data: Path) -> dict[str, list[dict]]:
    held = data / "heldout"
    found = {"train V1": _rows(data / "train" / "v1" / f"{model}_train.jsonl"),
             "train V2": _rows(data / "train" / f"{model}_train.jsonl")}
    for split, name in (("val", "validation"), ("test", "test")):
        found[name] = _rows(held / f"{model}_{split}.jsonl",
                            held / EXTRA[model] / f"{model}_{split}_extra.jsonl")
    # The first frozen writer rows hold no language: it is read from the question, as the
    # dataset builder does.
    for rows in found.values():
        for row in rows:
            if "language" not in row and "question" in row:
                row["language"] = language_of(row["question"])
    return found


def shares(rows: list[dict], field: str) -> dict[str, float]:
    counts = Counter(r[field] for r in rows)
    return {value: n / len(rows) for value, n in counts.items()}


def distance(one: dict[str, float], other: dict[str, float]) -> float:
    return sum(abs(one.get(k, 0) - other.get(k, 0)) for k in {*one, *other}) / 2


def measure(data: Path) -> tuple[list[dict], list[dict]]:
    balance, drift = [], []
    for model, fields in HEADS.items():
        found = sets(model, data)
        for field in fields:
            for name, rows in found.items():
                counts = Counter(r[field] for r in rows)
                balance += [dict(model=model, set=name, field=field, value=value, rows=n,
                                 share=round(n / len(rows), 4))
                            for value, n in sorted(counts.items())]
            mix = {name: shares(rows, field) for name, rows in found.items()}
            train = Counter(r[field] for r in found["train V2"])
            drift.append(dict(
                model=model, field=field, labels=len(train),
                largest_to_smallest=round(max(train.values()) / min(train.values()), 2),
                train_to_validation=round(distance(mix["train V2"], mix["validation"]), 4),
                train_to_test=round(distance(mix["train V2"], mix["test"]), 4),
                v1_to_v2=round(distance(mix["train V1"], mix["train V2"]), 4)))
    return balance, drift


def report(drift: list[dict], review: dict) -> str:
    lines = ["# Data balance, drift and label review", "",
             "Written by `python -m copilot.data_quality`. Counts per value: `balance.csv`.",
             "", "## Balance and drift", "",
             "Largest to smallest: rows of the most frequent value over the least frequent, "
             "in V2 training. Distances run from 0 (same mix) to 1 (no overlap). For 100 "
             "older writer rows the language is read from the question.", "",
             "| Model | Field | Values | Largest to smallest | Train to validation "
             "| Train to test | V1 to V2 training |", "|---|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(str(v) for v in row.values()) + " |" for row in drift]
    widest = max(drift, key=lambda r: r["train_to_test"])
    lines += ["", f"The widest gap between training and test is {widest['model']} "
              f"{widest['field']} ({widest['train_to_test']}).", "", "## Label review", "",
              "| Check | By | Rows | Result |", "|---|---|---|---|",
              "| Approval of drafted sets before use | the user | each set, see the "
              "`review.toml` files | approved |",
              f"| Hindi and Hinglish sample, language and label | the user, "
              f"{review['approved_on']} | {review['rows_reviewed']} | "
              f"{review['rows_approved']} approved |", "",
              "These are approvals of drafted labels with the label shown, by one person. "
              "No second person labelled rows blind, so agreement between labellers is not "
              "measured.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    try:
        balance, drift = measure(paths.ROOT / "data")
        review = tomllib.loads((paths.EVAL_DIR / "user_review" / "hindi_approval.toml")
                               .read_text(encoding="utf-8"))
        OUT.mkdir(parents=True, exist_ok=True)
        with open(OUT / "balance.csv", "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(balance)
        (OUT / "summary.md").write_text(report(drift, review), encoding="utf-8")
    except (DataError, OSError, KeyError, ValueError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(report(drift, review))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
