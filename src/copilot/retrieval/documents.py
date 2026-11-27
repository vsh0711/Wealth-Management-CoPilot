"""Read Markdown knowledge documents and split them into chunks with provenance."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError

CORPUS_DIR = paths.STARTER_PACK / "corpus"
HEADER_FIELDS = ("doc_id", "title", "domain", "status", "effective_date", "acl")
STATUSES = ("active", "archived")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Document:
    doc_id: str
    title: str
    domain: str
    status: str
    effective_date: date
    acl: str  # unknown labels are kept; the permission check denies them
    body: str
    source_version: str  # hash of the file, independent of line-ending style
    source_file: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    text: str
    content_hash: str
    first_sentence: int  # sentence numbers within the document, counted from 1
    last_sentence: int

    @property
    def sentence_ids(self) -> tuple[str, ...]:
        """Labels that stay valid whatever the chunk size, such as "KN-001:s6"."""
        return tuple(f"{self.doc_id}:s{n}"
                     for n in range(self.first_sentence, self.last_sentence + 1))


def stable_hash(text: str) -> str:
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def parse_document(path: Path) -> Document:
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise DataError(f"cannot read {path.name}: {exc}") from exc
    raw = raw.replace("\r\n", "\n")
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", raw, re.DOTALL)
    if not match:
        raise DataError(f"{path.name}: no header block")
    header: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, separator, value = line.partition(":")
        if not separator or key.strip() in header:
            raise DataError(f"{path.name}: bad or repeated header line {line!r}")
        header[key.strip()] = value.strip()
    missing = [f for f in HEADER_FIELDS if not header.get(f)]
    if missing:
        raise DataError(f"{path.name}: header is missing {missing}")
    if header["status"] not in STATUSES:
        raise DataError(f"{path.name}: unknown status {header['status']!r}")
    try:
        effective = date.fromisoformat(header["effective_date"])
    except ValueError as exc:
        raise DataError(f"{path.name}: bad effective_date") from exc
    body = "\n".join(l for l in match.group(2).splitlines() if not l.startswith("#")).strip()
    if not body:
        raise DataError(f"{path.name}: document has no text")
    return Document(header["doc_id"], header["title"], header["domain"], header["status"],
                    effective, header["acl"], body, stable_hash(raw), path.name)


def load_corpus(folder: Path = CORPUS_DIR) -> dict[str, Document]:
    documents: dict[str, Document] = {}
    for path in sorted(folder.glob("*.md")):
        document = parse_document(path)
        if document.doc_id in documents:
            raise DataError(f"two documents share doc_id {document.doc_id}")
        documents[document.doc_id] = document
    if not documents:
        raise DataError(f"no documents found in {folder}")
    return documents


def split_sentences(text: str) -> list[str]:
    flat = " ".join(text.split())
    return [s for s in SENTENCE_END.split(flat) if s]


def chunk_document(document: Document, sentences_per_chunk: int) -> list[Chunk]:
    sentences = split_sentences(document.body)
    size = sentences_per_chunk
    groups = [sentences[i:i + size] for i in range(0, len(sentences), size)]
    chunks = []
    for number, group in enumerate(groups, 1):
        text = " ".join(group)
        first = (number - 1) * size + 1
        chunks.append(Chunk(f"{document.doc_id}#{number}", document.doc_id, document.title,
                            text, stable_hash(f"{document.title}\n{text}"),
                            first, first + len(group) - 1))
    return chunks
