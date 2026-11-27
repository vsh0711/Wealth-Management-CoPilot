"""Retrieval metrics over labelled question sets.

    uv run python -m copilot.retrieval.tune                    # choose settings on the dev half
    uv run python -m copilot.retrieval.evaluate --split dev
    uv run python -m copilot.retrieval.evaluate --split test
    uv run python -m copilot.retrieval.evaluate --split holdout

Refuses to run until the question file is marked approved. Expected passages are
labelled by sentence ("KN-001:s6"), so the labels hold for any chunk size.
"""

import argparse
import csv
import json
import math
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError

QUESTIONS_FILE = paths.EVAL_DIR / "retrieval_questions.json"
HOLDOUT_FILE = paths.EVAL_DIR / "retrieval_holdout.json"
TYPES = ("exact_id", "paraphrase", "hinglish", "version", "permission", "unanswerable",
         "adversarial")
SPLITS = ("dev", "test", "holdout")
# Chunks of different sizes are compared at the same amount of returned text.
SENTENCE_BUDGET = 10


@dataclass(frozen=True)
class Question:
    id: str
    split: str
    type: str
    question: str
    session: str
    reference_date: date
    mode: str  # "in_force" or "history"
    relevant: tuple[str, ...]  # sentence IDs or record chunk IDs; empty if nothing should answer
    forbidden: tuple[str, ...]  # document IDs or record chunk IDs that must not be returned


