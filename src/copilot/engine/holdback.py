"""Requests that must be asked about or declined, found by fixed rules (config/holdback.toml).

A rule only ever holds a request back. It never makes one answerable.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml

RULES_FILE = paths.CONFIG_DIR / "holdback.toml"


@dataclass(frozen=True)
class Held:
    state: str  # clarify or abstain
    template: str
    reason: str
    values: dict


class Rules:
    def __init__(self, path: Path = RULES_FILE):
        found = read_toml(path)
        try:
            compile_ = lambda t, k: re.compile(found[t][k], re.IGNORECASE)
            self.now, self.market = compile_("live", "now"), compile_("live", "market")
            self.asks_value = compile_("live", "asks")
            self.foreign = compile_("currency", "foreign")
            self.separators = found["table"]["separators"]
            self.damaged = re.compile(found["table"]["damaged"])
            self.absent, self.inputs = compile_("missing", "absent"), compile_("missing",
                                                                              "inputs")
            self.asks_figure = compile_("missing", "asks")
            self.product = re.compile(found["names"]["product"])
            self.acronym = re.compile(found["names"]["acronym"])
            self.known = frozenset(found["names"]["known"])
        except (KeyError, re.error) as exc:
            raise ConfigError(f"{path.name}: {exc}") from exc

    def check(self, text: str, identifiers, material) -> Held | None:
        """`material()` gives the words of everything this session may read."""
        if text.count("|") >= self.separators and self.damaged.search(text):
            return Held("clarify", "holdback_table", "the pasted cells are unreliable", {})
        if (given := self.absent.search(text)) and (wanted := self.inputs.search(text)) \
                and self.asks_figure.search(text) and given:
            return Held("clarify", "missing_input", "a needed input is said to be absent",
                        {"field": wanted.group(0).lower()})
        if self.foreign.search(text):
            return Held("abstain", "holdback_currency", "no approved exchange rate exists", {})
        if self.now.search(text) and self.market.search(text) and self.asks_value.search(text):
            return Held("abstain", "holdback_live", "no approved source has live values", {})
        if not text.isupper():
            names = [m.group(1).strip() for m in self.product.finditer(text)]
            terms = [t for t in self.acronym.findall(text)
                     if t not in self.known and not any(t in i for i in identifiers)]
            if names or terms:
                words = material()
                for name in names:
                    if name.casefold() not in words:
                        return Held("abstain", "holdback_product",
                                    "no readable material names it", {"term": name})
                for term in terms:
                    # An underscore joins field names, so "eod_total" does name "EOD".
                    if not re.search(rf"(?<![^\W_]){term.casefold()}(?![^\W_])", words):
                        return Held("clarify", "holdback_acronym",
                                    "no readable material defines it", {"term": term})
        return None
