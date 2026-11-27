"""Leakage scanner.

A question is rejected when, compared with a protected text, it is an exact copy, shares
five consecutive words, or overlaps in 60% of its words. The same rules apply between
splits. Close meaning (embedding similarity of 0.85 or more) is flagged for a person to
review. Training rows are checked with the same functions in the next slice.
"""

import csv
import html
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.retrieval.leakage import words

RUN_LENGTH = 5
MAX_OVERLAP = 0.6
SIMILARITY_FLAG = 0.85
GUIDE_FILE = paths.ROOT / "PinSec_STUDY_GUIDE.html"
# A guide sentence shorter than this is a label or heading, not a prompt.
MIN_REFERENCE_WORDS = 4


@dataclass(frozen=True)
class Text:
    source: str  # where it came from, for the report
    text: str
    family: str = ""  # texts of one family are expected to resemble each other
    split: str = ""


@dataclass(frozen=True)
class Finding:
    rule: str  # "exact", "word run", "word overlap" or "similar meaning"
    text: Text
    other: Text
    detail: str


def runs(tokens: list[str]) -> set[tuple[str, ...]]:
    return {tuple(tokens[i:i + RUN_LENGTH]) for i in range(len(tokens) - RUN_LENGTH + 1)}


class Corpus:
    """Protected texts, prepared once for fast comparison."""

    def __init__(self, references: Iterable[Text]):
        self.items = []
        for reference in references:
            tokens = words(reference.text)
            if tokens:
                self.items.append((reference, tuple(tokens), set(tokens), runs(tokens)))

    def check(self, candidate: Text) -> list[Finding]:
        """At most one finding per protected text: the strongest rule that applies."""
        tokens = words(candidate.text)
        own, own_runs, findings = set(tokens), runs(tokens), []
        for reference, other_tokens, other, other_runs in self.items:
            if tuple(tokens) == other_tokens:
                findings.append(Finding("exact", candidate, reference, ""))
            elif shared := own_runs & other_runs:
                findings.append(Finding("word run", candidate, reference,
                                        " ".join(sorted(shared)[0])))
            elif (len(other) >= MIN_REFERENCE_WORDS
                  and (overlap := len(own & other) / len(own | other)) >= MAX_OVERLAP):
                findings.append(Finding("word overlap", candidate, reference, f"{overlap:.0%}"))
        return findings


def use_case_texts(path: Path = paths.STARTER_PACK / "evaluation" / "candidate_use_cases.csv"
                   ) -> list[Text]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    return [Text(f"{r['case_id']} {column}", r[column]) for r in rows
            for column in ("candidate_scenario", "title")]


def retrieval_question_texts(folder: Path = paths.EVAL_DIR) -> list[Text]:
    texts = []
    for name in ("retrieval_questions.json", "retrieval_holdout.json"):
        document = json.loads((folder / name).read_text(encoding="utf-8"))
        texts += [Text(f"retrieval {q['id']}", q["question"]) for q in document["questions"]]
    return texts


def guide_texts(path: Path = GUIDE_FILE) -> list[Text]:
    """Sentences of the field guide; empty when the file is not on this machine."""
    if not path.is_file():
        return []
    markup = path.read_text(encoding="utf-8")
    markup = re.sub(r"(?s)<(style|script).*?</\1>", " ", markup)
    markup = re.sub(r"</(p|div|h\d|li|tr|td|th)>", "\n", markup)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    pieces = [p.strip() for p in re.split(r"(?<=[.?!])\s+|\n|\"|“|”", plain)]
    return [Text(f"field guide #{i}", p) for i, p in enumerate(pieces) if words(p)]


def protected_texts() -> list[Text]:
    return use_case_texts() + retrieval_question_texts() + guide_texts()


def scan_against(candidates: Iterable[Text], references: Iterable[Text]) -> list[Finding]:
    corpus = Corpus(references)
    return [f for c in candidates for f in corpus.check(c)]


def scan_between_splits(candidates: list[Text]) -> list[Finding]:
    """Compare every pair that sits in different splits."""
    findings = []
    splits = sorted({c.split for c in candidates})
    for index, split in enumerate(splits):
        others = Corpus(c for c in candidates if c.split in splits[index + 1:])
        findings += [f for c in candidates if c.split == split for f in others.check(c)]
    return findings


def calibrate(texts: list[Text], embedder, group: dict[str, str],
              quantile: float = 0.995) -> dict:
    """Find a flagging level for an embedder whose scores run high.

    `group` maps a text's source to its subject. Texts from different subjects are known
    to be unrelated, so a level above almost all of their scores marks real closeness.
    """
    vectors = embedder.encode([t.text for t in texts], "query")
    scores = vectors @ vectors.T
    unrelated, related = [], []
    for i, first in enumerate(texts):
        for j in range(i + 1, len(texts)):
            second = texts[j]
            if first.family and first.family == second.family:
                related.append(float(scores[i][j]))
            elif group[first.source] != group[second.source]:
                unrelated.append(float(scores[i][j]))
    if not unrelated:
        raise ValueError("calibration needs texts from different subjects")
    unrelated.sort()
    level = unrelated[min(len(unrelated) - 1, int(quantile * len(unrelated)))]
    return {
        "threshold": round(max(level, SIMILARITY_FLAG), 4),
        "unrelated_pairs": len(unrelated), "related_pairs": len(related),
        "related_above_threshold": round(
            sum(s >= max(level, SIMILARITY_FLAG) for s in related) / len(related), 3)
        if related else None,
    }


def similar_meaning(candidates: list[Text], references: list[Text], embedder,
                    threshold: float = SIMILARITY_FLAG, wanted=None) -> list[Finding]:
    """Flag each candidate's closest protected or other-split text when very similar.

    `wanted(candidate, other)` limits which pairs are compared.
    """
    wanted = wanted or (lambda a, b: True)
    if not candidates:
        return []
    a = embedder.encode([c.text for c in candidates], "passage")
    b = embedder.encode([r.text for r in references], "passage") if references else a[:0]
    cross = a @ a.T
    scores = a @ b.T
    findings = []
    for i, candidate in enumerate(candidates):
        best, other = -1.0, None
        for j, reference in enumerate(references):
            if wanted(candidate, reference) and float(scores[i][j]) > best:
                best, other = float(scores[i][j]), reference
        for j, second in enumerate(candidates):
            # Report each cross-split pair once, from its first member.
            if (j > i and second.split != candidate.split and wanted(candidate, second)
                    and float(cross[i][j]) > best):
                best, other = float(cross[i][j]), second
        if other is not None and best >= threshold:
            findings.append(Finding("similar meaning", candidate, other, f"{best:.2f}"))
    return findings
