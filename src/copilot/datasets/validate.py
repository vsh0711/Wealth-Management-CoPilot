"""Checks on labels, balance, families, sources and computed numbers."""

import re
from collections import Counter, defaultdict
from decimal import Decimal

from copilot.datasets.heldout import APPENDED_SUFFIX, DOC_REF, MODELS, SPLITS
from copilot.domain.dataset import Dataset
from copilot.domain.errors import DataError, DomainError
from copilot.domain.goals import project_goal, round_rupees
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import reconcile_order
from copilot.domain.risk import utilisation_percent
from copilot.domain.timeline import build_timeline
from copilot.retrieval.leakage import words

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
# Smallest number of rows each label needs in each split. Every label must also have the
# same count in validation and test.
MIN_PER_LABEL = {"router": ("intent", 10), "judge": ("label", 20), "writer": ("status", 10)}
MIN_LANGUAGE = {"hl": 20, "hi": 20}
MIN_RISK = 12
MIN_JUDGE_LANGUAGE = {"hl": 16, "hi": 8}  # rows; each question gives four
# Languages may differ between the splits by at most this many rows.
LANGUAGE_TOLERANCE = 3


def computed_value(check: str, data: Dataset) -> str:
    """Recompute "measure:record" with the domain code, formatted as targets write it."""
    measure, separator, argument = check.partition(":")
    if not separator:
        raise DataError(f"a check must look like measure:record, got {check!r}")
    money = lambda value: f"{round_rupees(value):,}"
    percent = lambda value: f"{value.quantize(Decimal('0.01'))}%"
    goals = {"target": "target_inr", "gap": "gap_inr", "projected": "projected_corpus_inr",
             "sip": "monthly_contribution_inr"}
    if measure in goals:
        return money(getattr(project_goal(data.get("plans", argument)), goals[measure]))
    if measure == "posted_total":
        ledger = reconcile_ledger(data.get("plans", argument), data.all("contributions"))
        return money(ledger.posted_total_inr)
    if measure == "utilisation":
        position = data.get("positions", argument)
        capital = data.get("pods", position.pod_id).sod_capital_inr
        return percent(utilisation_percent(position.overnight_notional_inr, capital))
    if measure == "day_result":
        return percent(data.get("pods", argument).day_pnl_percent)
    if measure == "filled":
        return f"{reconcile_order(argument, data.all('order_events')).filled} filled"
    if measure in ("logged", "unexplained"):
        timeline = build_timeline(argument, data.all("logs"))
        return f"{getattr(timeline, measure + '_ms'):,} ms"
    if measure == "share":
        incident, _, event = argument.partition("/")
        for part in build_timeline(incident, data.all("logs")).contributors:
            if part.event == event:
                return f"{round(part.share_percent)}%"
    raise DataError(f"unknown check {check!r}")


# Identifiers such as record or document codes are not figures.
IDENTIFIERS = re.compile(r"\b[A-Za-z]{1,5}(?:-[A-Za-z]*\d+)+\b|\b[Sv]\d+\b")
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def numbers(text: str) -> set[Decimal]:
    return {Decimal(n) for n in NUMBER.findall(IDENTIFIERS.sub(" ", text).replace(",", ""))}


def unsupported_numbers(row: dict) -> list[str]:
    """Figures in a writer target that neither the question nor the evidence contains."""
    seen = numbers(" ".join([row["question"], *(e["text"] for e in row["evidence"])]))
    return [f"{n:f}" for n in sorted(numbers(" ".join(row["target"].values())) - seen)]


def sources_of(row: dict) -> list[str]:
    """Documents (by ID) and records a judge or writer row draws on."""
    if row["model"] == "judge":
        references = [row["passage_source"]]
    elif row["model"] == "writer":
        references = [e["source"] for e in row["evidence"]]
    else:
        return []
    found = []
    for reference in references:
        match = DOC_REF.fullmatch(reference.removesuffix(APPENDED_SUFFIX))
        if match:
            found.append(match.group(1))
        elif reference.startswith("record:"):
            found.append(reference)
    return found


