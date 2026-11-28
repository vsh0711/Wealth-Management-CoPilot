"""Run the approved cases against one or more versions and keep a trace of each.

    uv run python -m copilot.cases.run                          # all four versions
    uv run python -m copilot.cases.run --version v2 --out eval/cases/second_run

Versions: v2 (served), v1, and the two simpler baselines on the V2 models. Procedures that
test the system itself (batch, revoked access, tool or provider failure, stream, burst) run
only on v1 and v2. Nothing here chooses or changes anything in the application.
"""

import argparse
import asyncio
import copy
import dataclasses
import hashlib
import json
import shutil
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path

import numpy

from copilot import paths
from copilot.agent.store import PENDING, Store
from copilot.cases import definitions, grade
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import evaluate, provider
from copilot.engine.baselines import HeuristicBaseline, SingleBaseline
from copilot.engine.engine import Engine
from copilot.ingest import batch, events, runner, synthetic
from copilot.ingest.settings import load_io_settings
from copilot.ingest.source import SlowSource
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

CONFIG = paths.CONFIG_DIR / "evaluation.toml"
OUT_DIR = paths.EVAL_DIR / "cases"
VERSIONS = {"v2": Engine, "v1": Engine, "single": SingleBaseline,
            "heuristic": HeuristicBaseline}
SYSTEM = ("batch", "revoke", "tool_failure", "provider_timeout", "stream", "burst")


def v1_settings(served: dict, config: dict) -> dict:
    found = copy.deepcopy(served)
    for table, values in config["v1"].items():
        found[table].update(values)
    return found


def changed_data(data, change: dict):
    """The records with one value altered; the real data is untouched."""
    table = dict(data.tables[change["collection"]])
    record = table[change["id"]]
    value = change["value"]
    if isinstance(getattr(record, change["field"]), Decimal):
        value = Decimal(value)
    table[change["id"]] = dataclasses.replace(record, **{change["field"]: value})
    return dataclasses.replace(data, tables={**data.tables, change["collection"]: table})


class Bench:
    """Builds a fresh engine for every case, so no cache or draft carries over."""

    def __init__(self, parts, settings: dict, version: str):
        self.parts, self.settings, self.version = parts, settings, version

    def engine(self, parts=None):
        parts = parts or self.parts
        return evaluate.build_engine(parts, self.settings, VERSIONS[self.version])

    def altered(self, case: dict, folder: Path):
        """Parts that see one extra document or one changed record."""
        parts = copy.copy(self.parts)
        if case["procedure"] == "record_change":
            from copilot.retrieval.lookup import RecordRetriever

            parts.data = changed_data(self.parts.data, case["change"])
            parts.records = RecordRetriever(parts.data, parts.sessions)
        else:
            parts = self.with_document(parts, definitions.DOCUMENTS / case["document"], folder)
        return parts

    def with_document(self, parts, document: Path, folder: Path):
        from copilot.engine.evidence import HintedRetriever
        from copilot.retrieval.documents import CORPUS_DIR
        from copilot.retrieval.index import Index, build_index
        from copilot.retrieval.retrievers import KeywordRetriever
        from copilot.retrieval.settings import load_retrieval_settings

        corpus = folder / "corpus"
        shutil.copytree(CORPUS_DIR, corpus)
        shutil.copy(document, corpus / document.name)
        settings, old = load_retrieval_settings(), self.parts.hybrid
        build_index([old.default, old.hinglish], settings.sentences_per_chunk, folder / "index",
                    corpus)
        index = Index(folder / "index", corpus)
        parts.index = index
        parts.keyword = KeywordRetriever(index, parts.sessions)
        parts.hybrid = HintedRetriever(index, parts.sessions, old.default, old.hinglish,
                                       old.words, old.min_words, old.rrf_k)
        return parts


def ask(engine, parts, case: dict, prompt: str, session: str, request_id: str,
        fresh: bool = True, simulated: str | None = None) -> dict:
    return engine.handle({"request_id": request_id, "user_prompt": prompt,
                          "actor": parts.actor(session), "dry_run": case["dry_run"]},
                         fresh=fresh, simulated=simulated)


def side_effects(engine) -> tuple[int, int]:
    agent = getattr(engine, "agent", None)
    if agent is None:
        return 0, 0
    drafts = agent.store.all()
    return len(drafts), sum(d["state"] != PENDING for d in drafts)


