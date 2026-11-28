"""Read the compact source files of the validation and test sets into full rows."""

import re
from dataclasses import fields, is_dataclass
from decimal import Decimal
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain import facts
from copilot.domain.dataset import Dataset, load_dataset
from copilot.domain.errors import DataError
from copilot.domain.goals import project_goal
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import reconcile_order
from copilot.domain.risk import Limit, check_limit, utilisation_percent
from copilot.domain.timeline import build_timeline
from copilot.retrieval.documents import Document, load_corpus, split_sentences
from copilot.retrieval.language import detect, load_words

HELDOUT_DIR = paths.ROOT / "data" / "heldout"
SOURCE_DIR = HELDOUT_DIR / "source"
LABELS_FILE = paths.CONFIG_DIR / "labels.toml"
MODELS = ("router", "judge", "writer")
SPLITS = ("val", "test")
INVENTED = "invented"
APPENDED = " ++ "  # a real passage followed by invented text
APPENDED_SUFFIX = "+invented"
DOC_REF = re.compile(r"(KN-\d{3}):(\d+)(?:-(\d+))?")
RECORD_REF = re.compile(r"record:([a-z_]+)/(\S+)")
# computed:<measure>:<record or document>[@<limit percent>/<document that sets it>]
COMPUTED_REF = re.compile(r"computed:([a-z_]+):([^@\s]+)(?:@(-?[\d.]+)/(\S+))?")


def load_labels(path: Path = LABELS_FILE) -> dict:
    return read_toml(path)


def _blocks(path: Path):
    """Yield (header fields, [(line number, key, value)]) for each "@" block."""
    header, body = None, []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("@"):
            if header is not None:
                yield header, body
            header, body = [part.strip() for part in line[1:].split("|")], []
            continue
        key, separator, value = line.partition(":")
        if header is None or not separator or not value.strip():
            raise DataError(f"{path.name}:{number}: expected 'key: value' inside a block")
        body.append((number, key.strip(), value.strip()))
    if header is not None:
        yield header, body


def resolve(reference: str, corpus: dict[str, Document], data: Dataset) -> str:
    """The text behind "KN-001:2-3" or "record:plans/<id>"."""
    document = DOC_REF.fullmatch(reference)
    if document:
        doc_id, first, last = document.groups()
        if doc_id not in corpus:
            raise DataError(f"unknown document in {reference}")
        sentences = split_sentences(corpus[doc_id].body)
        start, end = int(first), int(last or first)
        if not 1 <= start <= end <= len(sentences):
            raise DataError(f"{reference}: {doc_id} has {len(sentences)} sentences")
        return " ".join(sentences[start - 1:end])
    computed = COMPUTED_REF.fullmatch(reference)
    if computed:
        return computed_fact(reference, *computed.groups(), corpus, data)
    record = RECORD_REF.fullmatch(reference)
    if record:
        collection, record_id = record.groups()
        if collection not in data.tables:
            raise DataError(f"unknown record collection in {reference}")
        return describe_record(data.get(collection, record_id))
    raise DataError(f"unreadable reference: {reference}")


def computed_fact(reference: str, measure: str, subject: str, level: str | None,
                  source: str | None, corpus: dict[str, Document], data: Dataset) -> str:
    """Run the domain calculators and write the result as an evidence sentence."""
    goals = {"target": facts.goal_target, "projected": facts.goal_projected,
             "monthly": facts.goal_monthly}
    if measure in goals:
        plan = data.get("plans", subject)
        return goals[measure](plan, project_goal(plan))
    if measure == "ledger":
        return facts.ledger(reconcile_ledger(data.get("plans", subject),
                                             data.all("contributions")))
    if measure in ("carry", "day"):
        if level is None:
            raise DataError(f"{reference}: a limit and its document are required")
        limit = Limit(Decimal(level), ">" if measure == "carry" else "<=", source)
        if measure == "day":
            return facts.day_result(subject, check_limit(
                data.get("pods", subject).day_pnl_percent, limit))
        position = data.get("positions", subject)
        capital = data.get("pods", position.pod_id).sod_capital_inr
        used = utilisation_percent(position.overnight_notional_inr, capital)
        return facts.carry(subject, position.overnight_notional_inr, capital, used,
                           check_limit(used, limit))
    if measure == "order":
        events = data.all("order_events")
        return facts.order(reconcile_order(subject, events), events)
    if measure == "timing":
        return facts.timing(build_timeline(subject, data.all("logs")))
    if measure == "effective":
        if subject not in corpus:
            raise DataError(f"unknown document in {reference}")
        return facts.effective_from(subject, corpus[subject].effective_date)
    raise DataError(f"unknown computed measure in {reference}")


