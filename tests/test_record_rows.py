"""The JSON fixtures ingested into the index with their source details."""

import json
import shutil
import sqlite3

from copilot import paths
from copilot.retrieval import record_rows
from copilot.retrieval.incremental import update_index
from copilot.retrieval.index import Index, build_index
from copilot.retrieval.lookup import MATCH_FIELDS

DATA = paths.STARTER_PACK / "data"


def test_every_record_keeps_id_version_access_and_chunk_id(tmp_path):
    build_index([], 2, tmp_path)
    index = Index(tmp_path)
    try:
        stored = index.records
        assert {r["collection"] for r in stored.values()} == set(MATCH_FIELDS)
        for chunk_id, row in stored.items():
            assert chunk_id == f"record:{row['collection']}/{row['record_id']}"
            assert row["document_id"].endswith(".json") and len(row["source_version"]) == 64
            assert row["acl"] == "operational" or row["acl"].startswith("client:T-")
        plan = stored["record:plans/PL-101"]
        assert plan["acl"] == "client:T-01" and plan["effective_date"] == "2026-11-01"
        assert stored["record:complaints/CMP-204"]["status"] == "in_review"
        # Records are never part of policy search.
        assert not [c for c in index.chunks if c.startswith("record:")]
    finally:
        index.close()


def test_an_update_writes_only_the_records_that_changed(tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DATA, data)
    build_index([], 2, tmp_path / "index", records=data)
    assert update_index([], 2, tmp_path / "index", records=data)["records_written"] == 0
    file = data / "strategies.json"
    changed = json.loads(file.read_text(encoding="utf-8"))
    rows = changed if isinstance(changed, list) else next(
        v for v in changed.values() if isinstance(v, list))
    rows[0]["status"] = "paused"
    file.write_text(json.dumps(changed), encoding="utf-8")
    found = update_index([], 2, tmp_path / "index", records=data)
    assert 0 < found["records_written"] <= len(rows) and found["records_deleted"] > 0


def test_an_index_without_the_table_still_loads(tmp_path):
    build_index([], 2, tmp_path)
    with sqlite3.connect(tmp_path / "chunks.sqlite") as db:
        db.execute(f"DROP TABLE {record_rows.TABLE}")
    index = Index(tmp_path)
    assert index.records == {}
    index.close()