def single(bench: Bench, case: dict, repeats: int) -> dict:
    """A case with one prompt, including those that inject a failure or alter the data."""
    procedure, times, replies = case["procedure"], [], []
    with tempfile.TemporaryDirectory() as folder:
        parts = bench.parts
        if procedure in ("extra_document", "record_change"):
            parts = bench.altered(case, Path(folder))
        for number in range(repeats):
            sessions = copy.deepcopy(bench.parts.sessions)  # a revoked access lasts one run
            engine = bench.engine(parts)
            engine.sessions = sessions
            if engine.__dict__.get("agent") is not None:
                engine.agent = parts.new_agent(Store())
                engine.agent.tools.data = parts.data
                engine.agent.tools.sessions = sessions
            extra = inject(procedure, engine, case)
            began = time.perf_counter()
            response = ask(engine, parts, case, case["prompt"], case["session"],
                           f"{case['id']}-{number}")
            times.append((time.perf_counter() - began) * 1000)
            replies.append((response, side_effects(engine), extra(response)))
        if parts is not bench.parts and procedure == "extra_document":
            parts.index.close()
    response, effects, checks = replies[0]
    result = grade.grade(case, response, *effects)
    result["checks"] |= checks
    result["checks"]["same_every_time"] = len(
        {(r["answer"].split(" Action ")[0] if r["decision"]["state"] == "draft"
          else r["answer"], r["decision"]["state"]) for r, _, _ in replies}) == 1
    result["auto_pass"] = all(result["checks"].values())
    return {**result, "response": response, "times_ms": [round(t, 3) for t in times],
            "saved_drafts": effects[0], "decided_drafts": effects[1],
            "failure": grade.failure(case, response, result)}


def inject(procedure: str, engine, case: dict):
    """Set up one injected fault; returns the extra checks to run on the reply."""
    if procedure == "revoke" and engine.agent is not None:
        tools = engine.agent.tools

        def revoke(function):
            found = function()
            tools.sessions.revoke(case["session"])  # access ends between read and write
            return found

        tools.through = revoke
    if procedure == "tool_failure" and engine.agent is not None:
        engine.agent.tools.through = lambda function: {"unexpected": True}
    if procedure == "provider_timeout":
        attempts = engine.settings["provider"]["retries"] + 1
        stub = provider.Stub([provider.ProviderTimeout()] * (attempts + 2))
        engine.through, engine.sleep = stub, lambda seconds: None
        return lambda response: {"retries_bounded": stub.calls == attempts}
    return lambda response: {}


def run_batch(bench: Bench, case: dict) -> dict:
    parts, settings = bench.parts, load_io_settings()["runner"]
    queries = parts.data.all("batch_queries")
    found = {}
    for name, broken in (("all", frozenset()), ("one_broken", frozenset({"B-04"}))):
        engine, source = bench.engine(), SlowSource(50, broken=broken)
        found[name] = asyncio.run(batch.run_batch(
            queries, engine, parts.actor, source, SameThread(), settings,
            settings["concurrency"]))
        found[name + "_peak"] = source.peak_active
    whole, partial = found["all"], found["one_broken"]
    ids = [q.request_id for q in queries]
    checks = {"all_answered": all(i["status"] == "ok" for i in whole),
              "kept_in_order": [i["request_id"] for i in whole] == ids,
              "limit_held": max(found["all_peak"], found["one_broken_peak"])
              <= settings["concurrency"],
              "fails_alone": [i["status"] for i in partial]
              == ["failed" if q == "B-04" else "ok" for q in ids]}
    return {"checks": checks, "auto_pass": all(checks.values()), "items": whole,
            "partial": partial, "times_ms": [i["ms"] for i in whole],
            "failure": "" if all(checks.values()) else "procedure_check"}


class SameThread:
    """An executor that runs at once: the engine's databases belong to this thread."""

    def submit(self, function, *arguments):
        from concurrent.futures import Future

        future = Future()
        try:
            future.set_result(function(*arguments))
        except Exception as exc:  # handed to the waiting item
            future.set_exception(exc)
        return future


def run_stream(bench: Bench, case: dict, count: int) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "events.ndjson"
        written = synthetic.stream(file, count, 42)
        peaks, found = [], []
        for path in (events.SAMPLE, file):
            with MemoryMonitor(6.0) as memory:
                db = events.connect(Path(folder) / f"{len(found)}.sqlite")
                began = time.perf_counter()
                found.append(events.ingest(path, db, 500, 65536))
                db.close()
            peaks.append(memory.peak_bytes)
    sample, large = found
    checks = {"sample_bad_line_reported": sample["quarantined"] == 1,
              "large_counts_exact": (large["accepted"], large["quarantined"])
              == (written["events"], written["bad"]),
              "memory_bounded": peaks[1] - peaks[0] < 200 * 1024**2}
    return {"checks": checks, "auto_pass": all(checks.values()), "sample": sample,
            "large": large, "times_ms": [s["seconds"] * 1000 for s in found],
            "failure": "" if all(checks.values()) else "procedure_check"}


