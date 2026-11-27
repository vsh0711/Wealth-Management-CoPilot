"""Policy retrieval: R1 (keyword), R2 (hybrid with history mode) and an evaluation baseline.

Permission and version filters are applied before ranking.
"""

import re
import time
from dataclasses import dataclass
from datetime import date

from copilot.domain.auth import SessionStore
from copilot.domain.errors import DataError
from copilot.retrieval.embed import Embedder
from copilot.retrieval.index import Index
from copilot.retrieval.language import Detection, detect
from copilot.retrieval.versions import IN_FORCE, document_states, load_links

MODES = ("in_force", "history")
# Candidates taken from each ranking before they are merged.
POOL = 20
STOPWORDS = frozenset(
    "a an and are as at be by can do does for from has have how if in is it its me my of on "
    "or our please should show tell that the their them there this to was we what when where "
    "which who why will with you your".split())
TOKEN = re.compile(r"\w+(?:[-.]\w+)*")


@dataclass(frozen=True)
class Hit:
    rank: int
    score: float
    chunk_id: str
    doc_id: str
    title: str
    text: str
    state: str  # current, historical, superseded, future or archived
    status: str
    effective_date: date
    acl: str
    source_version: str
    superseded_by: str | None
    sentence_ids: tuple[str, ...]
    # Only a current document may be acted on. Others are for reference or comparison.
    executable: bool


@dataclass(frozen=True)
class RetrievalResult:
    retriever: str
    mode: str
    reference_date: date
    hits: tuple[Hit, ...]
    denied: str | None  # why the session may read nothing, if so
    embedder_key: str | None
    language_reason: str | None
    latency_ms: float


def keyword_query(text: str) -> str:
    """Turn free text into a safe FTS5 query; "ERR-429" becomes the phrase "err 429"."""
    terms = []
    for token in TOKEN.findall(text.lower()):
        if token not in STOPWORDS:
            phrase = " ".join(re.findall(r"\w+", token))
            terms.append(f'"{phrase}"')
    return " OR ".join(dict.fromkeys(terms))


def fuse(rankings: list[list[str]], k: int) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: only positions matter, so unlike scores never mix."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


class PolicyRetriever:
    """Shared filtering. `embedders` is None for keyword-only retrieval."""

    name = "keyword"

    def __init__(self, index: Index, sessions: SessionStore):
        self.index, self.sessions = index, sessions
        self.links = load_links(index.documents)

    def eligible(self, session_id: str | None, reference_date: date,
                 mode: str) -> tuple[dict[str, str], str | None]:
        """Return {document: state} the session may see, and a denial reason if it sees none."""
        if mode not in MODES:
            raise DataError(f"mode must be one of {MODES}")
        states = document_states(self.index.documents, self.links, reference_date)
        decisions = {d: self.sessions.authorize_document(session_id, doc.acl)
                     for d, doc in self.index.documents.items()}
        visible = {d: s for d, s in states.items()
                   if decisions[d].allowed and (mode == "history" or s in IN_FORCE)}
        denied = None
        if not any(d.allowed for d in decisions.values()):
            denied = next(iter(decisions.values())).reason
        return visible, denied

    def rank(self, query: str, doc_ids, top_k: int):
        found = self.index.keyword_search(keyword_query(query), doc_ids, top_k)
        return found, None, None

    def search(self, query: str, session_id: str | None, reference_date: date,
               top_k: int = 5, mode: str = "in_force") -> RetrievalResult:
        started = time.perf_counter()
        visible, denied = self.eligible(session_id, reference_date, mode)
        ranked, embedder_key, reason = ([], None, None)
        if visible and query.strip():
            ranked, embedder_key, reason = self.rank(query, visible, top_k)
        hits = []
        for position, (chunk_id, score) in enumerate(ranked[:top_k], 1):
            chunk = self.index.chunks[chunk_id]
            doc = self.index.documents[chunk.doc_id]
            hits.append(Hit(position, score, chunk_id, doc.doc_id, chunk.title, chunk.text,
                            visible[doc.doc_id], doc.status, doc.effective_date, doc.acl,
                            doc.source_version, self.links.get(doc.doc_id),
                            chunk.sentence_ids, visible[doc.doc_id] == "current"))
        return RetrievalResult(self.name, mode, reference_date, tuple(hits), denied,
                               embedder_key, reason, (time.perf_counter() - started) * 1000)


class KeywordRetriever(PolicyRetriever):
    """R1: BM25 over documents in force."""

    name = "R1"

    def search(self, query, session_id, reference_date, top_k=5, mode="in_force"):
        if mode != "in_force":
            raise DataError("R1 serves only documents in force; use R2 for history")
        return super().search(query, session_id, reference_date, top_k, mode)


class HybridRetriever(PolicyRetriever):
    """R2: BM25 and embeddings merged by rank; the embedder depends on the query language."""

    name = "R2"

    def __init__(self, index: Index, sessions: SessionStore, default: Embedder,
                 hinglish: Embedder, words: frozenset[str], min_words: int = 2, rrf_k: int = 60):
        super().__init__(index, sessions)
        self.default, self.hinglish = default, hinglish
        self.words, self.min_words, self.rrf_k = words, min_words, rrf_k

    def choose(self, query: str) -> tuple[Embedder, Detection]:
        detection = detect(query, self.words, self.min_words)
        return (self.hinglish if detection.hinglish else self.default), detection

    def rank(self, query, doc_ids, top_k):
        embedder, detection = self.choose(query)
        keyword = self.index.keyword_search(keyword_query(query), doc_ids, POOL)
        dense = self.index.vector_search(embedder, query, doc_ids, POOL)
        merged = fuse([[c for c, _ in keyword], [c for c, _ in dense]], self.rrf_k)
        return merged, embedder.key, detection.reason


class BaselineRetriever(PolicyRetriever):
    """Evaluation only: BM25 with permissions but no version or date filter."""

    name = "baseline"

    def eligible(self, session_id, reference_date, mode):
        return super().eligible(session_id, reference_date, "history")
