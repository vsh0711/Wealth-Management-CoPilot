"""Scores for the router's four labels, computed from raw outputs (logits)."""

import numpy

from copilot.training.tasks import macro_f1

NON_ENGLISH = ("hl", "hi")
GROUPS = {"all": ("en", "hl", "hi"), "en": ("en",), "hl": ("hl",), "hi": ("hi",),
          "non_english": NON_ENGLISH}
TEMPERATURES = numpy.exp(numpy.linspace(numpy.log(0.05), numpy.log(20.0), 241))


def softmax(logits: numpy.ndarray, temperature: float = 1.0) -> numpy.ndarray:
    scaled = logits / temperature
    scaled = scaled - scaled.max(axis=1, keepdims=True)
    raised = numpy.exp(scaled)
    return raised / raised.sum(axis=1, keepdims=True)


def log_loss(logits: numpy.ndarray, truth: numpy.ndarray, temperature: float = 1.0) -> float:
    chosen = softmax(logits, temperature)[numpy.arange(len(truth)), truth]
    return float(-numpy.log(numpy.clip(chosen, 1e-12, None)).mean())


def fit_temperature(logits: numpy.ndarray, truth: numpy.ndarray) -> float:
    """The single divisor that makes confidence match outcomes best (lowest log loss)."""
    return float(min(TEMPERATURES, key=lambda t: log_loss(logits, truth, t)))


def expected_calibration_error(probabilities: numpy.ndarray, truth: numpy.ndarray,
                               bins: int) -> float:
    """Average gap between confidence and accuracy, weighted by rows per confidence bin."""
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == truth
    index = numpy.minimum((confidence * bins).astype(int), bins - 1)
    return float(sum(
        abs(confidence[index == b].mean() - correct[index == b].mean()) * (index == b).mean()
        for b in range(bins) if (index == b).any()))


def group_scores(rows: list[dict], truth: dict, predicted: dict, labels: dict) -> dict:
    found = {}
    for group, languages in GROUPS.items():
        chosen = [i for i, r in enumerate(rows) if r["language"] in languages]
        if not chosen:
            continue
        heads = {}
        for head, values in labels.items():
            t = [int(truth[head][i]) for i in chosen]
            p = [int(predicted[head][i]) for i in chosen]
            heads[head] = {
                "macro_f1": round(macro_f1(t, p, len(values)), 4),
                "accuracy": round(sum(a == b for a, b in zip(t, p)) / len(t), 4)}
        found[group] = {"rows": len(chosen), "heads": heads, "mean_macro_f1": round(
            sum(h["macro_f1"] for h in heads.values()) / len(heads), 4)}
    return found


def per_class_recall(truth: numpy.ndarray, predicted: numpy.ndarray, values: list[str]) -> dict:
    found = {}
    for number, name in enumerate(values):
        mask = truth == number
        if mask.any():
            found[name] = {"rows": int(mask.sum()),
                           "recall": round(float((predicted[mask] == number).mean()), 4)}
    return found


def selection_score(groups: dict) -> float:
    return round((groups["all"]["mean_macro_f1"]
                  + groups["non_english"]["heads"]["intent"]["macro_f1"]) / 2, 4)


def evaluate(rows: list[dict], logits: dict, labels: dict, bins: int) -> dict:
    """`labels` maps each head to its ordered label names; `logits` to rows x labels."""
    truth = {h: numpy.array([v.index(r[h]) for r in rows]) for h, v in labels.items()}
    predicted = {h: logits[h].argmax(axis=1) for h in labels}
    groups = group_scores(rows, truth, predicted, labels)
    calibration = {}
    for head in labels:
        temperature = fit_temperature(logits[head], truth[head])
        calibration[head] = {
            "temperature": round(temperature, 4),
            "ece_before": round(expected_calibration_error(
                softmax(logits[head]), truth[head], bins), 4),
            "ece_after": round(expected_calibration_error(
                softmax(logits[head], temperature), truth[head], bins), 4),
            "log_loss_before": round(log_loss(logits[head], truth[head]), 4),
            "log_loss_after": round(log_loss(logits[head], truth[head], temperature), 4)}
    confidence = {h: softmax(logits[h], calibration[h]["temperature"]).max(axis=1)
                  for h in labels}
    errors = [
        {"id": row["id"], "text": row["text"], "language": row["language"], "label": head,
         "expected": row[head], "predicted": values[predicted[head][i]],
         "confidence": round(float(confidence[head][i]), 4)}
        for i, row in enumerate(rows) for head, values in labels.items()
        if predicted[head][i] != truth[head][i]]
    size = len(labels["intent"])
    confusion = numpy.zeros((size, size), dtype=int)
    for t, p in zip(truth["intent"], predicted["intent"]):
        confusion[t, p] += 1
    return {
        "rows": len(rows), "score": selection_score(groups), "groups": groups,
        "risk_recall": per_class_recall(truth["risk"], predicted["risk"], labels["risk"]),
        "calibration": calibration,
        "intent_confusion": {"labels": labels["intent"], "rows_are_truth": confusion.tolist()},
        "errors": errors}
