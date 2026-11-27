"""Decide whether a question should use the Hinglish embedder."""

import re
from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError

WORDS_FILE = paths.CONFIG_DIR / "hinglish_words.txt"
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
# A word, not part of an identifier such as "KA-12".
WORD = re.compile(r"(?<![\w-])[a-z]+(?![\w-])")


@dataclass(frozen=True)
class Detection:
    hinglish: bool
    reason: str  # recorded in the trace


def load_words(path: Path = WORDS_FILE) -> frozenset[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    words = frozenset(l.strip().lower() for l in lines if l.strip() and not l.startswith("#"))
    if not words:
        raise ConfigError(f"{path} lists no words")
    return words


def detect(text: str, words: frozenset[str], min_words: int) -> Detection:
    if DEVANAGARI.search(text):
        return Detection(True, "devanagari script")
    found = sorted(set(WORD.findall(text.lower())) & words)
    if len(found) >= min_words:
        return Detection(True, f"hinglish words: {', '.join(found)}")
    return Detection(False, f"{len(found)} hinglish word(s), below {min_words}")
