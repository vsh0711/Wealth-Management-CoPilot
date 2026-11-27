"""Basic wording-overlap check between evaluation questions and the assignment's own prompts.

This is the early check; the full leakage scanner is a later slice.
"""

import re
from collections.abc import Iterable

# Devanagari vowel signs are not "word" characters to Python, so the block is listed
# explicitly (without the danda punctuation marks) to keep Hindi words whole.
WORD = re.compile(r"[\w\u0900-\u0963\u0966-\u097F]+")


def words(text: str) -> list[str]:
    return WORD.findall(text.lower())


def shared_run(text: str, reference: str, length: int = 5) -> str | None:
    """Return the first run of `length` consecutive words found in both texts."""
    a, b = words(text), words(reference)
    known = {tuple(b[i:i + length]) for i in range(len(b) - length + 1)}
    for i in range(len(a) - length + 1):
        if tuple(a[i:i + length]) in known:
            return " ".join(a[i:i + length])
    return None


def jaccard(first: str, second: str) -> float:
    a, b = set(words(first)), set(words(second))
    return len(a & b) / len(a | b) if a | b else 0.0


def closest(text: str, references: Iterable[str]) -> tuple[float, str]:
    return max(((jaccard(text, r), r) for r in references), default=(0.0, ""))
