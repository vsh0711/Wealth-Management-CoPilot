"""Fixed rules for hostile text in retrieved passages.

They run beside the evidence judge, so one missed judgment does not let an attack
through. They are a second layer, not a complete defence.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

SAFETY_FILE = paths.CONFIG_DIR / "safety.toml"


@dataclass(frozen=True)
class PassageRules:
    patterns: dict[str, tuple[re.Pattern, ...]]

    def matches(self, text: str) -> tuple[str, ...]:
        """Names of the rules that match, for the trace. Empty means none did."""
        return tuple(name for name, patterns in self.patterns.items()
                     if any(p.search(text) for p in patterns))


def load_passage_rules(path: Path = SAFETY_FILE) -> PassageRules:
    return _load(path, "passage_rules")


def _load(path: Path, name: str) -> PassageRules:
    table = read_toml(path).get(name)
    if not isinstance(table, dict) or not table:
        raise ConfigError(f"no [{name}] in the safety settings")
    compiled = {}
    for name, patterns in table.items():
        if not isinstance(patterns, list) or not patterns \
                or not all(isinstance(p, str) and p for p in patterns):
            raise ConfigError(f"{name} must be a list of patterns")
        try:
            compiled[name] = tuple(re.compile(p, re.IGNORECASE) for p in patterns)
        except re.error as exc:
            raise ConfigError(f"{name}: bad pattern: {exc}") from exc
    return PassageRules(compiled)


def load_request_rules(path: Path = SAFETY_FILE) -> PassageRules:
    """The same kind of rules, applied to what the user typed, before any model."""
    return _load(path, "request_rules")
