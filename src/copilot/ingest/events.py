"""Read an event stream (KN-027) line by line into a local database.

    uv run python -m copilot.ingest.events                # the supplied sample
    uv run python -m copilot.ingest.events FILE --db OUT

Memory does not grow with the file. A bad line is set aside with its number and a reason
code, never its text. A repeated event ID keeps the first copy; an identical repeat is
counted and a different one is reported as a conflict. Replay is ordered by event time, then
ID. A stopped run resumes after its last saved batch.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path

import numpy

from copilot import paths
from copilot.domain import parsing as p
from copilot.domain.errors import DataError, DomainError
from copilot.ingest.settings import load_io_settings
from copilot.retrieval.documents import stable_hash

SAMPLE = paths.STARTER_PACK / "data" / "sample_event_stream.ndjson"
EVENTS_DB = paths.ARTIFACTS_DIR / "io" / "events.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY, content_hash TEXT NOT NULL, entity_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL, event_type TEXT NOT NULL, source_version INTEGER NOT NULL,
    trace_id TEXT NOT NULL, payload TEXT NOT NULL, source TEXT NOT NULL, line INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS replay_order ON events (occurred_at, event_id);
CREATE TABLE IF NOT EXISTS quarantine (
    source TEXT NOT NULL, line INTEGER NOT NULL, reason TEXT NOT NULL,
    PRIMARY KEY (source, line));
CREATE TABLE IF NOT EXISTS conflicts (
    source TEXT NOT NULL, line INTEGER NOT NULL, event_id TEXT NOT NULL,
    kept_hash TEXT NOT NULL, other_hash TEXT NOT NULL, PRIMARY KEY (source, line));
CREATE TABLE IF NOT EXISTS checkpoints (
    source TEXT PRIMARY KEY, bytes INTEGER NOT NULL, line INTEGER NOT NULL,
    prefix_hash TEXT NOT NULL);
"""


class BadLine(Exception):
    """A line that cannot be used; the message is a short reason code."""


def parse_line(raw: bytes) -> dict:
    try:
        row = json.loads(raw.decode("utf-8"), parse_constant=p._reject_constant,
                         object_pairs_hook=p._reject_repeated_keys)
    except UnicodeDecodeError as exc:
        raise BadLine("not_utf8") from exc
    except DataError as exc:
        raise BadLine("unsafe_json") from exc
    except (ValueError, RecursionError) as exc:
        raise BadLine("malformed_json") from exc
    if not isinstance(row, dict):
        raise BadLine("not_an_object")
    try:
        found = {"event_id": p.text(row, "event_id"), "entity_id": p.text(row, "entity_id"),
                 "occurred_at": p.utc_time(row, "occurred_at_utc")
                 .strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                 "event_type": p.text(row, "event_type"),
                 "source_version": p.whole(row, "source_version", 0),
                 "trace_id": p.text(row, "trace_id")}
    except (DataError, OverflowError) as exc:
        raise BadLine("invalid_field") from exc
    if not isinstance(row.get("payload"), dict):
        raise BadLine("invalid_field")
    # The same content gives the same fingerprint, whatever the key order or spacing.
    canonical = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    try:
        found["content_hash"] = stable_hash(canonical)
    except UnicodeEncodeError as exc:
        raise BadLine("not_utf8") from exc
    found["payload"] = json.dumps(row["payload"], sort_keys=True, ensure_ascii=False)
    return found


def connect(path: Path | str) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def _resume(db, source: str, handle) -> tuple[int, int, "hashlib._Hash", str | None]:
    """Where to continue: only if the bytes already read are unchanged."""
    row = db.execute("SELECT bytes, line, prefix_hash FROM checkpoints WHERE source = ?",
                     (source,)).fetchone()
    digest = hashlib.sha256()
    if row is None:
        return 0, 0, digest, None
    left = row[0]
    while left and (piece := handle.read(min(left, 1 << 20))):
        digest.update(piece)
        left -= len(piece)
    if left or digest.hexdigest() != row[2]:
        handle.seek(0)
        return 0, 0, hashlib.sha256(), "the file changed, so it was read again from the start"
    return row[0], row[1], digest, None


