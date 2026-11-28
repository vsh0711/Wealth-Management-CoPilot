"""The scale test: index and stream generated data and record what it cost.

    uv run python -m copilot.ingest.scale

Each measurement runs in its own process, so that its peak memory is its own. Generated
files go under artifacts/io/scale and are removed afterwards; the real index is not touched.
"""

import argparse
import asyncio
import csv
import json
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy

from copilot import paths
from copilot.config import load_settings
from copilot.domain.errors import DataError, DomainError
from copilot.ingest import events, runner, synthetic
from copilot.ingest.settings import load_io_settings
from copilot.ingest.source import SlowSource
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

WORK_DIR = paths.ARTIFACTS_DIR / "io" / "scale"
OUT_DIR = paths.EVAL_DIR / "io"
COLUMNS = ("run_id", "num_docs", "num_bytes", "batch_size", "concurrency", "index_seconds",
           "throughput_docs_sec", "p50_ms", "p95_ms", "peak_ram_mb", "failed_records", "notes")


def percentiles(values: list[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    return (round(float(numpy.percentile(values, 50)), 3),
            round(float(numpy.percentile(values, 95)), 3))


def row(run_id, count, size, batch, concurrency, seconds, times, peak, failed, notes) -> dict:
    p50, p95 = percentiles(times)
    return dict(zip(COLUMNS, (run_id, count, size, batch, concurrency, round(seconds, 3),
                              round(count / seconds, 1) if seconds else 0, p50, p95,
                              round(peak, 1), failed, notes)))


def folder_bytes(folder: Path) -> int:
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


def _embedder(batch: int):
    from copilot.registry import load_registry
    from copilot.retrieval.embed import TransformerEmbedder
    from copilot.retrieval.settings import load_retrieval_settings

    settings = load_retrieval_settings()
    found = TransformerEmbedder(load_registry().embedder("default"), settings.max_tokens, batch)
    found.encode(["warm up"], "passage")  # loading is not part of the timing
    return found, settings


def measure_index(spec: dict, work: Path) -> list[dict]:
    """A full index build; with `incremental`, then an update and searches on the result."""
    from copilot.retrieval.incremental import update_index

    settings = load_io_settings()["scale"]
    count, batch = spec["documents"], spec["batch"]
    corpus, index = work / "corpus", work / "index"
    synthetic.corpus(corpus, count, settings["seed"], settings["bad_documents"])
    embedder, retrieval = _embedder(batch)
    size, times, found = folder_bytes(corpus), [], []
    with MemoryMonitor(load_settings().ram_cap_gb) as memory:
        began = time.perf_counter()
        built = update_index([embedder], retrieval.sentences_per_chunk, index, corpus, batch,
                             skip_bad=True, on_batch=times.append)
        seconds = time.perf_counter() - began
        memory.check()
    found.append(row(f"index-{count}-b{batch}", count, size, batch, 1, seconds, times,
                     memory.peak_bytes / 1024**2, len(built["bad"]),
                     f"full build; {built['chunks']} passages; times are per embedding batch"))
    if spec.get("incremental"):
        share = max(1, int(count * settings["changed_share"]))
        for number in range(1, share + 1):
            synthetic.write_document(corpus, number, settings["seed"], revision=1)
            (corpus / f"syn-{count - number + 1:06d}.md").unlink()
            synthetic.write_document(corpus, count + number, settings["seed"])
        size, times = folder_bytes(corpus), []
        with MemoryMonitor(load_settings().ram_cap_gb) as memory:
            began = time.perf_counter()
            updated = update_index([embedder], retrieval.sentences_per_chunk, index, corpus,
                                   batch, skip_bad=True, on_batch=times.append)
            seconds = time.perf_counter() - began
            memory.check()
        found.append(row(
            f"update-{count}-b{batch}", count, size, batch, 1, seconds, times,
            memory.peak_bytes / 1024**2, len(updated["bad"]),
            f"incremental: {updated['changed']} changed, {updated['added']} added, "
            f"{updated['removed']} removed; {updated['embedded']} passages embedded, "
            f"{updated['reused']} reused"))
        found += measure_search(index, corpus, embedder, count, settings, work)
    return found


def measure_search(index_dir, corpus, embedder, count, settings, work) -> list[dict]:
    from copilot.retrieval.index import Index
    from copilot.retrieval.retrievers import keyword_query

    # Index refuses malformed files, so the searches read a copy without them.
    clean = work / "clean"
    clean.mkdir()
    for file in corpus.glob("syn-*.md"):
        shutil.copy(file, clean / file.name)
    queries = [synthetic.sentence(random.Random(f"q{n}"))
               for n in range(settings["queries"])]
    with MemoryMonitor(load_settings().ram_cap_gb) as memory:
        index = Index(index_dir, clean)
        allowed = list(index.documents)
        searches = {"keyword": lambda q: index.keyword_search(keyword_query(q), allowed, 20),
                    "vector": lambda q: index.vector_search(embedder, q, allowed, 20)}
        found = []
        for name, search in searches.items():
            times, began = [], time.perf_counter()
            for query in queries:
                started = time.perf_counter()
                search(query)
                times.append((time.perf_counter() - started) * 1000)
            seconds = time.perf_counter() - began
            first = times[0]
            result = row(f"search-{name}-{count}", len(allowed), folder_bytes(index_dir), 1, 1,
                         seconds, times[1:], 0, 0,
                         f"{len(queries)} {name} searches; times are per search; first search "
                         f"{first:.0f} ms and is left out; throughput column is searches/s")
            result["throughput_docs_sec"] = round(len(queries) / seconds, 1)
            found.append(result)
        memory.check()
        index.close()
    for result in found:
        result["peak_ram_mb"] = round(memory.peak_bytes / 1024**2, 1)
    return found


def measure_stream(spec: dict, work: Path) -> list[dict]:
    settings, stream = load_io_settings()["scale"], load_io_settings()["stream"]
    count, batch = spec["events"], spec["batch"]
    file = work / "events.ndjson"
    written = synthetic.stream(file, count, settings["seed"])
    with MemoryMonitor(load_settings().ram_cap_gb) as memory:
        db = events.connect(work / "events.sqlite")
        done = events.ingest(file, db, batch, stream["max_line_bytes"])
        db.close()
        memory.check()
    expected = (count, written["repeats"], written["conflicts"], written["bad"])
    got = (done["accepted"], done["identical_duplicates"], done["conflicts"],
           done["quarantined"])
    if expected != got:
        raise DataError(f"stream counts differ: wrote {expected}, read {got}")
    result = row(
        f"stream-{count}-b{batch}", done["lines"], done["bytes"], batch, 1, done["seconds"], [],
        memory.peak_bytes / 1024**2, done["quarantined"],
        f"events, not documents; {done['accepted']} stored, {done['identical_duplicates']} "
        f"repeats, {done['conflicts']} conflicts; times are per saved batch")
    result["p50_ms"], result["p95_ms"] = done["p50_batch_ms"], done["p95_batch_ms"]
    return [result]


def measure_fetch(spec: dict, work: Path) -> list[dict]:
    """Read and parse documents through the slow source, a limited number at once."""
    from copilot.retrieval.documents import parse_document

    settings, limits = load_io_settings()["scale"], load_io_settings()["runner"]
    count, level = settings["fetches"], spec["concurrency"]
    corpus = work / "corpus"
    synthetic.corpus(corpus, count, settings["seed"], settings["bad_documents"])
    files = sorted(corpus.glob("*.md"))
    source = SlowSource(settings["delay_ms"], settings["seed"], limited_every=50)

    async def work_on(path):
        await source.fetch(path.name)
        # Parsing runs off the event loop.
        return await runner.in_thread(None, parse_document, path)

    with MemoryMonitor(load_settings().ram_cap_gb) as memory:
        began = time.perf_counter()
        found = asyncio.run(runner.run(files, work_on, level, limits["item_timeout_seconds"],
                                       None, limits["retries"], limits["backoff_seconds"]))
        seconds = time.perf_counter() - began
        memory.check()
    failed = sum(o.status != "ok" for o in found)
    retried = sum(o.attempts > 1 for o in found)
    return [row(f"fetch-{count}-c{level}", len(files), folder_bytes(corpus), 1, level, seconds,
                [o.ms for o in found], memory.peak_bytes / 1024**2, failed,
                f"simulated source, typical delay {settings['delay_ms']} ms; {retried} retried "
                f"after a rate limit; at most {source.peak_active} at once; times are per item")]


MEASURES = {"index": measure_index, "stream": measure_stream, "fetch": measure_fetch}


def plan(settings: dict) -> list[dict]:
    found = [{"kind": "index", "documents": n, "batch": b,
              "incremental": b == settings["index_batches"][1]}
             for n in settings["documents"] for b in settings["index_batches"]]
    found += [{"kind": "stream", "events": n, "batch": b}
              for n in settings["events"] for b in settings["stream_batches"]]
    return found + [{"kind": "fetch", "concurrency": c} for c in settings["concurrency"]]


def one(spec: dict, work: Path = WORK_DIR) -> list[dict]:
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        return MEASURES[spec["kind"]](spec, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--one", help="one measurement as JSON (used by this command itself)")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        from copilot.runtime import cap_threads

        cap_threads(load_settings().threads)
        if args.one:
            print("RESULT " + json.dumps(one(json.loads(args.one))))
            return 0
        settings, rows = load_io_settings()["scale"], []
        for spec in plan(settings):
            done = subprocess.run(
                [sys.executable, "-m", "copilot.ingest.scale", "--one", json.dumps(spec)],
                capture_output=True, text=True, encoding="utf-8", timeout=1800)
            lines = [l for l in done.stdout.splitlines() if l.startswith("RESULT ")]
            if done.returncode or not lines:
                raise DataError(f"{spec} failed: {done.stdout[-500:]}{done.stderr[-500:]}")
            for found in json.loads(lines[0][7:]):
                rows.append(found)
                print(", ".join(f"{k}={found[k]}" for k in COLUMNS[:-1]), flush=True)
        write_csv(args.out / "06_system_io.csv", rows)
        trainer.write_json(args.out / "scale_environment.json",
                           {"settings": settings, "environment": trainer.environment()})
    except (DomainError, ValueError, OSError, subprocess.SubprocessError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"{len(rows)} rows written to {args.out / '06_system_io.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