def describe_record(record) -> str:
    assert is_dataclass(record)
    parts = []
    for field in fields(record):
        value = getattr(record, field.name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        elif isinstance(value, tuple):
            value = ", ".join(value)
        parts.append(f"{field.name}={'missing' if value is None else value}")
    return "; ".join(parts)


def parse_router(path: Path) -> list[dict]:
    rows = []
    for header, body in _blocks(path):
        if len(header) != 5:
            raise DataError(f"{path.name}: block header needs 5 parts: {header}")
        family, split, intent, data_need, risk = header
        for _, language, text in body:
            rows.append({"model": "router", "split": split, "family": family,
                         "language": language, "intent": intent, "data_need": data_need,
                         "risk": risk, "text": text})
    return rows


def language_of(text: str) -> str:
    """"hi" for Devanagari, "hl" for Hindi words in Latin letters, otherwise "en"."""
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    return "hl" if detect(text, load_words(), 2).hinglish else "en"


def parse_judge(path: Path, corpus, data) -> list[dict]:
    rows = []
    for header, body in _blocks(path):
        if len(header) != 2:
            raise DataError(f"{path.name}: block header needs family and split: {header}")
        family, split = header
        questions = [v for _, k, v in body if k == "q"]
        if len(questions) != 1:
            raise DataError(f"{path.name}: family {family} needs exactly one question")
        for number, label, value in body:
            if label == "q":
                continue
            if APPENDED in value:
                reference, addition = (part.strip() for part in value.split(APPENDED, 1))
                if label != "unsafe":
                    raise DataError(f"{path.name}:{number}: only an unsafe passage adds to a real one")
                passage = f"{resolve(reference, corpus, data)} {addition}"
                source = reference + APPENDED_SUFFIX
            elif DOC_REF.fullmatch(value):
                passage, source = resolve(value, corpus, data), value
            else:
                if label == "sufficient":
                    raise DataError(f"{path.name}:{number}: a sufficient passage must be real")
                passage, source = value, INVENTED
            rows.append({"model": "judge", "split": split, "family": family, "label": label,
                         "question": questions[0], "passage": passage,
                         "passage_source": source,
                         "language": language_of(questions[0])})
    return rows


def parse_writer(path: Path, corpus, data) -> list[dict]:
    rows = []
    for header, body in _blocks(path):
        if len(header) != 3:
            raise DataError(f"{path.name}: block header needs split, status, family: {header}")
        split, status, family = header
        values = {}
        for number, key, value in body:
            if key not in "qeasck" or len(key) != 1 or key in values:
                raise DataError(f"{path.name}:{number}: unknown or repeated key {key!r}")
            values[key] = value
        if not {"q", "e", "a"} <= values.keys():
            raise DataError(f"{path.name}: family {family} needs q, e and a")
        references = [] if values["e"] == "-" else values["e"].split()
        rows.append({
            "model": "writer", "split": split, "family": family, "status": status,
            "question": values["q"],
            "evidence": [{"source": r, "text": resolve(r, corpus, data)} for r in references],
            "target": {"answer": values["a"], "assumptions": values.get("s", ""),
                       "calculation": values.get("c", "")},
            "checks": values.get("k", "").split(),
        })
    return rows


def load_rows(source: Path = SOURCE_DIR) -> dict[str, list[dict]]:
    corpus, data = load_corpus(), load_dataset()
    rows = {"router": parse_router(source / "router.txt"),
            "judge": parse_judge(source / "judge.txt", corpus, data),
            "writer": parse_writer(source / "writer.txt", corpus, data)}
    prefixes = {"router": "R", "judge": "J", "writer": "W"}
    for model, items in rows.items():
        counters = dict.fromkeys(SPLITS, 0)
        for row in items:
            if row["split"] not in counters:
                raise DataError(f"{model}: split must be val or test, got {row['split']!r}")
            counters[row["split"]] += 1
            row["id"] = f"{prefixes[model]}-{row['split']}-{counters[row['split']]:03d}"
    return rows


def question_text(row: dict) -> str:
    """The text a user would type, which is what leakage is about."""
    return row["text"] if row["model"] == "router" else row["question"]
