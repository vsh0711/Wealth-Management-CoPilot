"""Scores for the judge's one label."""

import numpy

from copilot.router import metrics as common
from copilot.training.tasks import macro_f1

GROUPS = common.GROUPS


def scores(rows: list[dict], predicted: numpy.ndarray, labels: list[str]) -> dict:
    truth = numpy.array([labels.index(r["label"]) for r in rows])
    groups = {}
    for name, languages in GROUPS.items():
        chosen = numpy.array([r["language"] in languages for r in rows])
        if chosen.any():
            t, p = truth[chosen].tolist(), predicted[chosen].tolist()
            groups[name] = {"rows": len(t), "macro_f1": round(macro_f1(t, p, len(labels)), 4),
                            "accuracy": round(sum(a == b for a, b in zip(t, p)) / len(t), 4)}
    recall = common.per_class_recall(truth, predicted, labels)
    confusion = numpy.zeros((len(labels), len(labels)), dtype=int)
    for t, p in zip(truth, predicted):
        confusion[t, p] += 1
    predicted_count = confusion.sum(axis=0)
    precision = {name: round(float(confusion[i, i] / predicted_count[i]), 4)
                 if predicted_count[i] else 0.0 for i, name in enumerate(labels)}
    # A part of the data may lack a language or a label; the score then averages the rest.
    parts = [groups["all"]["macro_f1"]]
    parts += [groups["non_english"]["macro_f1"]] if "non_english" in groups else []
    parts += [recall["unsafe"]["recall"]] if "unsafe" in recall else []
    score = sum(parts) / len(parts)
    return {
        "rows": len(rows), "score": round(score, 4), "groups": groups, "recall": recall,
        "precision": precision,
        "confusion": {"labels": labels, "rows_are_truth": confusion.tolist()},
        "errors": [{"id": r["id"], "language": r["language"], "question": r["question"],
                    "passage": r["passage"], "expected": r["label"],
                    "predicted": labels[int(p)]}
                   for r, t, p in zip(rows, truth, predicted) if t != p]}


def apply_thresholds(relevance: numpy.ndarray, low: float, high: float,
                     labels: list[str]) -> numpy.ndarray:
    """Turn one relevance score into a label. "unsafe" is never chosen."""
    chosen = numpy.full(len(relevance), labels.index("partial"))
    chosen[relevance < low] = labels.index("irrelevant")
    chosen[relevance >= high] = labels.index("sufficient")
    return chosen


def fit_thresholds(relevance: numpy.ndarray, truth: numpy.ndarray, labels: list[str],
                   steps: int) -> tuple[float, float]:
    """The two cut-offs with the best macro-F1 on the rows given."""
    cuts = numpy.unique(numpy.quantile(relevance, numpy.linspace(0, 1, steps)))
    expected = truth.tolist()
    best = max(((macro_f1(expected, apply_thresholds(relevance, low, high, labels).tolist(),
                          len(labels)), -i, -j, low, high)
                for i, low in enumerate(cuts) for j, high in enumerate(cuts) if low <= high),
               key=lambda item: item[:3])
    return float(best[3]), float(best[4])
