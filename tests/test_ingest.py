import asyncio
import json
import threading
import time

import numpy
import pytest

from copilot.engine.provider import RateLimited
from copilot.ingest import events, runner, scale, synthetic
from copilot.ingest.settings import load_io_settings
from copilot.ingest.source import SlowSource
from copilot.retrieval.incremental import update_index
from copilot.retrieval.index import DATABASE, Index, build_index, vector_files
from copilot.domain.errors import DataError


def event(number, **change):
    return {"event_id": f"E-{number}", "entity_id": "X", "event_type": "UPDATE",
            "occurred_at_utc": f"2026-11-01T10:00:{number % 60:02d}Z", "payload": {"n": number},
            "trace_id": "T", "source_version": 1, **change}


def write(path, lines):
    path.write_bytes(b"".join((json.dumps(l).encode() if isinstance(l, dict) else l) + b"\n"
                              for l in lines))
    return path


def load(path, db=None, batch=3, limit=1000, **options):
    db = db or events.connect(":memory:")
    return db, events.ingest(path, db, batch, limit, **options)


# ---- the event stream -------------------------------------------------------

def test_the_supplied_sample_is_read_with_its_faults_reported():
    db, found = load(events.SAMPLE, batch=100, limit=65536)
    assert (found["lines"], found["accepted"], found["conflicts"], found["quarantined"]) \
        == (1250, 1100, 149, 1)
    assert db.execute("SELECT line, reason FROM quarantine").fetchall() \
        == [(111, "malformed_json")]
    order = [(r[1], r[0]) for r in events.replay(db)]
    assert order == sorted(order) and len(order) == 1100


@pytest.mark.parametrize("line,reason", [
    (b"{oops", "malformed_json"), (b"[1]", "not_an_object"), (b"\xff\xfe", "not_utf8"),
    (b'{"a": 1, "a": 2}', "unsafe_json"), (b'{"a": NaN}', "unsafe_json"),
    (b"[" * 900, "malformed_json"),
    (json.dumps(event(1, source_version="1")).encode(), "invalid_field"),
    (json.dumps(event(1, occurred_at_utc="2026-11-01T10:00:00")).encode(), "invalid_field"),
    (json.dumps(event(1, payload=[1])).encode(), "invalid_field"),
    (b"x" * 5000, "line_too_long")])
def test_a_bad_line_is_set_aside_and_reading_goes_on(tmp_path, line, reason):
    db, found = load(write(tmp_path / "a", [event(1), line, event(2)]))
    assert found["accepted"] == 2 and found["quarantined"] == 1
    assert db.execute("SELECT line, reason FROM quarantine").fetchall() == [(2, reason)]


def test_set_aside_lines_keep_no_content(tmp_path):
    secret = b'{"event_id": "E-1", "password": "hunter2"'
    db, _ = load(write(tmp_path / "a", [secret]))
    assert "hunter2" not in "\n".join(db.iterdump())


def test_the_first_copy_of_an_id_is_kept_and_every_conflict_reported(tmp_path):
    first = event(1)
    reordered = dict(reversed(list(first.items())))
    lines = [first, reordered, event(1, payload={"n": 9}), event(1, payload={"n": 8})]
    for batch in (1, 10):
        db, found = load(write(tmp_path / "a", lines), batch=batch)
        assert (found["accepted"], found["identical_duplicates"], found["conflicts"]) == (1, 1, 2)
        assert json.loads(db.execute("SELECT payload FROM events").fetchone()[0]) == {"n": 1}
        assert [r[0] for r in db.execute("SELECT line FROM conflicts ORDER BY line")] == [3, 4]


def test_replay_orders_by_event_time_then_id(tmp_path):
    lines = [event(3), event(1), event(2, occurred_at_utc="2026-11-01T10:00:01Z"),
             event(4, occurred_at_utc="2026-11-01T15:30:00+05:30")]
    db, _ = load(write(tmp_path / "a", lines))
    assert [r[0] for r in events.replay(db)] == ["E-4", "E-1", "E-2", "E-3"]


def table(db):
    return db.execute("SELECT event_id, content_hash, line FROM events ORDER BY 1").fetchall()


def test_a_stopped_run_resumes_to_the_same_result(tmp_path):
    path = write(tmp_path / "a", [event(n) for n in range(20)] + [b"bad"])
    whole, _ = load(path)
    db, first = load(path, should_stop=lambda: True)
    assert first["stopped"] and first["lines"] == 3
    _, rest = load(path, db)
    assert rest["resumed_after_line"] == 3 and rest["accepted"] == 17
    assert table(db) == table(whole)
    assert load(path, db)[1]["lines"] == 0


def test_appended_lines_are_read_and_a_changed_file_is_read_again(tmp_path):
    path = write(tmp_path / "a", [event(1), event(2)])
    db, _ = load(path)
    path.write_bytes(path.read_bytes() + json.dumps(event(3)).encode() + b"\n")
    assert load(path, db)[1]["lines"] == 1
    write(path, [event(7), event(2)])
    found = load(path, db)[1]
    assert found["lines"] == 2 and "changed" in found["note"] and found["accepted"] == 1


