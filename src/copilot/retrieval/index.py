"""SQLite store for documents, chunks and the keyword index, plus one vector file per embedder.

    uv run python -m copilot.retrieval.index              # rebuild everything
    uv run python -m copilot.retrieval.index --update     # only what changed
"""

import json
import sqlite3
import sys
from collections import OrderedDict
from collections.abc import Iterable
from pathlib import Path

import numpy

from copilot import paths
from copilot.domain.errors import DataError
from copilot.retrieval.documents import (CORPUS_DIR, Chunk, Document, chunk_document,
                                         load_corpus)
from copilot.retrieval.embed import Embedder
from copilot.retrieval import record_rows

INDEX_DIR = paths.ARTIFACTS_DIR / "index"
DATABASE = "chunks.sqlite"

SCHEMA = """
CREATE TABLE documents (
    doc_id TEXT PRIMARY KEY, title TEXT, domain TEXT, status TEXT, effective_date TEXT,
    acl TEXT, source_version TEXT, source_file TEXT);
CREATE TABLE chunks (
    chunk_id TEXT PRIMARY KEY, doc_id TEXT REFERENCES documents, title TEXT, text TEXT,
    content_hash TEXT, first_sentence INTEGER, last_sentence INTEGER);
"""

KEYWORD_SCHEMA = """CREATE VIRTUAL TABLE chunks_fts USING fts5(
    chunk_id UNINDEXED, title, text, tokenize = 'porter unicode61')"""
# One keyword table is kept per distinct set of visible documents.
KEYWORD_CACHE_SIZE = 16


def vector_files(folder: Path, key: str) -> tuple[Path, Path]:
    return folder / f"vectors-{key}.npy", folder / f"vectors-{key}.json"


def build_index(embedders: Iterable[Embedder], sentences_per_chunk: int,
                folder: Path = INDEX_DIR, corpus: Path = CORPUS_DIR,
                records: Path | None = None) -> list[Chunk]:
    """`records` is the folder of JSON fixtures; by default the project's own when the
    project's corpus is indexed."""
    documents = load_corpus(corpus)
    chunks = sorted((c for d in documents.values()
                     for c in chunk_document(d, sentences_per_chunk)),
                    key=lambda c: (c.doc_id, c.first_sentence))
    folder.mkdir(parents=True, exist_ok=True)
    for old in (*folder.glob("vectors-*"), folder / DATABASE):
        old.unlink(missing_ok=True)

    db = sqlite3.connect(folder / DATABASE)
    try:
        with db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO documents VALUES (?,?,?,?,?,?,?,?)", [
                (d.doc_id, d.title, d.domain, d.status, d.effective_date.isoformat(), d.acl,
                 d.source_version, d.source_file) for d in documents.values()])
            db.executemany("INSERT INTO chunks VALUES (?,?,?,?,?,?,?)", [
                (c.chunk_id, c.doc_id, c.title, c.text, c.content_hash, c.first_sentence,
                 c.last_sentence) for c in chunks])
            if fixtures := fixture_folder(records, corpus):
                record_rows.write(db, fixtures)
    finally:
        db.close()

    for embedder in embedders:
        matrix = embedder.encode([f"{c.title}. {c.text}" for c in chunks], "passage")
        data_file, meta_file = vector_files(folder, embedder.key)
        numpy.save(data_file, matrix, allow_pickle=False)
        meta_file.write_text(json.dumps({
            "embedder": embedder.key, "revision": embedder.revision,
            "chunks": [[c.chunk_id, c.content_hash] for c in chunks]}), encoding="utf-8")
    return chunks


def fixture_folder(records: Path | None, corpus: Path) -> Path | None:
    if records is not None:
        return records
    return paths.STARTER_PACK / "data" if corpus == CORPUS_DIR else None


def stamp(folder: Path = INDEX_DIR) -> tuple:
    """Changes whenever the index files are written again."""
    files = [folder / DATABASE, *sorted(folder.glob("vectors-*.json"))]
    return tuple((f.name, f.stat().st_mtime_ns) for f in files if f.is_file())


