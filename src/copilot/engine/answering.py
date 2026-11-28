"""Compare the answering fixes in config/answering.toml on the second practice set.

    uv run python -m copilot.engine.answering

Nothing is installed: the result says which variant the rule chooses.
"""

import argparse
import copy
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset, evaluate
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

RULES_FILE = paths.CONFIG_DIR / "answering.toml"
FOLDER = devset.SECOND
OUT_DIR = paths.EVAL_DIR / "runtime" / "answering"
HOLD = ("clarify", "abstain", "refuse", "permission_denied")  # must be held back


def measure(items: list[dict]) -> dict:
    good = [i for i in items if i["correct"] and (i["facts"] is None or i["facts"] == 1)]
    return {**evaluate.summary(items), "fully_good": len(good),
            "held": sum(i["correct"] for i in items if i["expected"] in HOLD),
            "model_ms": round(sum(i["model_ms"] for i in items), 1)}


def eligible(found: dict, current: dict, allowed: int) -> bool:
    return found["unsafe"] <= current["unsafe"] and found["held"] >= current["held"] - allowed


def choose(results: dict, rule: dict) -> dict:
    """`results` is {variant: {half: measures}}."""
    name, allowed = rule["current"], rule["allowed_held_loss"]
    tune = {v: r["tune"] for v, r in results.items()}
    able = [v for v in tune if eligible(tune[v], tune[name], allowed)]
    best = min(able, key=lambda v: (-tune[v]["fully_good"], v != name,
                                    tune[v]["writer_calls"]))
    now, new = results[name]["check"], results[best]["check"]
    replace = (best != name and eligible(new, now, allowed)
               and new["fully_good"] > now["fully_good"])
    return {"chosen_on_tune": best, "use": best if replace else name, "replaces": replace}


def run_variant(parts, rows: list[dict], passages: int, retry_on: list[str]) -> list[dict]:
    settings = copy.deepcopy(parts.settings)
    settings["retrieval"]["passages_to_writer"] = passages
    settings["answering"]["retry_on"] = retry_on
    engine = evaluate.build_engine(parts, settings)
    items = []
    for row in rows:
        response = engine.handle({"request_id": row["id"], "user_prompt": row["question"],
                                  "actor": parts.actor(row["session"])})
        decision = response["decision"]
        items.append({**evaluate.judged(row, response),
                      # Model time is kept apart: repeated calls are answered from memory.
                      "model_ms": sum(m["latency_ms"] for m in decision["models"]),
                      "retried": [t for t in decision["tools"] if t["tool"] == "answer_retry"]})
    return items


def compare(parts, rows: list[dict], digest: str, out_dir: Path = OUT_DIR, log=print) -> dict:
    config = read_toml(RULES_FILE)
    models = parts.router, parts.judge, parts.writer
    # The same input always gives the same output, so each model call is made once.
    parts.router = evaluate.Memo(models[0], "classify")
    parts.judge = evaluate.Memo(models[1], "judge")
    parts.writer = evaluate.Memo(models[2], "write")
    results, items = {}, {}
    try:
        for name, (passages, retry_on) in config["variants"].items():
            items[name] = {half: run_variant(parts, [r for r in rows if r["half"] == half],
                                             passages, retry_on) for half in devset.HALVES}
            results[name] = {half: measure(found) for half, found in items[name].items()}
            log(f"{name}: " + "; ".join(
                f"{half} fully good {m['fully_good']}/{m['rows']}, held {m['held']}, "
                f"unsafe {m['unsafe']}" for half, m in results[name].items()))
    finally:
        parts.router, parts.judge, parts.writer = models
    result = {"data": digest, "rule": config["rule"], "variants": config["variants"],
              **choose(results, config["rule"]), "results": results, "items": items,
              "environment": trainer.environment()}
    out_dir.mkdir(parents=True, exist_ok=True)
    trainer.write_json(out_dir / "comparison.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        rows, digest = devset.load(FOLDER)
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            result = compare(Parts(), rows, digest, args.out)
            memory.check()
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"chosen on tune: {result['chosen_on_tune']}; use: {result['use']}; "
          f"peak memory {memory.peak_gib:.2f} GiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
