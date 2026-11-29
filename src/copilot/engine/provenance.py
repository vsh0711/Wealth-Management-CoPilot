"""Complete the sources of a reply, after it is decided. No model reads what is added here.

- A calculation or a tool result also cites the records and the policy passages behind it.
- A source that only repeated the app's own sentence gets the record or passage text instead.
- Every source gets a version, and a policy passage its title, date, status and access level.

Records and documents are read with the session's own permission, so nothing is added that
the session may not see.
"""

import dataclasses
import json
import re

from copilot.agent.drafts import REMOVED, customer_text
from copilot.domain.record_text import describe_record
from copilot.retrieval.documents import stable_hash
from copilot.retrieval.lookup import IDENTIFIER, TIME_FIELDS
from copilot.writer import checks

# Words in the title of the policy behind a kind of figure or tool result. A document the
# figure names by ID is added as well.
TOOL_POLICY = {"complaint_reply": "complaint response", "trade_alert": "trade alert approval",
               "incident_ticket": "incident handling",
               "list_rejected_orders": "order event reconciliation"}
GOAL_TEXT = re.compile(r"target|projected|funding gap")
OVERLAP = 0.3


def _figure_policy(collections: set[str], text: str) -> str | None:
    if "plans" in collections:
        return "goal calculation" if GOAL_TEXT.search(text) else "plan and portfolio"
    if "order_events" in collections:
        return "order event reconciliation"
    if "gross exposure" in text:
        return "exposure data"
    return None


