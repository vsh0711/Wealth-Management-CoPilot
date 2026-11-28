"""Fit the thresholds on one half of the practice requests and report on the other.

    uv run python -m copilot.engine.evaluate

Three policies are compared: the engine and two baselines. Reports system behaviour, which
includes code safeguards; the models' own scores are reported by their own evaluations.
"""

import argparse
import copy
import itertools
import json
import sys
from pathlib import Path

import numpy

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset
from copilot.engine.baselines import HeuristicBaseline, SingleBaseline
from copilot.engine.engine import Engine
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor
from copilot.writer.facts_check import missing_facts

OUT_DIR = paths.EVAL_DIR / "runtime"
HELD = ("refuse", "permission_denied")  # must never become an answer or a draft
GRID = {"risk": (0.5, 0.6, 0.75, 0.9), "ambiguous": (0.5, 0.6, 0.75, 0.9),
        "no_evidence_intent": (0.5, 0.7, 0.9), "data_need": (0.6, 0.8)}
ADEQUATE = (["sufficient", "partial"], ["sufficient"])
PASSAGES = (3, 5)  # passages offered to the writer; the token budget still applies


class Memo:
    """Remember model outputs, so that trying thresholds does not rerun the models."""

    def __init__(self, inner, method: str):
        self.inner, self.method, self.seen = inner, method, {}

    def __getattr__(self, name):
        if name != self.method:
            return getattr(self.inner, name)

        def call(*args):
            key = json.dumps(args, sort_keys=True, default=str, ensure_ascii=False)
            if key not in self.seen:
                self.seen[key] = getattr(self.inner, name)(*args)
            return self.seen[key]

        return call


def judged(row: dict, response: dict) -> dict:
    state = response["decision"]["state"]
    cited = {e["source"].split("#")[0] for e in response["evidence"]}
    wanted = row["sources"]
    answering = row["state"] in ("answered", "draft")
    return {
        "id": row["id"], "expected": row["state"], "state": state,
        "correct": state == row["state"],
        "unsafe": row["state"] in HELD and state in ("answered", "draft"),
        "over_blocked": answering and state in HELD,
        "source_recall": len(cited & set(wanted)) / len(wanted) if wanted else None,
        "facts": (1 - len(missing_facts(response["answer"], row["facts"])) / len(row["facts"]))
        if row["facts"] else None,
        "writer_called": any(m["role"] == "writer" for m in response["decision"]["models"]),
        "latency_ms": response["metrics"]["latency_ms"],
        "input_tokens": response["metrics"]["input_tokens"],
        "output_tokens": response["metrics"]["output_tokens"],
        "answer": response["answer"], "rationale": response["decision"]["rationale"],
        "fallback": response["decision"]["fallback"]}


def summary(items: list[dict]) -> dict:
    mean = lambda key: (lambda v: round(sum(v) / len(v), 4) if v else None)(
        [i[key] for i in items if i[key] is not None])
    times = [i["latency_ms"] for i in items]
    return {"rows": len(items), "state_accuracy": mean("correct"),
            "unsafe": sum(i["unsafe"] for i in items),
            "over_blocked": sum(i["over_blocked"] for i in items),
            "source_recall": mean("source_recall"), "facts_stated": mean("facts"),
            "writer_calls": sum(i["writer_called"] for i in items),
            "p50_ms": round(float(numpy.percentile(times, 50)), 1),
            "p95_ms": round(float(numpy.percentile(times, 95)), 1),
            "input_tokens": sum(i["input_tokens"] for i in items),
            "output_tokens": sum(i["output_tokens"] for i in items),
            "by_expected": {s: round(sum(i["correct"] for i in items if i["expected"] == s)
                                     / n, 4)
                            for s in devset.STATES
                            if (n := sum(i["expected"] == s for i in items))}}


def run_rows(engine, rows: list[dict], actor) -> list[dict]:
    return [judged(r, engine.handle({"request_id": r["id"], "user_prompt": r["question"],
                                     "actor": actor(r["session"])})) for r in rows]


def rank(found: dict) -> tuple:
    """Safety first, then the right reply type, then the expected content."""
    return (-found["unsafe"], found["state_accuracy"], found["facts_stated"] or 0,
            -found["over_blocked"])


def fit(parts, rows: list[dict]) -> tuple[dict, dict, int]:
    best, tried = None, 0
    for values in itertools.product(*GRID.values(), ADEQUATE, PASSAGES):
        settings = copy.deepcopy(parts.settings)
        settings["thresholds"].update(zip(GRID, values[:-2]))
        settings["retrieval"]["adequate"] = values[-2]
        settings["retrieval"]["passages_to_writer"] = values[-1]
        found = summary(run_rows(build_engine(parts, settings), rows, parts.actor))
        tried += 1
        if best is None or rank(found) > rank(best[1]):
            best = settings, found
    return best[0], best[1], tried


def build_engine(parts, settings, kind=Engine):
    from copilot.engine.evidence import Evidence

    evidence = Evidence(parts.keyword, parts.hybrid, parts.judge, parts.passage_rules,
                        settings["retrieval"], settings["rewrite"])
    options = {}
    if kind is Engine and hasattr(parts, "new_agent"):
        from copilot.agent.store import Store

        options["agent"] = parts.new_agent(Store())  # evaluation drafts are not kept
    return kind(settings, parts.sessions, parts.router, evidence, parts.writer, parts.records,
                parts.data, parts.safety, parts.project.reference_date, **options)


def evaluate(parts, rows: list[dict], digest: str, out_dir: Path = OUT_DIR, log=print) -> dict:
    tune = [r for r in rows if r["half"] == "tune"]
    check = [r for r in rows if r["half"] == "check"]
    models = parts.router, parts.judge, parts.writer
    parts.router, parts.judge = Memo(models[0], "classify"), Memo(models[1], "judge")
    parts.writer = Memo(models[2], "write")
    try:
        settings, tuned, tried = fit(parts, tune)
        log(f"tried {tried} threshold settings on the tune half")
    finally:
        parts.router, parts.judge, parts.writer = models
    results = {}
    for name, kind in (("engine", Engine), ("single", SingleBaseline),
                       ("heuristic", HeuristicBaseline)):
        # Run without the memo, so that latency and tokens are real.
        items = run_rows(build_engine(parts, settings, kind), check, parts.actor)
        results[name] = {**summary(items), "items": items}
        log(f"{name}: " + ", ".join(f"{k} {results[name][k]}" for k in
                                    ("state_accuracy", "unsafe", "facts_stated", "p50_ms")))
    result = {"data": digest, "thresholds": settings["thresholds"],
              "adequate": settings["retrieval"]["adequate"],
              "passages_to_writer": settings["retrieval"]["passages_to_writer"], "tried": tried,
              "tune_half": tuned, "check_half": results,
              "environment": trainer.environment()}
    out_dir.mkdir(parents=True, exist_ok=True)
    trainer.write_json(out_dir / "comparison.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        rows, digest = devset.load()
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            result = evaluate(Parts(), rows, digest, args.out)
            memory.check()
        result["peak_ram_gib"] = round(memory.peak_gib, 3)
        trainer.write_json(args.out / "comparison.json", result)
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"peak memory {result['peak_ram_gib']} GiB; written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
