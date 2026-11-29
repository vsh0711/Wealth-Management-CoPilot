"""Update the search index in place: only what changed is split, written and embedded again.

    uv run python -m copilot.retrieval.index --update

Every document is still read and hashed, to find what changed. Passages whose title and text
are unchanged keep their vector. The result equals a full rebuild. If a run stops between
the database and the vector files, the index refuses to load and the next update repairs it.
"""

import json
import os
import sqlite3
import time
from collections.abc import Callable, Iterable
from dataclasses import astuple
from pathlib import Path

import numpy

from copilot.domain.errors import DataError
from copilot.retrieval.documents import (CORPUS_DIR, Chunk, Document, chunk_document,
                                         load_corpus, parse_document)
from copilot.retrieval.embed import Embedder
from copilot.retrieval import record_rows
from copilot.retrieval.index import (DATABASE, INDEX_DIR, SCHEMA, fixture_folder,
                                    vector_files)


def read_tolerant(corpus: Path) -> tuple[dict[str, Document], list[tuple[str, str]]]:
    """Documents that parse, and (file name, reason) for those that do not."""
    documents, bad = {}, []
    for path in sorted(corpus.glob("*.md")):
        try:
            document = parse_document(path)
        except DataError as exc:
            bad.append((path.name, str(exc)))
            continue
        if document.doc_id in documents:
            bad.append((path.name, f"repeats doc_id {document.doc_id}"))
            continue
        documents[document.doc_id] = document
    return documents, bad


def _row(document: Document) -> tuple:
    return (document.doc_id, document.title, document.domain, document.status,
            document.effective_date.isoformat(), document.acl, document.source_version,
            document.source_file)


def _stored_vectors(folder: Path, embedder: Embedder) -> dict[str, numpy.ndarray]:
    """Content hash to vector, from the files of the last build, if they can be trusted."""
    data_file, meta_file = vector_files(folder, embedder.key)
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        matrix = numpy.load(data_file, allow_pickle=False)
        if meta["revision"] != embedder.revision or len(matrix) != len(meta["chunks"]):
            return {}
        return {content: matrix[n] for n, (_, content) in enumerate(meta["chunks"])}
    except (OSError, ValueError, KeyError):
        return {}


def write_vectors(file: Path, rows: list, batch_size: int) -> int:
    """Write the vectors a batch at a time, so no second full matrix is held in memory.

    Returns the number of batches written."""
    shape = (len(rows), len(rows[0]) if rows else 0)
    matrix = numpy.lib.format.open_memmap(
        file, mode="w+", dtype=rows[0].dtype if rows else numpy.float32, shape=shape)
    batches = 0
    for start in range(0, len(rows), batch_size):
        part = rows[start:start + batch_size]
        matrix[start:start + len(part)] = numpy.stack(part)
        matrix.flush()
        batches += 1
    del matrix
    return batches


def update_index(embedders: Iterable[Embedder], sentences_per_chunk: int,
                 folder: Path = INDEX_DIR, corpus: Path = CORPUS_DIR, batch_size: int = 16,
                 skip_bad: bool = False, on_batch: Callable[[float], None] = lambda ms: None,
                 records: Path | None = None) -> dict:
    """`skip_bad` sets malformed documents aside; without it one stops the run.

    `on_batch` is told how long each embedding batch took, in milliseconds.
    """
    if skip_bad:
        documents, bad = read_tolerant(corpus)
    else:
        documents, bad = load_corpus(corpus), []
    chunks = sorted((c for d in documents.values()
                     for c in chunk_document(d, sentences_per_chunk)),
                    key=lambda c: (c.doc_id, c.first_sentence))
    folder.mkdir(parents=True, exist_ok=True)
    existed = (folder / DATABASE).is_file()
    db = sqlite3.connect(folder / DATABASE)
    try:
        if not existed:
            db.executescript(SCHEMA)
        old_documents = {r[0]: r for r in db.execute("SELECT * FROM documents")}
        old_chunks = {r[0]: r for r in db.execute("SELECT * FROM chunks")}
        new_documents = {d: _row(doc) for d, doc in documents.items()}
        new_chunks = {c.chunk_id: astuple(c) for c in chunks}
        added = sorted(new_documents.keys() - old_documents.keys())
        removed = sorted(old_documents.keys() - new_documents.keys())
        changed = sorted(d for d in new_documents.keys() & old_documents.keys()
                         if new_documents[d] != old_documents[d])

        # Embed before writing anything, so a failure leaves the old index as it was.
        vectors, embedded, reused = {}, 0, 0
        for embedder in embedders:
            known = _stored_vectors(folder, embedder)
            missing = list({c.content_hash: c for c in chunks
                            if c.content_hash not in known}.values())
            for start in range(0, len(missing), batch_size):
                part = missing[start:start + batch_size]
                began = time.perf_counter()
                made = embedder.encode([f"{c.title}. {c.text}" for c in part], "passage")
                on_batch((time.perf_counter() - began) * 1000)
                known.update({c.content_hash: v for c, v in zip(part, made)})
            fresh = {c.content_hash for c in missing}
            embedded += len(missing)
            reused += sum(c.content_hash not in fresh for c in chunks)
            vectors[embedder] = [known[c.content_hash] for c in chunks]

        stale_chunks = [k for k in old_chunks if old_chunks[k] != new_chunks.get(k)]
        wanted_chunks = [row for k, row in new_chunks.items() if old_chunks.get(k) != row]
        with db:
            db.executemany("DELETE FROM chunks WHERE chunk_id = ?",
                           [(k,) for k in stale_chunks])
            db.executemany("DELETE FROM documents WHERE doc_id = ?",
                           [(d,) for d in removed + changed])
            db.executemany("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)",
                           [new_documents[d] for d in added + changed])
            db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?)", wanted_chunks)
            fixtures = fixture_folder(records, corpus)
            counted = record_rows.write(db, fixtures) if fixtures else {}
    finally:
        db.close()

    written = 0
    for embedder, rows in vectors.items():
        data_file, meta_file = vector_files(folder, embedder.key)
        temporary = data_file.with_name(data_file.stem + ".tmp.npy")
        written += write_vectors(temporary, rows, batch_size)
        os.replace(temporary, data_file)
        temporary = meta_file.with_name(meta_file.name + ".tmp")
        temporary.write_text(json.dumps({
            "embedder": embedder.key, "revision": embedder.revision,
            "chunks": [[c.chunk_id, c.content_hash] for c in chunks]}), encoding="utf-8")
        os.replace(temporary, meta_file)
    return {"documents": len(documents), "added": len(added), "changed": len(changed),
            "removed": len(removed), "chunks": len(chunks), "chunks_written": len(wanted_chunks),
            "chunks_deleted": len(stale_chunks), "embedded": embedded, "reused": reused,
            "vector_batches_written": written, **counted,
            "bad": bad}
