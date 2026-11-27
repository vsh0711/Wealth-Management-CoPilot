"""R3: exact lookup of operational and client records named in a question.

Identifiers are found by shape and then matched against the loaded data.
Client records need client permission for that client's tenant.
"""

import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from copilot import paths
from copilot.domain.auth import SessionStore
from copilot.domain.dataset import SOURCES, Dataset
from copilot.retrieval.documents import stable_hash

IDENTIFIER = re.compile(r"(?<![\w-])[A-Za-z]{1,6}(?:-[A-Za-z]*\d+[A-Za-z0-9]*|-[A-Z]{3,})(?![\w-])")

# collection: fields whose value brings the record into the result
MATCH_FIELDS = {
    "plans": ("plan_id", "goal_id", "client_id"),
    "personas": ("client_id",),
    "contributions": ("event_id", "plan_id"),
    "pods": ("pod_id",),
    "positions": ("position_id", "pod_id"),
    "strategies": ("strategy_id",),
    "order_events": ("exchange_event_id", "order_id", "client_request_id"),
    "incidents": ("incident_id",),
    "logs": ("log_id", "incident_id"),
    "complaints": ("complaint_id",),
}
CLIENT_COLLECTIONS = ("plans", "personas", "contributions", "complaints")
# The record's own timestamp, where it has one.
TIME_FIELDS = ("event_time_utc", "occurred_at_utc", "time_utc", "received_at_utc",
               "last_review_utc", "last_updated_utc")


@dataclass(frozen=True)
class RecordHit:
    record_id: str
    collection: str
    record: object
    access: str  # "client" or "operational"
    matched: str  # the identifier that selected it
    source_file: str
    source_version: str

    @property
    def chunk_id(self) -> str:
        return f"record:{self.collection}/{self.record_id}"

    @property
    def doc_id(self) -> str:
        return f"data:{self.source_file}"

    @property
    def acl(self) -> str:
        return self.access

    @property
    def status(self) -> str | None:
        """The record's own status; None when the source gives none."""
        return getattr(self.record, "status", None)

    @property
    def effective_date(self) -> date | None:
        """Date of the record's timestamp; None when the source gives none."""
        for name in TIME_FIELDS:
            when = getattr(self.record, name, None)
            if when is not None:
                return when.date()
        return None


@dataclass(frozen=True)
class LookupResult:
    retriever: str
    hits: tuple[RecordHit, ...]
    identifiers: tuple[str, ...]  # identifiers seen in the question
    not_found: tuple[str, ...]
    denied: tuple[tuple[str, str], ...]  # (identifier, reason); no record details
    latency_ms: float


class RecordRetriever:
    name = "R3"

    def __init__(self, data: Dataset, sessions: SessionStore,
                 data_dir: Path = paths.STARTER_PACK / "data"):
        self.data, self.sessions = data, sessions
        self.versions = {filename: stable_hash((data_dir / filename).read_text(encoding="utf-8"))
                         for filename, *_ in SOURCES.values()}

    def _client_of(self, collection: str, record) -> str:
        if collection == "contributions":
            return self.data.get("plans", record.plan_id).client_id
        return record.client_id

    def _permission(self, session_id: str | None, collection: str, record):
        if collection not in CLIENT_COLLECTIONS:
            return self.sessions.authorize(session_id, "read_operational")
        try:
            tenant = self.data.tenant_of_client(self._client_of(collection, record))
        except LookupError:
            tenant = None  # unknown owner: the check below denies it
        return self.sessions.authorize(session_id, "read_client", tenant)

    def search(self, query: str, session_id: str | None) -> LookupResult:
        started = time.perf_counter()
        identifiers = tuple(dict.fromkeys(m.upper() for m in IDENTIFIER.findall(query)))
        hits: dict[str, RecordHit] = {}
        not_found, denied = [], []
        for identifier in identifiers:
            matches = [
                (collection, record_id, record)
                for collection, fields in MATCH_FIELDS.items()
                for record_id, record in self.data.tables[collection].items()
                if any(getattr(record, f).upper() == identifier for f in fields)
            ]
            if not matches:
                not_found.append(identifier)
            for collection, record_id, record in matches:
                decision = self._permission(session_id, collection, record)
                if not decision.allowed:
                    if (identifier, decision.reason) not in denied:
                        denied.append((identifier, decision.reason))
                    continue
                filename = SOURCES[collection][0]
                hit = RecordHit(
                    record_id, collection, record,
                    "client" if collection in CLIENT_COLLECTIONS else "operational",
                    identifier, filename, self.versions[filename])
                hits.setdefault(hit.chunk_id, hit)
        return LookupResult(self.name, tuple(hits.values()), identifiers, tuple(not_found),
                            tuple(denied), (time.perf_counter() - started) * 1000)
