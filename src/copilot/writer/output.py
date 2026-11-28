"""Read a writer reply: a status line, then the answer and optional parts."""

from dataclasses import dataclass

STATUSES = ("answered", "clarify", "abstain", "refuse", "draft")
PARTS = ("answer", "assumptions", "calculation")


@dataclass(frozen=True)
class Reply:
    status: str | None  # None when no known status could be read
    answer: str
    assumptions: str
    calculation: str
    valid: bool  # the whole reply follows the layout

    @property
    def text(self) -> str:
        return " ".join(p for p in (self.answer, self.assumptions, self.calculation) if p)


def parse(raw: str) -> Reply:
    lines = [line.strip() for line in raw.strip().splitlines() if line.strip()]
    status, valid = None, bool(lines)
    parts: dict[str, str] = {}
    for number, line in enumerate(lines):
        key, separator, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if number == 0 and separator and key == "status" and value.lower() in STATUSES:
            status = value.lower()
        elif number > 0 and separator and key in PARTS and key not in parts and value:
            parts[key] = value
        else:
            valid = False
    valid = valid and status is not None and "answer" in parts
    # A badly laid out reply is still read for its content.
    answer = parts.get("answer", "" if valid else " ".join(lines))
    return Reply(status, answer, parts.get("assumptions", ""), parts.get("calculation", ""), valid)