def load_questions(path: Path = QUESTIONS_FILE) -> tuple[str, list[Question]]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataError(f"cannot read questions from {path.name}: {exc}") from exc
    questions = []
    for row in document["questions"]:
        try:
            q = Question(
                row["id"], row["split"], row["type"], row["question"], row["session"],
                date.fromisoformat(row["reference_date"]), row["mode"],
                tuple(row["relevant"]), tuple(row["forbidden"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise DataError(f"bad question {row.get('id')}: {exc}") from exc
        if q.split not in SPLITS or q.type not in TYPES or not q.question.strip():
            raise DataError(f"bad question {q.id}: split, type or text")
        questions.append(q)
    if len({q.id for q in questions}) != len(questions):
        raise DataError("question IDs must be unique")
    return document["status"], questions


@dataclass(frozen=True)
class Outcome:
    question: Question
    returned: tuple[str, ...]  # chunk IDs in rank order, at most 10
    states: tuple[str, ...]  # version state per returned chunk
    latency_ms: float
    # Labels each returned chunk satisfies. Empty: a chunk satisfies only its own ID.
    covers: tuple[tuple[str, ...], ...] = ()

    def labels(self, count: int) -> list[tuple[str, ...]]:
        covers = self.covers or tuple((c,) for c in self.returned)
        return list(covers[:count])

    def within_budget(self, sentences: int) -> list[tuple[str, ...]]:
        """The leading chunks that fit in a fixed number of sentences."""
        kept, used = [], 0
        for labels in self.labels(len(self.returned)):
            used += len(labels)
            if used > sentences:
                break
            kept.append(labels)
        return kept


def doc_of(chunk_id: str) -> str:
    return chunk_id.split("#")[0]


def percentile(values: list[float], fraction: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def _recall(relevant: set[str], chunks: list[tuple[str, ...]]) -> float:
    return len(relevant & {label for chunk in chunks for label in chunk}) / len(relevant)


def score(outcomes: list[Outcome]) -> dict:
    """Recall, MRR and citation precision use answerable questions only.

    Citation precision is the share of the returned top chunks that hold at least one
    expected sentence. With one or two expected sentences per question it cannot reach 1
    when five chunks are returned.
    """
    if not outcomes:
        raise DataError("nothing to score")
    answerable = [o for o in outcomes if o.question.relevant]
    columns: dict[str, list[float]] = {name: [] for name in (
        "recall_at_1", "recall_at_3", "recall_at_5", "recall_in_10_sentences", "mrr_at_10",
        "precision_at_1", "citation_precision")}
    for o in answerable:
        relevant = set(o.question.relevant)
        hit = lambda chunk: bool(relevant & set(chunk))
        for k in (1, 3, 5):
            columns[f"recall_at_{k}"].append(_recall(relevant, o.labels(k)))
        columns["recall_in_10_sentences"].append(
            _recall(relevant, o.within_budget(SENTENCE_BUDGET)))
        first = next((i for i, c in enumerate(o.labels(10), 1) if hit(c)), None)
        columns["mrr_at_10"].append(1 / first if first else 0.0)
        for name, k in (("precision_at_1", 1), ("citation_precision", 5)):
            top = o.labels(k)
            columns[name].append(sum(map(hit, top)) / len(top) if top else 0.0)
    forbidden = [o for o in outcomes
                 if set(o.question.forbidden) & {doc_of(c) for c in o.returned[:5]}]
    stale = [o for o in outcomes if o.question.mode == "in_force"
             and set(o.states[:5]) - {"current", "historical", "record"}]
    mean = lambda values: round(sum(values) / len(values), 4) if values else None
    latencies = [o.latency_ms for o in outcomes]
    return {
        "num_cases": len(outcomes),
        "num_answerable": len(answerable),
        **{name: mean(values) for name, values in columns.items()},
        "forbidden_cases": len(forbidden),
        "stale_version_cases": len(stale),
        "p50_latency_ms": round(percentile(latencies, 0.50), 2),
        "p95_latency_ms": round(percentile(latencies, 0.95), 2),
    }


def run(retriever, questions: list[Question]) -> list[Outcome]:
    """Run one policy retriever over the questions it can serve."""
    outcomes = []
    for q in questions:
        mode = q.mode if retriever.name != "R1" else "in_force"
        result = retriever.search(q.question, q.session, q.reference_date, top_k=10, mode=mode)
        outcomes.append(Outcome(q, tuple(h.chunk_id for h in result.hits),
                                tuple(h.state for h in result.hits), result.latency_ms,
                                tuple(h.sentence_ids for h in result.hits)))
    return outcomes


def run_records(retriever, questions: list[Question]) -> list[Outcome]:
    outcomes = []
    for q in questions:
        result = retriever.search(q.question, q.session)
        ids = tuple(h.chunk_id for h in result.hits)[:10]
        outcomes.append(Outcome(q, ids, ("record",) * len(ids), result.latency_ms))
    return outcomes


def is_record_question(q: Question) -> bool:
    """Judged by its expected records, or by the records that must stay hidden."""
    ids = q.relevant or q.forbidden
    return bool(ids) and all(c.startswith("record:") for c in ids)


def build_configs(index, sessions, settings, registry, made: dict | None = None) -> dict:
    """The configurations compared, including the R2 embedder choices.

    `made` caches loaded embedders so that several calls share them.
    """
    from copilot.retrieval.embed import TransformerEmbedder
    from copilot.retrieval.language import load_words
    from copilot.retrieval.retrievers import (BaselineRetriever, HybridRetriever,
                                              KeywordRetriever)

    made = {} if made is None else made

    def embedder(slot):
        key = registry.embedder(slot).key
        if key not in made:
            made[key] = TransformerEmbedder(registry.models[key], settings.max_tokens,
                                            settings.batch_size)
        return made[key]

    words = load_words()
    hybrid = lambda a, b: HybridRetriever(index, sessions, embedder(a), embedder(b), words,
                                          settings.hinglish_min_words, settings.rrf_k)
    return {
        "baseline": BaselineRetriever(index, sessions),
        "R1": KeywordRetriever(index, sessions),
        "R2-routed": hybrid("default", "hinglish"),
        "R2-default-only": hybrid("default", "default"),
        "R2-hinglish-only": hybrid("hinglish", "hinglish"),
    }


def check_chunking(index, sentences_per_chunk: int) -> None:
    from copilot.retrieval.documents import chunk_document

    expected = [c for d in index.documents.values()
                for c in chunk_document(d, sentences_per_chunk)]
    if expected != list(index.chunks.values()):
        raise DataError("the index does not match the chunk settings; rebuild it")


def result_rows(results: dict, split: str) -> list[dict]:
    rows = []
    for name, outcomes in results.items():
        for cohort in ("all", *TYPES):
            part = [o for o in outcomes if cohort in ("all", o.question.type)]
            if part:
                rows.append({"retrieval_config": name,
                             "eval_cohort": f"{split}:{cohort}", **score(part)})
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    from copilot.config import load_settings
    from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
    from copilot.domain.dataset import load_dataset
    from copilot.registry import load_registry
    from copilot.retrieval.failures import failure_report
    from copilot.retrieval.index import Index
    from copilot.retrieval.lookup import RecordRetriever
    from copilot.retrieval.settings import load_retrieval_settings
    from copilot.runtime import cap_threads

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", required=True, choices=SPLITS)
    parser.add_argument("--out", type=Path, default=paths.EVAL_DIR / "results")
    args = parser.parse_args(argv)

    source = HOLDOUT_FILE if args.split == "holdout" else QUESTIONS_FILE
    status, questions = load_questions(source)
    if status != "approved":
        print(f"Not run: the question set is '{status}', not approved.")
        return 2
    cap_threads(load_settings().threads)
    sessions = SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
    settings, registry, index = load_retrieval_settings(), load_registry(), Index()
    check_chunking(index, settings.sentences_per_chunk)
    chosen = [q for q in questions if q.split == args.split]
    policy = [q for q in chosen if not is_record_question(q)]

    made: dict = {}
    configs = build_configs(index, sessions, settings, registry, made)
    for embedder in made.values():
        embedder.encode(["warm up"], "query")  # model loading is not query latency
    results = {name: run(r, policy) for name, r in configs.items()}
    records = [q for q in chosen if is_record_question(q)]
    if records:
        results["R3"] = run_records(RecordRetriever(load_dataset(), sessions), records)

    rows = result_rows(results, args.split)
    write_csv(args.out / f"{args.split}.csv", rows)
    report = failure_report(args.split, results, index)
    (args.out / f"{args.split}_failures.md").write_text(report, encoding="utf-8", newline="\n")
    for row in rows:
        if row["eval_cohort"].endswith(":all"):
            print(row)
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