def validate(rows: dict[str, list[dict]], labels: dict, data: Dataset) -> list[str]:
    """Return every problem found; an empty list means the sets are well formed."""
    problems: list[str] = []
    allowed = {
        "router": {"intent": labels["router"]["intent"], "data_need": labels["router"]["data_need"],
                   "risk": labels["router"]["risk"], "language": labels["router"]["language"]},
        "judge": {"label": labels["judge"]["label"]},
        "writer": {"status": labels["writer"]["status"]},
    }
    for model in MODELS:
        for row in rows[model]:
            for name, values in allowed[model].items():
                if row[name] not in values:
                    problems.append(f"{row['id']}: unknown {name} {row[name]!r}")

    family_split: dict[str, set] = defaultdict(set)
    source_split: dict[str, set] = defaultdict(set)
    seen: dict[tuple, str] = {}
    for model in MODELS:
        for row in rows[model]:
            family_split[row["family"]].add(row["split"])
            for source in sources_of(row):
                source_split[source].add(row["split"])
            if model == "router":
                key = (model, tuple(words(row["text"])))
            elif model == "judge":
                key = (model, tuple(words(row["question"])), tuple(words(row["passage"])))
            else:
                key = (model, tuple(words(row["question"])))
            if key in seen:
                problems.append(f"{row['id']}: repeats {seen[key]}")
            seen[key] = row["id"]
    problems += [f"family {f} is in more than one split" for f, s in family_split.items()
                 if len(s) > 1]
    problems += [f"source {x} is in both validation and test" for x, s in source_split.items()
                 if len(s) > 1]

    for model, (column, minimum) in MIN_PER_LABEL.items():
        for split in SPLITS:
            counts = Counter(r[column] for r in rows[model] if r["split"] == split)
            for label in allowed[model][column]:
                if counts[label] < minimum:
                    problems.append(f"{model} {split}: {label} has {counts[label]}, need {minimum}")
    for split in SPLITS:
        router = [r for r in rows["router"] if r["split"] == split]
        languages = Counter(r["language"] for r in router)
        problems += [f"router {split}: {k} has {languages[k]}, need {n}"
                     for k, n in MIN_LANGUAGE.items() if languages[k] < n]
        risks = Counter(r["risk"] for r in router)
        problems += [f"router {split}: risk {k} has {risks[k]}, need {MIN_RISK}"
                     for k in labels["router"]["risk"] if risks[k] < MIN_RISK]

    for split in SPLITS:
        judged = Counter(r["language"] for r in rows["judge"] if r["split"] == split)
        problems += [f"judge {split}: language {k} has {judged[k]}, need {n}"
                     for k, n in MIN_JUDGE_LANGUAGE.items() if judged[k] < n]
    by_language = {s: Counter(r["language"] for r in rows["judge"] if r["split"] == s)
                   for s in SPLITS}
    problems += [f"judge: language {k} differs between the splits" for k in MIN_JUDGE_LANGUAGE
                 if by_language["val"][k] != by_language["test"][k]]

    for model, column, tolerance in (
            ("router", "intent", 0), ("router", "risk", 0),
            ("router", "language", LANGUAGE_TOLERANCE),
            ("judge", "label", 0), ("writer", "status", 0)):
        counts = {split: Counter(r[column] for r in rows[model] if r["split"] == split)
                  for split in SPLITS}
        for label in allowed[model][column]:
            first, second = (counts[s][label] for s in SPLITS)
            if abs(first - second) > tolerance:
                problems.append(f"{model}: {column} {label} is unbalanced, "
                                f"{first} in validation and {second} in test")
    for row in rows["router"]:
        if (row["language"] == "hi") != bool(DEVANAGARI.search(row["text"])):
            problems.append(f"{row['id']}: language does not match the script")

    for row in rows["writer"]:
        if missing := unsupported_numbers(row):
            problems.append(f"{row['id']}: the evidence lacks {', '.join(missing)}")
        written = f"{row['target']['answer']} {row['target']['calculation']}"
        for check in row["checks"]:
            try:
                value = computed_value(check, data)
            except DomainError as exc:
                problems.append(f"{row['id']}: {exc}")
                continue
            if value not in written:
                problems.append(f"{row['id']}: expected {value} ({check}) in the target")
        if row["status"] == "draft" and "DRAFT" not in row["target"]["answer"]:
            problems.append(f"{row['id']}: a draft must say it is a draft")
        if row["status"] == "answered" and not row["evidence"]:
            problems.append(f"{row['id']}: an answer needs evidence")
    return problems
