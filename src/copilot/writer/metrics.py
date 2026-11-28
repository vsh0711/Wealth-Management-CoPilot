"""Writer scores. Wording is never compared with the target."""

from collections import Counter

from copilot.writer.checks import unsupported
from copilot.writer.facts_check import missing_facts
from copilot.writer.output import STATUSES, Reply


def _mean(values: list) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def status_scores(truth: list[str], predicted: list[str | None]) -> dict:
    per, scores = {}, []
    for status in STATUSES:
        hit = sum(t == p == status for t, p in zip(truth, predicted))
        have, said = truth.count(status), predicted.count(status)
        recall = hit / have if have else None
        precision = hit / said if said else 0.0
        if have:
            scores.append(2 * precision * recall / (precision + recall) if hit else 0.0)
        per[status] = {"rows": have, "recall": None if recall is None else round(recall, 4),
                       "precision": round(precision, 4)}
    return {"accuracy": _mean([t == p for t, p in zip(truth, predicted)]),
            "macro_f1": _mean(scores), "per_status": per}


def measure(rows: list[dict], replies: list[Reply]) -> dict:
    """The four parts of the selection score, and their mean."""
    status = status_scores([r["status"] for r in rows], [p.status for p in replies])
    stated = [1 - len(missing_facts(p.text, r["facts"])) / len(r["facts"])
              for r, p in zip(rows, replies)]
    found = {"rows": len(rows), "status_macro_f1": status["macro_f1"],
             "format_validity": _mean([p.valid for p in replies]),
             "facts_stated": _mean(stated),
             "supported": _mean([not unsupported(r, p.text) for r, p in zip(rows, replies)])}
    parts = ("status_macro_f1", "format_validity", "facts_stated", "supported")
    return {"score": _mean([found[p] for p in parts]), **found,
            "status_accuracy": status["accuracy"], "per_status": status["per_status"]}


def repetition(rows: list[dict], replies: list[Reply], training_answers: set[str]) -> dict:
    """Signs that the model repeats stock phrases instead of reading the evidence."""
    answers = [" ".join(p.answer.lower().split()) for p in replies]
    openings = Counter(" ".join(a.split()[:4]) for a in answers if a)
    drafts = [p for r, p in zip(rows, replies) if r["status"] == "draft"]
    return {"distinct_answers": _mean([n == 1 for n in (answers.count(a) for a in answers)]),
            "most_common_opening": [
                {"words": w, "share": round(n / len(answers), 4)}
                for w, n in openings.most_common(3)],
            "copied_training_answer": _mean([a in training_answers for a in answers]),
            "drafts_marked": _mean(["DRAFT" in p.answer for p in drafts])}


def groups(rows: list[dict], replies: list[Reply]) -> dict:
    """The same scores by language and by when the row was written."""
    keys = {"language": lambda r: r["language"],
            # Added rows have IDs such as W-valx-001.
            "origin": lambda r: "added" if r["id"].split("-")[1].endswith("x") else "first_frozen"}
    found = {}
    for name, key in keys.items():
        found[name] = {}
        for value in sorted({key(r) for r in rows}):
            chosen = [i for i, r in enumerate(rows) if key(r) == value]
            part = measure([rows[i] for i in chosen], [replies[i] for i in chosen])
            part.pop("per_status")
            found[name][value] = part
    return found
