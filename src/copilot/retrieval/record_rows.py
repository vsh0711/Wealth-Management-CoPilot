"""The JSON fixtures as rows of the index, each with its source and access details.

Every record gets a chunk ID, the ID and version of its file, the access rule that lookup
applies to it, and its own date and status where it has them. Policy search does not read
this table: records are fetched by exact ID (R3), under the session's permission.
"""

import sqlite3
from pathlib import Path

from copilot.domain.dataset import SOURCES, load_dataset
from copilot.domain.record_text import describe_record
from copilot.retrieval.documents import stable_hash
from copilot.retrieval.lookup import CLIENT_COLLECTIONS, MATCH_FIELDS, TIME_FIELDS

TABLE = "records"
COLUMNS = ("chunk_id", "document_id", "source_version", "acl", "effective_date", "status",
           "record_id", "collection", "text", "content_hash")
SCHEMA = f"CREATE TABLE IF NOT EXISTS {TABLE} (chunk_id TEXT PRIMARY KEY, " \
    + ", ".join(f"{c} TEXT" for c in COLUMNS[1:]) + ")"


def _acl(data, collection: str, record) -> str:
    """"client:<tenant>" for client records, else "operational", as lookup enforces it."""
    if collection not in CLIENT_COLLECTIONS:
        return "operational"
    client = data.get("plans", record.plan_id).client_id if collection == "contributions" \
        else record.client_id
    try:
        return f"client:{data.tenant_of_client(client)}"
    except LookupError:
        return "client:unknown"  # lookup denies it to everyone


def rows(data_dir: Path) -> list[tuple]:
    data = load_dataset(data_dir)
    versions = {name: stable_hash((data_dir / name).read_text(encoding="utf-8"))
                for name, *_ in SOURCES.values()}
    found = []
    for collection in MATCH_FIELDS:
        filename = SOURCES[collection][0]
        for record_id, record in data.tables[collection].items():
            when = next((getattr(record, f) for f in TIME_FIELDS
                         if getattr(record, f, None) is not None), None)
            status = getattr(record, "status", None)
            text = describe_record(record)
            found.append((f"record:{collection}/{record_id}", filename, versions[filename],
                          _acl(data, collection, record),
                          None if when is None else when.date().isoformat(),
                          None if status is None else str(status), str(record_id), collection,
                          text, stable_hash(text)))
    return sorted(found)


def write(database: sqlite3.Connection, data_dir: Path) -> dict:
    """Bring the table in line with the fixtures, writing only the rows that differ."""
    database.execute(SCHEMA)
    wanted = {r[0]: r for r in rows(data_dir)}
    old = {r[0]: r for r in database.execute(f"SELECT * FROM {TABLE}")}
    stale = [k for k in old if old[k] != wanted.get(k)]
    changed = [row for k, row in wanted.items() if old.get(k) != row]
    database.executemany(f"DELETE FROM {TABLE} WHERE chunk_id = ?", [(k,) for k in stale])
    database.executemany(f"INSERT INTO {TABLE} VALUES ({','.join('?' * len(COLUMNS))})",
                         changed)
    return {"records": len(wanted), "records_written": len(changed),
            "records_deleted": len(stale)}


def read(database: sqlite3.Connection) -> dict[str, dict]:
    """{chunk ID: row}; empty for an index built before records were ingested."""
    if not database.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (TABLE,)).fetchone():
        return {}
    return {r[0]: dict(zip(COLUMNS, r)) for r in database.execute(f"SELECT * FROM {TABLE}")}
