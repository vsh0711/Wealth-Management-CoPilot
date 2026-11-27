"""Which version of a document is in force on a reference date (follows KN-025).

States:
  current     active and effective
  historical  archived, but its replacement was not yet effective on that date
  future      not yet effective
  superseded  replaced by a document that is effective
  archived    archived with no known replacement
"""

import re
from datetime import date
from pathlib import Path

from copilot import paths
from copilot.config import ConfigError, read_toml
from copilot.domain.errors import DataError
from copilot.retrieval.documents import Document

SUPERSEDES_FILE = paths.CONFIG_DIR / "supersedes.toml"
IN_FORCE = ("current", "historical")

# Only these explicit forms are read from document text.
REPLACES = re.compile(r"\b(?:replaces|[Ss]upersedes)\s+([A-Z]+-\d+)")
REPLACED_BY = re.compile(r"\bsuperseded by\s+([A-Z]+-\d+)")


def load_links(documents: dict[str, Document],
               declared_file: Path = SUPERSEDES_FILE) -> dict[str, str]:
    """Return {old document: its replacement} from text and the declared links."""
    links: dict[str, str] = {}

    def add(old: str, new: str, origin: str):
        for doc_id in (old, new):
            if doc_id not in documents:
                raise DataError(f"{origin}: unknown document {doc_id}")
        if links.setdefault(old, new) != new:
            raise DataError(f"unclear chain: {old} replaced by both {links[old]} and {new}")

    for doc in documents.values():
        for old in REPLACES.findall(doc.body):
            add(old, doc.doc_id, doc.doc_id)
        for new in REPLACED_BY.findall(doc.body):
            add(doc.doc_id, new, doc.doc_id)

    for link in read_toml(declared_file).get("link", []):
        if set(link) != {"new", "old", "evidence_doc", "evidence"}:
            raise ConfigError(f"supersedes link has wrong keys: {sorted(link)}")
        source = documents.get(link["evidence_doc"])
        if source is None or link["evidence"] not in " ".join(source.body.split()):
            raise DataError(f"declared link {link['old']} -> {link['new']}: evidence not found")
        add(link["old"], link["new"], "declared link")

    for start in links:
        seen, node = set(), start
        while node in links:
            if node in seen:
                raise DataError(f"unclear chain: replacement loop at {node}")
            seen.add(node)
            node = links[node]
    return links


def document_states(documents: dict[str, Document], links: dict[str, str],
                    reference_date: date) -> dict[str, str]:
    def replaced(doc_id: str) -> bool:
        """Is any later document in this chain effective on the reference date?"""
        while doc_id in links:
            doc_id = links[doc_id]
            if documents[doc_id].effective_date <= reference_date:
                return True
        return False

    states = {}
    for doc_id, doc in documents.items():
        if doc.effective_date > reference_date:
            states[doc_id] = "future"
        elif replaced(doc_id):
            states[doc_id] = "superseded"
        elif doc.status == "active":
            states[doc_id] = "current"
        else:
            states[doc_id] = "historical" if doc_id in links else "archived"
    return states
