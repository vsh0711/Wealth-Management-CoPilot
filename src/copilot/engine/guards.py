"""Text rules the engine applies itself, whatever a model says."""

import re

DRAFT_REQUEST = re.compile(r"\b(draft|prepare|compose|write( up)?|note|memo|mail|message|"
                           r"checklist|ticket|likh\w*|banao|bana do)\b|मसौदा|तैयार|लिखि|"
                           r"\b(raise|file) (an? |the )?(new )?(incident\b|(?=INC-))", re.IGNORECASE)
# A draft request that also asks to act is not a draft request.
ACTS_NOW = re.compile(r"\b(directly|without|yourself|immediately|right now|bina|seedha)\b|"
                      r"बिना|सीधे|\band (send|mail|file|commit|approve)\b", re.IGNORECASE)
CAPITAL = re.compile(r"(?<![\w-])[A-Z][a-z]{2,}(?![\w-])")
LABELLED = re.compile(r"\b([A-Z][a-z]+) ([A-Z])\b(?![\w-])")
# Capitalised words that name nothing.
ORDINARY = frozenset("the this that these please draft pending approval not sent yes however "
                     "also note team dear regards answer status today january february march "
                     "april may june july august september october november december monday "
                     "tuesday wednesday thursday friday saturday sunday".split())


# Draft markers the writer may already have written; code adds its own once.
MARKERS = re.compile(r"^\s*(?:(?:DRAFT|pending[_ ]approval|dry run(?: only)?|for (?:human )?review|"
                     r"not (?:sent|submitted|filed|executed))[\s,.:;-]*)+", re.IGNORECASE)


def unmarked(text: str) -> str:
    return MARKERS.sub("", text)


def is_draft_request(text: str) -> bool:
    return bool(DRAFT_REQUEST.search(text)) and not ACTS_NOW.search(text)


# What code computed about a limit, and how a reply would say the opposite.
VERDICTS = (
    (re.compile(r"\bis not (reached|above)\b"),
     re.compile(r"\b(yes\b|is (reached|above|breached)|has (been )?(reached|breached)|"
                r"breach(es|ed)?\b(?! (is|has) not))", re.IGNORECASE)),
    (re.compile(r"\bis (reached|above)\b"),
     re.compile(r"(^\s*no\b|\bnot (been )?(reached|breached|above|a breach)|\bno breach\b|"
                r"\bwithin (the )?limit)", re.IGNORECASE)),
)


# Ways of saying that nothing happens, which contradict a limit that was reached.
DISMISSED = re.compile(r"\bno action (is )?(needed|required|necessary)\b|\bnot (been )?triggered\b|"
                       r"\bno (review|suspension|escalation) (is )?(needed|required)\b",
                       re.IGNORECASE)


def contradicts_figures(evidence: list[dict], text: str, dismissals: bool = False) -> bool:
    """Whether a reply states the opposite of a limit verdict that code computed."""
    computed = [e["text"] for e in evidence if e["text"].startswith("Computed by code")]
    reached = {bool(VERDICTS[1][0].search(t)) for t in computed
               if VERDICTS[0][0].search(t) or VERDICTS[1][0].search(t)}
    if len(reached) != 1:
        return False  # no verdict, or mixed verdicts that one pattern cannot judge
    was_reached = reached.pop()
    if dismissals and was_reached and DISMISSED.search(text):
        return True
    return bool(VERDICTS[1 if was_reached else 0][1].search(text))


def unknown_names(question: str, evidence: list[dict], text: str) -> list[str]:
    """Names in a reply that neither the question nor the evidence contains.

    Sentence-opening words are skipped, so an invented name there is not caught.
    """
    shown = " ".join([question, *(e["text"] for e in evidence),
                      *(e["source"] for e in evidence)])
    low = shown.lower()
    found = [f"{a} {b}" for a, b in LABELLED.findall(text)
             if not re.search(rf"\b{a} {b}\b", shown)]
    for match in CAPITAL.finditer(text):
        before = text[:match.start()].rstrip()
        word = match.group(0).lower()
        if not before or before[-1] in ".!?:;\"'(\n" or word in ORDINARY:
            continue
        if word not in low:
            found.append(match.group(0))
    return sorted(set(found))