def test_a_very_long_line_is_not_held_in_memory(tmp_path):
    path = tmp_path / "a"
    path.write_bytes(b"x" * 5_000_000 + b"\n" + json.dumps(event(1)).encode())
    db, found = load(path, limit=1000)
    assert found["accepted"] == 1 and found["bytes"] == path.stat().st_size
    assert load(path, db, limit=1000)[1]["lines"] == 0


def test_the_generated_stream_has_exactly_the_faults_it_says(tmp_path):
    written = synthetic.stream(tmp_path / "s", 3000, 1)
    _, found = load(tmp_path / "s", batch=100, limit=65536)
    assert (found["accepted"], found["identical_duplicates"], found["conflicts"],
            found["quarantined"]) == (3000, written["repeats"], written["conflicts"],
                                      written["bad"])


# ---- incremental indexing ---------------------------------------------------

class Embedder:
    key, revision = "fake", "1"

    def __init__(self):
        self.seen = []

    def encode(self, texts, kind):
        self.seen += list(texts)
        return numpy.array([[len(t), sum(map(ord, t)) % 997, 1.0] for t in texts],
                           dtype=numpy.float32)


def contents(folder, corpus):
    index = Index(folder, corpus)
    embedder = Embedder()
    ids, matrix = index._load_vectors(embedder)
    found = (list(index.chunks.values()), ids, matrix.tolist(),
             index.db.execute("SELECT * FROM documents ORDER BY doc_id").fetchall(),
             index.keyword_search('"ledger" OR "each"', index.documents, 20),
             index.vector_search(embedder, "ledger entry", index.documents, 20))
    index.close()
    return found


@pytest.fixture
def corpus(tmp_path):
    folder = tmp_path / "corpus"
    synthetic.corpus(folder, 12, 3)
    return folder


def test_a_first_update_equals_a_full_build(tmp_path, corpus):
    build_index([Embedder()], 2, tmp_path / "full", corpus)
    found = update_index([Embedder()], 2, tmp_path / "step", corpus, batch_size=4)
    assert found["added"] == 12 and found["reused"] == 0
    assert contents(tmp_path / "step", corpus) == contents(tmp_path / "full", corpus)


def test_only_changed_passages_are_embedded_and_the_result_equals_a_rebuild(tmp_path, corpus):
    folder = tmp_path / "step"
    update_index([Embedder()], 2, folder, corpus)
    assert update_index([Embedder()], 2, folder, corpus)["embedded"] == 0
    synthetic.write_document(corpus, 2, 3, revision=1)
    (corpus / "syn-000005.md").unlink()
    synthetic.write_document(corpus, 40, 3)
    embedder = Embedder()
    with pytest.raises(DataError, match="stale"):
        Index(folder, corpus)
    found = update_index([embedder], 2, folder, corpus)
    assert (found["added"], found["changed"], found["removed"]) == (1, 1, 1)
    assert found["embedded"] == len(embedder.seen) < found["chunks"] // 2
    assert all(any(n in t for n in ("note 2", "note 40")) for t in embedder.seen)
    build_index([Embedder()], 2, tmp_path / "full", corpus)
    assert contents(folder, corpus) == contents(tmp_path / "full", corpus)


def test_a_new_chunk_size_or_model_revision_is_noticed(tmp_path, corpus):
    folder = tmp_path / "step"
    update_index([Embedder()], 2, folder, corpus)
    assert update_index([Embedder()], 3, folder, corpus)["chunks_written"] > 0
    build_index([Embedder()], 3, tmp_path / "full", corpus)
    assert contents(folder, corpus) == contents(tmp_path / "full", corpus)
    newer = Embedder()
    newer.revision = "2"
    assert update_index([newer], 3, folder, corpus)["reused"] == 0


def test_a_failed_embedding_leaves_the_old_index_usable(tmp_path, corpus):
    folder = tmp_path / "step"
    update_index([Embedder()], 2, folder, corpus)
    before = (folder / DATABASE).read_bytes(), vector_files(folder, "fake")[0].read_bytes()
    synthetic.write_document(corpus, 2, 3, revision=1)

    class Broken(Embedder):
        def encode(self, texts, kind):
            raise RuntimeError("out of memory")

    with pytest.raises(RuntimeError):
        update_index([Broken()], 2, folder, corpus)
    assert before == ((folder / DATABASE).read_bytes(),
                      vector_files(folder, "fake")[0].read_bytes())


def test_a_malformed_document_stops_a_strict_run_or_is_set_aside(tmp_path):
    folder = tmp_path / "corpus"
    synthetic.corpus(folder, 3, 1, bad=2)
    with pytest.raises(DataError):
        update_index([Embedder()], 2, tmp_path / "a", folder)
    found = update_index([Embedder()], 2, tmp_path / "b", folder, skip_bad=True)
    assert found["documents"] == 3 and [name for name, _ in found["bad"]] \
        == ["zz-bad-001.md", "zz-bad-002.md"]


# ---- the concurrent runner --------------------------------------------------

