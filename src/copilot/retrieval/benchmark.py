"""Measure load time, memory, query latency and passage throughput for each embedder setup.

    uv run python -m copilot.retrieval.benchmark

Each setup runs in its own process so memory figures do not mix. Quality is not measured here.
"""

import argparse
import json
import subprocess
import sys
import time

from copilot import paths

SETUPS = {"default-only": ("default",), "hinglish-only": ("hinglish",),
          "both-loaded": ("default", "hinglish")}
QUERY_RUNS = 100
PASSAGE_COUNT = 1000


def measure(setup: str) -> dict:
    import psutil

    from copilot.config import load_settings
    from copilot.registry import load_registry
    from copilot.retrieval.documents import chunk_document, load_corpus
    from copilot.retrieval.embed import TransformerEmbedder
    from copilot.retrieval.evaluate import percentile
    from copilot.retrieval.settings import load_retrieval_settings
    from copilot.runtime import cap_threads

    cap_threads(load_settings().threads)
    import transformers  # noqa: F401  imported before the baseline, so it is not counted as model memory

    process = psutil.Process()
    mb = lambda: process.memory_info().rss / 1e6
    registry, settings = load_registry(), load_retrieval_settings()
    texts = [f"{c.title}. {c.text}" for d in load_corpus().values()
             for c in chunk_document(d, settings.sentences_per_chunk)]
    passages = (texts * (PASSAGE_COUNT // len(texts) + 1))[:PASSAGE_COUNT]

    baseline = peak = mb()
    result = {"setup": setup, "baseline_rss_mb": round(baseline), "models": []}
    embedders = []
    for slot in SETUPS[setup]:
        embedder = TransformerEmbedder(registry.embedder(slot), settings.max_tokens,
                                       settings.batch_size)
        started = time.perf_counter()
        embedder.load()
        embedder.encode(["warm up"], "query")
        entry = {"key": embedder.key, "load_s": round(time.perf_counter() - started, 2)}
        latencies = []
        for i in range(QUERY_RUNS):
            started = time.perf_counter()
            embedder.encode([texts[i % len(texts)][:90]], "query")
            latencies.append((time.perf_counter() - started) * 1000)
        entry["query_p50_ms"] = round(percentile(latencies, 0.50), 2)
        entry["query_p95_ms"] = round(percentile(latencies, 0.95), 2)
        started = time.perf_counter()
        for i in range(0, len(passages), settings.batch_size):
            embedder.encode(passages[i:i + settings.batch_size], "passage")
            peak = max(peak, mb())  # sampled between batches
        entry["passages_per_s"] = round(len(passages) / (time.perf_counter() - started), 1)
        result["models"].append(entry)
        embedders.append(embedder)
    result["sampled_peak_rss_mb"] = round(max(peak, mb()))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--setup", choices=SETUPS, help="measure one setup in this process")
    args = parser.parse_args(argv)
    if args.setup:
        print(json.dumps(measure(args.setup)))
        return 0
    results = []
    for setup in SETUPS:
        run = subprocess.run(
            [sys.executable, "-m", "copilot.retrieval.benchmark", "--setup", setup],
            capture_output=True, text=True, check=True)
        results.append(json.loads(run.stdout.strip().splitlines()[-1]))
        print(json.dumps(results[-1]))
    out = paths.ROOT / "reports" / "embedder_benchmark.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
