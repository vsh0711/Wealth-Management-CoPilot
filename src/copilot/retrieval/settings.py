"""Load and validate retrieval settings."""

from dataclasses import dataclass, fields
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

RETRIEVAL_FILE = paths.CONFIG_DIR / "retrieval.toml"


@dataclass(frozen=True)
class RetrievalSettings:
    sentences_per_chunk: int
    top_k: int
    rrf_k: int
    max_tokens: int
    batch_size: int
    hinglish_min_words: int


def load_retrieval_settings(path: Path = RETRIEVAL_FILE) -> RetrievalSettings:
    raw = read_toml(path)
    expected = {f.name for f in fields(RetrievalSettings)}
    if raw.keys() != expected:
        raise ConfigError(f"missing keys {sorted(expected - raw.keys())}, "
                          f"unknown keys {sorted(raw.keys() - expected)}")
    for key, value in raw.items():
        # A fusion constant of 0 is valid: the score is then 1 / position.
        lowest = 0 if key == "rrf_k" else 1
        if not isinstance(value, int) or isinstance(value, bool) or value < lowest:
            raise ConfigError(f"{key} must be a whole number of at least {lowest}")
    return RetrievalSettings(**raw)