def go(items, work, concurrency=3, item_timeout=1.0, **options):
    return asyncio.run(runner.run(items, work, concurrency, item_timeout, **options))


def test_results_keep_their_order_and_the_limit_holds():
    source = SlowSource(5, seed=1)
    keys = [f"k{n}" for n in range(20)]
    found = go(keys, source.fetch, concurrency=4)
    assert [o.value for o in found] == keys and [o.index for o in found] == list(range(20))
    assert source.peak_active == 4 and all(o.status == "ok" for o in found)


def test_one_failure_does_not_stop_the_others():
    source = SlowSource(1, broken=frozenset({"b"}))
    found = go(["a", "b", "c"], source.fetch)
    assert [o.status for o in found] == ["ok", "failed", "ok"]
    assert found[1].error == "ConnectionError" and found[1].value is None


def test_a_slow_item_times_out_after_its_retries():
    source = SlowSource(1, hangs=frozenset({"b"}))
    found = go(["a", "b"], source.fetch, item_timeout=0.05, retries=2, backoff=0.001)
    assert (found[1].status, found[1].attempts) == ("timeout", 3)
    assert found[0].status == "ok" and source.active == 0


def test_a_rate_limit_is_retried_and_other_errors_are_not():
    source = SlowSource(1, limited_every=1)
    found = go(["a"], source.fetch, retries=2, backoff=0.001)
    assert (found[0].status, found[0].attempts) == ("ok", 2)
    assert go(["a"], SlowSource(1, limited_every=1).fetch, retries=0)[0].error == "RateLimited"
    broken = go(["a"], SlowSource(1, broken=frozenset("a")).fetch, retries=2)
    assert broken[0].attempts == 1


def test_the_whole_run_can_be_cut_short():
    source = SlowSource(1, hangs=frozenset({"b"}))
    found = go(["a", "b", "c", "d"], source.fetch, concurrency=1, item_timeout=10,
               total_timeout=0.1)
    assert [o.status for o in found] == ["ok", "cancelled", "cancelled", "cancelled"]
    assert source.active == 0


def test_cancelling_the_run_cancels_the_work_in_progress():
    source = SlowSource(1, hangs=frozenset({"a", "b"}))

    async def main():
        task = asyncio.create_task(runner.run(["a", "b"], source.fetch, 2, 10))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert source.active == 0


def test_computing_work_in_a_thread_does_not_block_the_loop():
    async def main():
        gaps, last = [], time.perf_counter()

        async def tick():
            nonlocal last
            while True:
                await asyncio.sleep(0.005)
                now = time.perf_counter()
                gaps.append(now - last)
                last = now

        ticking = asyncio.create_task(tick())
        thread = await runner.in_thread(None, lambda: (time.sleep(0.2),
                                                       threading.get_ident())[1])
        ticking.cancel()
        return thread, gaps

    thread, gaps = asyncio.run(main())
    assert thread != threading.get_ident() and len(gaps) > 10 and max(gaps) < 0.15


def test_an_empty_run_and_a_bad_limit():
    assert go([], SlowSource(1).fetch) == []
    with pytest.raises(ValueError):
        go(["a"], SlowSource(1).fetch, concurrency=0)


# ---- the batch and the report -----------------------------------------------

def test_batch_replies_stay_with_their_requests():
    from concurrent.futures import ThreadPoolExecutor

    from copilot.domain.dataset import load_dataset
    from copilot.ingest import batch

    queries = load_dataset().all("batch_queries")

    class Engine:
        def handle(self, body, fresh=False):
            assert body["dry_run"] and fresh
            return {"request_id": body["request_id"], "answer": body["user_prompt"],
                    "evidence": [], "decision": {"state": "answered", "route": "x",
                                                 "models": []}}

    actor = lambda session: {"session_id": session, "role": "advisor", "tenant_id": "T-01"}
    with ThreadPoolExecutor(1) as executor:
        found = asyncio.run(batch.run_batch(
            queries, Engine(), actor, SlowSource(2, broken=frozenset({"B-03"})), executor,
            load_io_settings()["runner"], 4))
    assert [i["request_id"] for i in found] == [q.request_id for q in queries]
    assert [i["answer"] for i in found if i["status"] == "ok"] \
        == [q.user_prompt for q in queries if q.request_id != "B-03"]
    assert found[2]["status"] == "failed" and found[2]["state"] is None


def test_the_report_has_the_supplied_columns():
    from copilot import paths

    template = (paths.STARTER_PACK / "templates" / "06_system_io.csv").read_text("utf-8-sig")
    assert ",".join(scale.COLUMNS) == template.strip()


def test_a_stream_and_a_fetch_measurement_run(tmp_path):
    stream = scale.one({"kind": "stream", "events": 2000, "batch": 100}, tmp_path / "w")[0]
    assert stream["num_docs"] > 2000 and stream["failed_records"] == 2
    fetch = scale.one({"kind": "fetch", "concurrency": 8}, tmp_path / "w")[0]
    assert fetch["concurrency"] == 8 and fetch["failed_records"] == 5
    assert not (tmp_path / "w").exists()