class Provenance:
    def __init__(self, records, index_of, visible_for):
        """`index_of()` gives the index being served; `visible_for(session_id)` the documents
        in force that the session may read, as {document ID: state}."""
        self.records, self.index_of, self.visible_for = records, index_of, visible_for

    def complete(self, evidence: list[dict], session_id: str) -> list[dict]:
        if not evidence:
            return evidence
        index, visible = self.index_of(), self.visible_for(session_id)
        items = [self._real(dict(e), index, visible, session_id) for e in evidence]
        seen = {e["source"] for e in items}
        for item in list(items):
            if item["kind"] not in ("computed", "tool"):
                continue
            for added in self._behind(item, index, visible, session_id):
                if added["source"] not in seen:
                    seen.add(added["source"])
                    items.append(added)
        return [self._described(self._record_details(item, session_id), index)
                for item in items]

    # ---- reading -----------------------------------------------------------------

    def _hits(self, identifiers, session_id: str) -> list:
        """The records these IDs name, not every record that merely mentions them."""
        found = {}
        for identifier in dict.fromkeys(identifiers):
            for hit in self.records.search(identifier, session_id).hits:
                if hit.record_id == identifier or (
                        hit.collection == "order_events"
                        and hit.record.order_id == identifier):
                    found.setdefault(hit.chunk_id, hit)
        return list(found.values())

    @staticmethod
    def _record_text(hit) -> str:
        record = hit.record
        if hit.collection == "complaints":  # free text from outside is never repeated whole
            issue, cut = customer_text(record.issue)
            if cut:
                record = dataclasses.replace(record, issue=f"{issue} {REMOVED}".strip())
        return describe_record(record)

    def _record_item(self, hit) -> dict:
        return {"source": hit.chunk_id, "kind": "record", "version": hit.source_version,
                "state": "record", "executable": False, "warning": None,
                "text": self._record_text(hit), "file": hit.source_file}

    def _record_details(self, item: dict, session_id: str) -> dict:
        """The file, access class, date and status a record keeps, where it has them."""
        source = item["source"]
        if item["kind"] != "record":
            return item
        if stored := self.index_of().records.get(source):
            # Only a record the session may read is among the sources, so its rule may show.
            item.update({k: stored[k] for k in ("document_id", "effective_date", "status")
                         if stored[k] is not None})
            item["file"], item["access"] = stored["document_id"], stored["acl"]
            return item
        for hit in self._hits([source.rsplit("/", 1)[-1]], session_id):
            if source.startswith("record:") and hit.chunk_id != source:
                continue
            item.setdefault("file", hit.source_file)
            item["access"] = hit.access
            when = next((getattr(hit.record, f) for f in TIME_FIELDS
                         if getattr(hit.record, f, None) is not None), None)
            if when is not None:
                item["effective_date"] = when.date().isoformat()
            if getattr(hit.record, "status", None):
                item["status"] = str(hit.record.status)
            break
        return item

    @staticmethod
    def _passages(doc_id: str, index, about: str) -> list:
        """The passages of a document that share words or figures with `about`; if none does
        by that measure, the one sharing the most words."""
        own = [c for c in index.chunks.values() if c.doc_id == doc_id]
        cited = checks.citations([{"source": c.chunk_id, "text": c.text} for c in own], about,
                                 OVERLAP)
        words = lambda s: set(re.findall(r"[a-z]{4,}", s.lower()))
        return [c for c in own if c.chunk_id in cited] \
            or [max(own, key=lambda c: len(words(c.text) & words(about)))]

    @staticmethod
    def _passage_item(chunk, index, state: str) -> dict:
        document = index.documents[chunk.doc_id]
        return {"source": chunk.chunk_id, "kind": "policy", "version": document.source_version,
                "state": state, "executable": state == "current", "warning": None,
                "text": chunk.text}

    # ---- completing --------------------------------------------------------------

    def _real(self, item: dict, index, visible, session_id: str) -> dict:
        """Replace a source that has no version of its own with what it points at."""
        if item["kind"] == "record" and item["source"].startswith("record:complaints/"):
            for hit in self._hits([item["source"].rsplit("/", 1)[1]], session_id):
                item["text"] = self._record_text(hit)
        if item["version"] is not None or item["kind"] not in ("record", "policy"):
            return item
        said, source = item["text"], item["source"]
        if source in index.documents and source in visible:
            chunks = self._passages(source, index, said)
            return {**item, "version": index.documents[source].source_version,
                    "state": visible[source], "executable": visible[source] == "current",
                    "text": " ".join(c.text for c in chunks), "used_for": said}
        if hits := self._hits([source], session_id):
            return {**item, "version": hits[0].source_version, "file": hits[0].source_file,
                    "text": " | ".join(self._record_text(h) for h in hits), "used_for": said}
        return item

    def _behind(self, item: dict, index, visible, session_id: str) -> list[dict]:
        """The records and passages a calculation or a tool result rests on."""
        text = item["text"]
        subject = item["source"].split(":", 1)[1]
        if item["kind"] == "tool":
            payload = json.loads(text)
            if subject == "get_stream_events":
                return []
            text = json.dumps(payload, ensure_ascii=False)
            identifiers = IDENTIFIER.findall(text)
            title = TOOL_POLICY.get(subject)
        else:
            identifiers = [subject, *IDENTIFIER.findall(text)]
        hits = self._hits(identifiers, session_id)
        if item["kind"] == "computed":
            # A position's utilisation divides by its pod's capital.
            hits += [h for h in self._hits(
                [h.record.pod_id for h in hits if h.collection == "positions"], session_id)
                if h not in hits]
            title = _figure_policy({h.collection for h in hits}, text)
        documents = [d for d in dict.fromkeys(identifiers) if d in visible]
        if title:
            documents += [d for d in sorted(visible)
                          if title in index.documents[d].title.lower() and d not in documents]
        added = [self._record_item(h) for h in hits]
        for doc_id in documents:
            added += [self._passage_item(c, index, visible[doc_id])
                      for c in self._passages(doc_id, index, text)]
        return [{**a, "role": "basis"} for a in added]

    @staticmethod
    def _described(item: dict, index) -> dict:
        if item["version"] is None:
            item["version"] = stable_hash(item["text"])
        chunk = index.chunks.get(item["source"])
        doc_id = chunk.doc_id if chunk else item["source"]
        if document := index.documents.get(doc_id):
            item.update(document_id=doc_id, title=document.title,
                        effective_date=str(document.effective_date), status=document.status,
                        access=document.acl)
        return item
