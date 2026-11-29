"""Two reasons to say "not enough evidence" before the writer is asked.

Both apply only to a request with no named record and no computed figure, and both are off at
zero (`[fixes]` in config/runtime.toml; compared under config/abstain_fix.toml).
"""

import re

from copilot.engine.evidence import correct
from copilot.retrieval.retrievers import STOPWORDS

WORD = re.compile(r"[a-z]{2,}")  # English words; other scripts are not counted


def content_words(text: str) -> set[str]:
    return {w for w in WORD.findall(text.lower()) if w not in STOPWORDS}


def sure(passages: list, confidence: float) -> bool:
    """Whether the judge called a passage sufficient with at least this confidence."""
    return any(p.label == "sufficient" and p.confidence >= confidence for p in passages)


def covered(question: str, passages: list, vocabulary) -> float | None:
    """The share of the question's content words found in the passages, after the same
    spelling correction as search. None when the question has no such word."""
    asked = content_words(correct(question, vocabulary))
    if not asked:
        return None
    shown = content_words(" ".join(f"{p.hit.title} {p.hit.text}" for p in passages))
    return len(asked & shown) / len(asked)


def reason(question: str, passages: list, vocabulary, sure_passage: float,
           word_cover: float) -> str | None:
    """Why to decline, or None to go on to the writer."""
    if sure_passage and not sure(passages, sure_passage):
        return "no passage is judged sufficient with enough confidence"
    if word_cover:
        share = covered(question, passages, vocabulary)
        if share is not None and share < word_cover:
            return "too few of the question's words appear in the passages"
    return None