def ingest(path: Path, db: sqlite3.Connection, batch_size: int, max_line_bytes: int,
           resume: bool = True, should_stop=lambda: False, source: str | None = None) -> dict:
    source = source or path.name
    began = time.perf_counter()
    counts = dict.fromkeys(("lines", "bytes", "accepted", "identical_duplicates", "conflicts",
                            "quarantined", "blank"), 0)
    batch_ms, events, bad = [], [], []

    with open(path, "rb") as handle:
        offset, number, digest, note = _resume(db, source, handle) if resume else \
            (0, 0, hashlib.sha256(), None)
        started_at = number

        def save():
            nonlocal events, bad
            t = time.perf_counter()
            with db:  # one transaction: rows and checkpoint are saved together or not at all
                ids = [e["event_id"] for e in events]
                marks = ",".join("?" * len(ids))
                known = dict(db.execute(
                    f"SELECT event_id, content_hash FROM events WHERE event_id IN ({marks})",
                    ids)) if ids else {}
                new, clashes = [], []
                for e in events:
                    kept = known.get(e["event_id"])
                    if kept is None:
                        known[e["event_id"]] = e["content_hash"]
                        new.append((e["event_id"], e["content_hash"], e["entity_id"],
                                    e["occurred_at"], e["event_type"], e["source_version"],
                                    e["trace_id"], e["payload"], source, e["line"]))
                    elif kept == e["content_hash"]:
                        counts["identical_duplicates"] += 1
                    else:
                        clashes.append((source, e["line"], e["event_id"], kept,
                                        e["content_hash"]))
                db.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)", new)
                db.executemany("INSERT OR IGNORE INTO conflicts VALUES (?,?,?,?,?)", clashes)
                db.executemany("INSERT OR REPLACE INTO quarantine VALUES (?,?,?)", bad)
                db.execute("INSERT OR REPLACE INTO checkpoints VALUES (?,?,?,?)",
                           (source, offset, number, digest.hexdigest()))
            counts["accepted"] += len(new)
            counts["conflicts"] += len(clashes)
            counts["quarantined"] += len(bad)
            batch_ms.append((time.perf_counter() - t) * 1000)
            events, bad = [], []

        stopped = False
        for raw, parts in _lines(handle, max_line_bytes, digest):
            number += 1
            offset += parts
            counts["lines"] += 1
            counts["bytes"] += parts
            if raw is None:
                bad.append((source, number, "line_too_long"))
            elif not raw.strip():
                counts["blank"] += 1
            else:
                try:
                    events.append({**parse_line(raw), "line": number})
                except BadLine as exc:
                    bad.append((source, number, str(exc)))
            if len(events) + len(bad) >= batch_size:
                save()
                if should_stop():
                    stopped = True
                    break
        if not stopped:
            save()

    seconds = time.perf_counter() - began
    return {**counts, "resumed_after_line": started_at, "stopped": stopped, "note": note,
            "batch_size": batch_size, "seconds": round(seconds, 3),
            "p50_batch_ms": round(float(numpy.percentile(batch_ms, 50)), 3) if batch_ms else 0,
            "p95_batch_ms": round(float(numpy.percentile(batch_ms, 95)), 3) if batch_ms else 0}


def _lines(handle, limit: int, digest):
    """Yield (line or None if longer than `limit`, bytes consumed), hashing everything read."""
    while raw := handle.readline(limit + 1):
        digest.update(raw)
        size = len(raw)
        if size <= limit or (size == limit + 1 and raw.endswith(b"\n")):
            yield raw, size
            continue
        while not raw.endswith(b"\n") and (raw := handle.readline(limit)):
            digest.update(raw)
            size += len(raw)
        yield None, size


def entity_events(path: Path, entity_id: str, latest: int) -> tuple[int, list[dict]]:
    """How many stored events an entity has, and the latest of them in replay order.

    Opened read-only: asking never creates or changes the store."""
    if not Path(path).is_file():
        return 0, []
    db = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        total = db.execute("SELECT COUNT(*) FROM events WHERE entity_id = ?",
                           (entity_id,)).fetchone()[0]
        rows = db.execute(
            "SELECT event_id, occurred_at, event_type FROM events WHERE entity_id = ? "
            "ORDER BY occurred_at DESC, event_id DESC LIMIT ?", (entity_id, latest)).fetchall()
    finally:
        db.close()
    return total, [{"event_id": e, "occurred_at_utc": at, "event_type": kind}
                   for e, at, kind in reversed(rows)]


def replay(db: sqlite3.Connection):
    """Stored events in the order to apply them: event time, then event ID."""
    yield from db.execute("SELECT event_id, occurred_at, entity_id, event_type, payload "
                          "FROM events ORDER BY occurred_at, event_id")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", type=Path, default=SAMPLE)
    parser.add_argument("--db", type=Path, default=EVENTS_DB)
    parser.add_argument("--from-start", action="store_true", help="ignore the saved position")
    args = parser.parse_args(argv)
    settings = load_io_settings()["stream"]
    try:
        db = connect(args.db)
        found = ingest(args.file, db, settings["batch_size"], settings["max_line_bytes"],
                       resume=not args.from_start)
    except (DomainError, OSError, sqlite3.Error) as exc:
        print(f"stopped: {exc}")
        return 1
    for name, value in found.items():
        print(f"{name}: {value}")
    for line, reason in db.execute("SELECT line, reason FROM quarantine WHERE source = ? "
                                   "ORDER BY line LIMIT 20", (args.file.name,)):
        print(f"set aside: line {line} ({reason})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