class Index:
    """Read access to a built index. Refuses to serve one that no longer matches the corpus."""

    def __init__(self, folder: Path = INDEX_DIR, corpus: Path = CORPUS_DIR):
        if not (folder / DATABASE).is_file():
            raise DataError(f"no index in {folder}; run: uv run python -m copilot.retrieval.index")
        self.folder = folder
        self.documents: dict[str, Document] = load_corpus(corpus)
        self.db = sqlite3.connect(folder / DATABASE)
        columns = [row[1] for row in self.db.execute("PRAGMA table_info(chunks)")]
        if columns != list(Chunk.__dataclass_fields__):
            self.close()
            raise DataError("index is stale: it was built by an older version; rebuild it")
        self.chunks: dict[str, Chunk] = {
            row[0]: Chunk(*row) for row in self.db.execute(
                "SELECT * FROM chunks ORDER BY doc_id, first_sentence")}
        self._keyword: OrderedDict[tuple[str, ...], sqlite3.Connection] = OrderedDict()
        stored = dict(self.db.execute("SELECT doc_id, source_version FROM documents"))
        if stored != {k: d.source_version for k, d in self.documents.items()}:
            self.close()
            raise DataError("index is stale: documents changed since it was built")
        # The ingested fixtures. Lookup reads the fixtures; this holds their source details.
        self.records: dict[str, dict] = record_rows.read(self.db)
        self._vectors: dict[tuple[str, str], tuple[list[str], numpy.ndarray]] = {}

    def close(self) -> None:
        self.db.close()
        for table in getattr(self, "_keyword", {}).values():
            table.close()

    def _keyword_table(self, doc_ids: tuple[str, ...]) -> sqlite3.Connection:
        """A keyword index holding only these documents.

        BM25 weighs words by how common they are, so a shared index would let hidden or
        outdated documents change the order of the visible ones.
        """
        table = self._keyword.get(doc_ids)
        if table is None:
            wanted = set(doc_ids)
            table = sqlite3.connect(":memory:")
            with table:
                table.execute(KEYWORD_SCHEMA)
                table.executemany("INSERT INTO chunks_fts VALUES (?,?,?)", [
                    (c.chunk_id, c.title, c.text)
                    for c in self.chunks.values() if c.doc_id in wanted])
            self._keyword[doc_ids] = table
            if len(self._keyword) > KEYWORD_CACHE_SIZE:
                self._keyword.popitem(last=False)[1].close()
        self._keyword.move_to_end(doc_ids)
        return table

    def keyword_search(self, match: str, doc_ids: Iterable[str],
                       limit: int) -> list[tuple[str, float]]:
        """BM25 over the given documents only. Larger scores are better."""
        allowed = tuple(sorted(set(doc_ids)))
        if not match or not allowed:
            return []
        rows = self._keyword_table(allowed).execute(
            """SELECT chunk_id, -bm25(chunks_fts) FROM chunks_fts WHERE chunks_fts MATCH ?
               ORDER BY bm25(chunks_fts), chunk_id LIMIT ?""", (match, limit))
        return list(rows)

    def _load_vectors(self, embedder: Embedder) -> tuple[list[str], numpy.ndarray]:
        cached = (embedder.key, embedder.revision)
        if cached not in self._vectors:
            data_file, meta_file = vector_files(self.folder, embedder.key)
            if not data_file.is_file() or not meta_file.is_file():
                raise DataError(f"no vectors for embedder {embedder.key}; rebuild the index")
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            current = [[c.chunk_id, c.content_hash] for c in self.chunks.values()]
            if meta["revision"] != embedder.revision or meta["chunks"] != current:
                raise DataError(f"vectors for {embedder.key} are stale; rebuild the index")
            matrix = numpy.load(data_file, allow_pickle=False)
            if len(matrix) != len(current):
                raise DataError(f"vectors for {embedder.key} do not match the chunk count")
            self._vectors[cached] = [c[0] for c in current], matrix
        return self._vectors[cached]

    def vector_search(self, embedder: Embedder, query: str, doc_ids: Iterable[str],
                      limit: int) -> list[tuple[str, float]]:
        """Exact cosine search over the given documents only."""
        allowed = set(doc_ids)
        ids, matrix = self._load_vectors(embedder)
        rows = [i for i, chunk_id in enumerate(ids) if self.chunks[chunk_id].doc_id in allowed]
        if not rows:
            return []
        scores = matrix[rows] @ embedder.encode([query], "query")[0]
        order = sorted(range(len(rows)), key=lambda i: (-scores[i], ids[rows[i]]))[:limit]
        return [(ids[rows[i]], float(scores[i])) for i in order]


def main(argv: list[str] | None = None) -> int:
    from copilot.config import load_settings
    from copilot.registry import load_registry
    from copilot.retrieval.embed import TransformerEmbedder
    from copilot.retrieval.settings import load_retrieval_settings
    from copilot.runtime import cap_threads

    cap_threads(load_settings().threads)
    registry, settings = load_registry(), load_retrieval_settings()
    keys = dict.fromkeys(registry.embedders.values())  # one index per distinct model
    embedders = [TransformerEmbedder(registry.models[k], settings.max_tokens, settings.batch_size)
                 for k in keys]
    if "--update" in (sys.argv[1:] if argv is None else argv):
        from copilot.ingest.settings import load_io_settings
        from copilot.retrieval.incremental import update_index

        found = update_index(embedders, settings.sentences_per_chunk,
                             batch_size=load_io_settings()["index"]["batch_size"])
        print(", ".join(f"{name} {value}" for name, value in found.items() if name != "bad"))
        return 0
    chunks = build_index(embedders, settings.sentences_per_chunk)
    with sqlite3.connect(INDEX_DIR / DATABASE) as db:
        ingested = len(record_rows.read(db))
    print(f"indexed {len(chunks)} chunks with {', '.join(keys)} and {ingested} records into "
          f"{INDEX_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
