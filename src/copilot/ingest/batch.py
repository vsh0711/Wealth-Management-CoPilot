"""Run the ten supplied batch queries with bounded concurrency.

    uv run python -m copilot.ingest.batch                       # compare concurrency levels
    uv run python -m copilot.ingest.batch --break-item B-04     # show a partial failure

Each item first waits on a simulated slow source (standing in for fetching its context),
then is answered by the engine. The models run one at a time on their own thread, so only
the waiting overlaps. Nothing is saved: every request is a dry run.
"""

import argparse
import asyncio
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.ingest import runner
from copilot.ingest.settings import load_io_settings
from copilot.ingest.source import SlowSource
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

OUT_FILE = paths.EVAL_DIR / "io" / "batch.json"
# Batch items name a tenant, not a person; they run as that tenant's test advisor.
SESSIONS = {"T-01": "S-ADV", "T-02": "S-ADV-T02"}
SOURCE_DELAY_MS = 500


def request_for(query, actor) -> dict:
    session = SESSIONS.get(query.tenant_id)
    if session is None:
        raise DataError(f"{query.request_id}: no test session for {query.tenant_id}")
    return {"request_id": query.request_id, "user_prompt": query.user_prompt,
            "actor": actor(session), "dry_run": True}


async def run_batch(queries, engine, actor, source, executor, settings: dict,
                    concurrency: int) -> list[dict]:
    async def work(query):
        await source.fetch(query.request_id)
        return await runner.in_thread(executor, lambda: engine.handle(
            request_for(query, actor), fresh=True))

    found = await runner.run(
        queries, work, concurrency, settings["item_timeout_seconds"],
        settings["total_timeout_seconds"], settings["retries"], settings["backoff_seconds"])
    items = []
    for query, outcome in zip(queries, found):
        response = outcome.value
        if response is not None and response["request_id"] != query.request_id:
            raise DataError(f"{query.request_id} was given the reply to another request")
        items.append({
            "request_id": query.request_id, "status": outcome.status, "error": outcome.error,
            "attempts": outcome.attempts, "ms": outcome.ms,
            "state": response and response["decision"]["state"],
            "route": response and response["decision"]["route"],
            "sources": response and [e["source"] for e in response["evidence"]],
            "model_ms": response and round(sum(m["latency_ms"]
                                               for m in response["decision"]["models"]), 3),
            "answer": response and response["answer"],
            # The whole log of this request: models, search, tools, budget and reasons.
            "decision": response and response["decision"],
            "metrics": response and response.get("metrics")})
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--break-item", help="make the source fail for this request ID")
    parser.add_argument("--out", type=Path, default=OUT_FILE)
    args = parser.parse_args(argv)
    settings = load_io_settings()
    broken = frozenset({args.break_item} if args.break_item else ())
    try:
        # Models and databases live on the one thread that uses them.
        with ThreadPoolExecutor(max_workers=1) as executor:
            def make():
                from copilot.agent.store import Store
                from copilot.engine.build import Parts

                parts = Parts()
                return parts, parts.engine(log=None, agent=parts.new_agent(Store()))

            parts, engine = executor.submit(make).result()
            queries = parts.data.all("batch_queries")
            runs = []
            with MemoryMonitor(parts.project.ram_cap_gb) as memory:
                # One pass first, so that no level pays for first-use start-up.
                levels = settings["scale"]["concurrency"]
                repeats = 1 if args.break_item else settings["scale"]["batch_repeats"]
                # Rounds alternate the levels, so that a slow spell does not fall on one.
                for level in (None, *(levels * repeats)):
                    source = SlowSource(SOURCE_DELAY_MS, settings["scale"]["seed"],
                                        broken=broken)
                    began = time.perf_counter()
                    items = asyncio.run(run_batch(queries, engine, parts.actor, source,
                                                  executor, settings["runner"], level or 1))
                    seconds = round(time.perf_counter() - began, 3)
                    if level is None:
                        continue
                    ok = sum(i["status"] == "ok" for i in items)
                    runs.append({"concurrency": level, "seconds": seconds, "ok": ok,
                                 "model_seconds": round(sum(i["model_ms"] or 0
                                                            for i in items) / 1000, 3),
                                 "items": items, "most_at_once": source.peak_active})
                    print(f"concurrency {level}: {seconds} s, {ok}/{len(items)} ok")
                memory.check()
        states = [[i["state"] for i in r["items"]] for r in runs]
        medians = {str(level): round(statistics.median(
            r["seconds"] for r in runs if r["concurrency"] == level), 3) for level in levels}
        print(f"median seconds by concurrency: {medians}")
        result = {"source_delay_ms": SOURCE_DELAY_MS, "broken_item": args.break_item,
                  "repeats": repeats, "median_seconds": medians,
                  "same_states_at_every_level": all(s == states[0] for s in states),
                  "peak_ram_gib": round(memory.peak_gib, 3), "runs": runs,
                  "environment": trainer.environment()}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        trainer.write_json(args.out, result)
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
