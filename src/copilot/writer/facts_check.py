"""Key facts: what a good answer must say, matched without requiring exact wording.

A fact list is groups separated by ";". Every group is expected. Inside a group, "|"
separates wordings of which any one is enough.
"""

import re

from copilot.domain.errors import DataError


def parse_facts(line: str) -> list[list[str]]:
    groups = [[w.strip() for w in group.split("|")] for group in line.split(" ; ")]
    if not line.strip() or any(not w for g in groups for w in g):
        raise DataError(f"empty key fact in {line!r}")
    return groups


def says(text: str, wording: str) -> bool:
    """Whether `wording` occurs, without matching inside another word or number."""
    pattern = re.escape(wording.casefold())
    if wording[0].isalnum():
        pattern = r"(?<![a-z0-9])" + pattern
    if wording[0].isdigit():
        pattern = r"(?<![0-9][.,])(?<!-)" + pattern
    if wording[-1].isdigit():
        pattern += r"(?![0-9]|[.,][0-9])"
    elif wording.isalpha() and len(wording) <= 3:
        pattern += r"(?![a-z])"
    return re.search(pattern, text.casefold()) is not None


def missing_facts(text: str, groups: list[list[str]]) -> list[str]:
    return ["|".join(g) for g in groups if not any(says(text, w) for w in g)]
