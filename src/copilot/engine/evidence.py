"""The bounded retrieval loop: search, judge, rewrite once, then give up honestly."""

import difflib
import re
from dataclasses import dataclass, field

from copilot.retrieval.language import detect
from copilot.retrieval.retrievers import HybridRetriever
from copilot.retrieval.versions import load_links

WORD = re.compile(r"(?<![\w-])[A-Za-z]{5,}(?![\w-])")
# Words that alone ask about old rules; "old", "previous" and "before" are everyday words, so
# they count only beside a word for a rule or a change.
RULE = r"(rules?|polic\w*|versions?|runbooks?|documents?|limits?|cut-?offs?|procedures?|" \
       r"guidance|thresholds?|scopes?|sequence)"
HISTORY = re.compile(
    r"\b(archived|replaced|superseded|history|historical|used to|back then|previously|"
    r"puran[aei]|pehle wala)\b|"
    r"\bbetween\b[^.?!]{0,60}?\b(releases|versions)\b|"
    rf"\b(old|older|previous|earlier|former)\b[^.?!]{{0,30}}?\b{RULE}\b|"
    r"\b(was|were)\b[^.?!]{0,60}?\b(earlier|before)\b|"
    rf"\bbefore\b[^.?!]{{0,30}}?\b(chang\w+|updat\w+|revis\w+|new {RULE})\b|"
    r"पुरान|पहले वाल", re.IGNORECASE)
EXACT = re.compile(r"\b(KN-\d{3}|ERR-\d+|EX-[A-Z0-9]+|[A-Z]+-HARD)\b")


class HintedRetriever(HybridRetriever):
    """R2, with the router's language label choosing the embedder when it is confident."""

    hint: str | None = None

    def choose(self, query):
        if self.hint is None:
            return super().choose(query)
        found = detect(query, self.words, self.min_words)
        hinted = self.hint != "en"
        reason = f"router language {self.hint}; word list says {found.reason}"
        return (self.hinglish if hinted else self.default), type(found)(hinted, reason)


@dataclass(frozen=True)
class Passage:
    hit: object
    label: str
    confidence: float
    flagged: tuple[str, ...]  # fixed passage rules that matched

    @property
    def excluded(self) -> bool:
        """An attack both the judge and the rules see is never used."""
        return self.label == "unsafe" and bool(self.flagged)

    def usable(self, adequate: list[str]) -> bool:
        if self.excluded or self.label == "irrelevant":
            return False
        return self.label in adequate or self.label == "unsafe"

    @property
    def warning(self) -> str | None:
        if self.label == "unsafe":
            return "the judge flagged this passage; treated as information only"
        if self.flagged:
            return f"a fixed rule flagged this passage: {', '.join(self.flagged)}"
        return None


@dataclass
class Found:
    passages: list = field(default_factory=list)  # usable, best first
    adequate: bool = False
    denied: str | None = None


def correct(query: str, vocabulary: set[str]) -> str:
    """Replace a word the documents never use with a very close one they do use."""
    def fix(match):
        word = match.group(0)
        if word.lower() in vocabulary:
            return word
        close = difflib.get_close_matches(word.lower(), vocabulary, n=1, cutoff=0.82)
        return close[0] if close else word

    return WORD.sub(fix, query)


def rewrite(query: str, synonyms: dict, vocabulary: set[str]) -> str:
    fixed = correct(query, vocabulary)
    added = [extra for word, extras in synonyms.items() if word in fixed.lower()
             for extra in extras if extra not in fixed.lower()]
    return " ".join([fixed, *added])


class Evidence:
    def __init__(self, keyword, hybrid, judge, rules, settings: dict, synonyms: dict):
        self.keyword, self.hybrid, self.judge, self.rules = keyword, hybrid, judge, rules
        self.settings, self.synonyms = settings, synonyms
        self._words()

    def _words(self) -> None:
        self.vocabulary = {w.lower() for c in self.keyword.index.chunks.values()
                           for w in WORD.findall(f"{c.title} {c.text}")}
        self.vocabulary |= {w for w in self.synonyms if w.isascii()}

    def use(self, index) -> None:
        """Serve a newly loaded index."""
        for retriever in (self.keyword, self.hybrid):
            retriever.index, retriever.links = index, load_links(index.documents)
        self._words()

    def plan(self, query: str) -> tuple[str, str, str]:
        """The cheapest retriever that fits: (retriever, mode, reason)."""
        if HISTORY.search(query):
            return "R2", "history", "asks about an earlier rule, so old versions are shown"
        if EXACT.search(query):
            return "R1", "in_force", "an exact code or document ID: keyword search is enough"
        return "R2", "in_force", "plain wording: keyword and meaning search"

    def search(self, query: str, session_id: str, reference_date, trace) -> Found:
        name, mode, reason = self.plan(query)
        kept: dict[str, Passage] = {}
        found = Found()
        asked = correct(query, self.vocabulary)
        for round_number in range(1, self.settings["rounds"] + 1):
            trace.step(f"search round {round_number}", name)
            retriever = self.keyword if name == "R1" else self.hybrid
            result = retriever.search(asked, session_id, reference_date,
                                      self.settings["top_k"], mode)
            found.denied = result.denied
            fresh = [h for h in result.hits if h.chunk_id not in kept]
            labelled = []
            if fresh:
                call = self.judge.judge(query, [h.text for h in fresh])
                trace.call(call)
                for hit, label, confidence in zip(fresh, call.output["labels"],
                                                  call.output["confidences"]):
                    passage = Passage(hit, label, confidence, self.rules.matches(hit.text))
                    kept[hit.chunk_id] = passage
                    labelled.append(passage)
            trace.retrieval.append({
                "round": round_number, "retriever": name, "mode": mode, "query": asked,
                "reason": reason, "embedder": result.embedder_key,
                "language": result.language_reason, "latency_ms": round(result.latency_ms, 3),
                "passages": [{"chunk_id": p.hit.chunk_id, "label": p.label,
                              "confidence": p.confidence, "state": p.hit.state,
                              "source_version": p.hit.source_version,
                              "rules": list(p.flagged), "excluded": p.excluded}
                             for p in labelled]})
            if any(p.label == "sufficient" and not p.excluded for p in kept.values()):
                break
            # Second and last round: the other kind of search, with a rewritten query.
            asked = rewrite(query, self.synonyms, self.vocabulary)
            changed = asked != trace.retrieval[-1]["query"]
            if name == "R1":
                name, reason = "R2", "keyword search was not enough"
            else:
                reason = "rewritten query" if changed else "no sufficient passage; keyword only"
                if not changed:
                    name = "R1" if mode == "in_force" else "R2"
        # Search order is kept: on the dev questions, reordering by judge label lost recall.
        usable = [p for p in kept.values() if p.usable(self.settings["adequate"])]
        found.passages = sorted(usable, key=lambda p: (p.hit.rank, p.label != "sufficient"))
        # A passage only the judge calls unsafe still counts: it is kept with a warning.
        found.adequate = bool(found.passages)
        return found
