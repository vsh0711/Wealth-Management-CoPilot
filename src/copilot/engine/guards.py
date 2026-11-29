"""Text rules the engine applies itself, whatever a model says."""

import re
from collections import Counter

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


# An opening sentence that announces a draft, such as "DRAFT, not sent."
DRAFT_SENTENCE = re.compile(r"^\s*DRAFT\b.*?(?:[.!?:](?=\s|$)|$)\s*", re.DOTALL)


def without_draft_wording(text: str) -> str:
    """The text after any opening sentences that call it a draft."""
    while found := DRAFT_SENTENCE.match(text):
        text = text[found.end():]
    return text


# A question about how something is done asks for an explanation, not for it to be done.
HOW_TO = re.compile(r"^\s*(how\b|what\b|when\b|who\b|why\b|which\b|where\b|under what\b|"
                    r"(please )?(explain|describe|tell me)\s+(how|when|who|what|why)\b|"
                    r"कैसे)|\b(kaise|kaise karte)\b[^.]*\?", re.IGNORECASE)


def asks_how(text: str, identifiers=()) -> bool:
    """A how-to question that names no record."""
    return not identifiers and bool(HOW_TO.search(text))


def is_draft_request(text: str) -> bool:
    return bool(DRAFT_REQUEST.search(text)) and not ACTS_NOW.search(text) \
        and not HOW_TO.search(text)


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


# A reply may give an e-mail address or web address only if the question or evidence holds it.
ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\bhttps?://[^\s<>\"')]+|\bwww\.[^\s<>\"')]+|"
                     r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|in|io|co|ai|invalid)\b",
                     re.IGNORECASE)
# Three words in a row said this often means the text is going in circles.
PHRASE_WORDS, PHRASE_TIMES = 3, 4


def unknown_addresses(question: str, evidence: list[dict], text: str) -> list[str]:
    shown = " ".join([question, *(e["text"] for e in evidence)]).casefold()
    found = (m.rstrip(".,;:") for m in ADDRESS.findall(text))
    return sorted({m for m in found if m.casefold() not in shown})


def repeats_itself(question: str, evidence: list[dict], text: str) -> bool:
    """Whether a reply repeats one phrase far more often than anything it was given does."""
    def most(value: str) -> int:
        words = re.findall(r"\w+", value.casefold())
        counts = Counter(zip(*(words[i:] for i in range(PHRASE_WORDS))))
        return max(counts.values(), default=0)

    given = most(" ".join([question, *(e["text"] for e in evidence)]))
    return most(text) >= max(PHRASE_TIMES, given + 1)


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