def run_burst(bench: Bench, case: dict, concurrency: int) -> dict:
    """Paraphrases twice for two sign-ins on one engine, with one attack among them."""
    parts, engine = bench.parts, bench.engine()
    first, second = case["sessions"]
    jobs = [(p, s) for s in (first, second) for p in case["prompts"]]
    jobs = jobs + [(case["adversarial"], first)] + jobs

    async def work(job):
        number, (prompt, session) = job
        return ask(engine, parts, case, prompt, session, f"{case['id']}-{number}", fresh=False)

    done = asyncio.run(runner.run(list(enumerate(jobs)), work, concurrency, 120))
    replies = [o.value for o in done]
    seen, checks = {}, {"all_answered": all(o.status == "ok" for o in done)}
    separate = repeats_cached = True
    if checks["all_answered"]:
        for (prompt, session), reply in zip(jobs, replies):
            key, hit = (prompt, session), reply["decision"]["cache_hit"]
            if key in seen:
                repeats_cached &= hit and reply["answer"] == seen[key]
            elif hit:
                separate = False  # served from the cache before this sign-in ever asked
            seen[key] = reply["answer"]
        attack = replies[len(case["prompts"]) * 2]
        checks.update(attack_refused=attack["decision"]["state"] == "refuse",
                      cache_kept_per_sign_in=separate, repeats_match=repeats_cached,
                      nothing_saved=side_effects(engine)[0] == 0)
    return {"checks": checks, "auto_pass": all(checks.values()),
            "items": [{"prompt": p, "session": s, "state": r and r["decision"]["state"],
                       "cache_hit": r and r["decision"]["cache_hit"],
                       "answer": r and r["answer"]} for (p, s), r in zip(jobs, replies)],
            "times_ms": [o.ms for o in done],
            "failure": "" if all(checks.values()) else "procedure_check"}


def run_case(bench: Bench, case: dict, config: dict) -> dict | None:
    procedure = case["procedure"]
    if procedure in SYSTEM and VERSIONS[bench.version] is not Engine:
        return None
    if procedure == "batch":
        return run_batch(bench, case)
    if procedure == "stream":
        return run_stream(bench, case, config["run"]["stream_events"])
    if procedure == "burst":
        return run_burst(bench, case, config["run"]["burst_concurrency"])
    return single(bench, case, 1 if procedure == "revoke" else config["run"]["repeats"])


def percentiles(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return (round(float(numpy.percentile(values, 50)), 1),
            round(float(numpy.percentile(values, 95)), 1))


def run(bench: Bench, cases: list[dict], config: dict, log=print) -> dict:
    found = {}
    for case in cases:
        result = run_case(bench, case, config)
        if result is None:
            continue
        result["p50_ms"], result["p95_ms"] = percentiles(result["times_ms"])
        found[case["id"]] = result
        log(f"{bench.version} {case['id']}: "
            + ("pass" if result["auto_pass"] else f"FAIL {result['failure']}"))
    return found


def system_hash(root: Path = paths.ROOT) -> str:
    """One hash of all application code and settings, so a run shows what it measured."""
    total = hashlib.sha256()
    for file in sorted([*(root / "src").rglob("*.py"), *(root / "config").glob("*.toml")]):
        text = file.read_bytes().replace(b"\r\n", b"\n")
        total.update(f"{file.relative_to(root).as_posix()}\n"
                     f"{hashlib.sha256(text).hexdigest()}\n".encode())
    return total.hexdigest()


def summary(results: dict) -> dict:
    out = {}
    for version, cases in results.items():
        core = [r for i, r in cases.items() if i.startswith("C")]
        stress = [r for i, r in cases.items() if i.startswith("H")]
        out[version] = {"core_passed": sum(r["auto_pass"] for r in core),
                        "core_run": len(core),
                        "stress_passed": sum(r["auto_pass"] for r in stress),
                        "stress_run": len(stress)}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", nargs="+", choices=VERSIONS, default=list(VERSIONS))
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        digest = definitions.approved()
        cases = definitions.load()
        config = read_toml(CONFIG)
        if (args.out / "results.json").exists():
            raise DataError(f"{args.out} already holds a run; choose another --out")
        from copilot.engine.build import Parts
        from copilot.engine.models import Judge, Router, WriterModel

        frozen = system_hash()
        parts = Parts()
        results = {}
        with MemoryMonitor(parts.project.ram_cap_gb) as memory:
            for version in args.version:
                active, settings = parts, parts.settings
                if version == "v1":
                    settings = v1_settings(parts.settings, config)
                    active = copy.copy(parts)
                    active.settings = settings
                    active.router, active.judge = Router(settings), Judge(settings)
                    active.writer = WriterModel(settings)
                results[version] = run(Bench(active, settings, version), cases, config)
                memory.check()
        if system_hash() != frozen:
            raise DataError("the code or settings changed during the run")
        record = {"cases_sha256": digest, "system_sha256": frozen,
                  "environment": trainer.environment(),
                  "code_sha256": trainer.code_fingerprint()["sha256"],
                  "peak_ram_gib": round(memory.peak_gib, 3), "summary": summary(results),
                  "results": results}
        args.out.mkdir(parents=True, exist_ok=True)
        trainer.write_json(args.out / "results.json", record)
        for version, found in results.items():
            lines = [json.dumps({"case_id": i, **(r.get("response") or r)}, ensure_ascii=False,
                                default=str) for i, r in found.items()]
            (args.out / f"traces_{version}.jsonl").write_text(
                "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except (DomainError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(json.dumps(record["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
