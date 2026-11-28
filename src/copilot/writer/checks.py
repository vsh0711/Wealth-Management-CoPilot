"""Code checks on a reply: unsupported figures, citations and the safe fallback."""

import re

from copilot.datasets.validate import IDENTIFIERS, numbers
from copilot.domain import facts
from copilot.writer.output import Reply

WORD = re.compile(r"[a-z]{4,}")
COMMON = frozenset("this that with from have will your which please about there their them "
                   "been being were what when does into only than then also must".split())


def _identifiers(text: str) -> set[str]:
    return {found.upper() for found in IDENTIFIERS.findall(text)}


def unsupported(row: dict, text: str) -> list[str]:
    """Figures and identifiers in a reply that neither the question nor the evidence holds.

    The document and record IDs behind the evidence count as known. This does not catch a
    correct figure used for the wrong thing, or a false statement without figures.
    """
    shown = " ".join([row["question"], *(e["text"] for e in row["evidence"])])
    sources = " ".join(e["source"].replace("/", " ") for e in row["evidence"])
    bad_ids = _identifiers(text) - _identifiers(f"{shown} {sources}")
    bad_numbers = numbers(text) - numbers(shown)
    return sorted(bad_ids) + [f"{n:f}" for n in sorted(bad_numbers)]


def _content(text: str) -> set[str]:
    return set(WORD.findall(text.lower())) - COMMON


def citations(evidence: list[dict], text: str, min_overlap: float) -> list[str]:
    """Sources of the passages a reply draws on: a shared figure, identifier or enough words."""
    said_words, said_numbers, said_ids = _content(text), numbers(text), _identifiers(text)
    cited = []
    for item in evidence:
        passage = item["text"]
        shared = said_words & _content(passage)
        if (said_numbers & numbers(passage) or said_ids & _identifiers(passage)
                or (said_words and len(shared) / len(said_words) >= min_overlap)):
            cited.append(item["source"])
    return cited


def with_fallback(row: dict, reply: Reply, message: str) -> tuple[Reply, str | None]:
    """The reply, or a fixed safe one when it is badly laid out or states unknown figures."""
    if not reply.valid:
        reason = "layout"
    elif unsupported(row, reply.text):
        reason = "unsupported"
    else:
        return reply, None
    computed = [e["text"] for e in row["evidence"] if e["text"].startswith(facts.PREFIX)]
    return Reply("abstain", " ".join([message, *computed]), "", "", True), reason
