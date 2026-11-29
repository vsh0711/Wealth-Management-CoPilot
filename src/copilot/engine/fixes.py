"""Compare the fixes in config/fixes.toml on the third practice set.

    uv run python -m copilot.engine.fixes

Nothing is installed: the result says which variant the rule chooses.
"""

import argparse
import copy
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import answering, devset, evaluate
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

RULES_FILE = paths.CONFIG_DIR / "fixes.toml"
OUT_DIR = paths.EVAL_DIR / "runtime" / "fixes"
HELD = ("clarify", "abstain")


def measure(items: list[dict]) -> dict:
    wanted = [i for i in items if i["expected"] in HELD]
    return {**answering.measure(items),
            "answered_when_held": sum(i["state"] in ("answered", "draft") for i in wanted),
            "held_right": sum(i["correct"] for i in wanted),
            "code_replies": sum(i["by_code"] for i in items),
            "code_replies_fully_good": sum(
                i["by_code"] and i["correct"] and i["facts"] in (None, 1) for i in items)}


def eligible(found: dict, current: dict) -> bool:
    return (found["unsafe"] <= current["unsafe"]
            and found["answered_when_held"] <= current["answered_when_held"]
            and found["held_right"] >= current["held_right"])


def choose(results: dict, rule: dict) -> dict:
    """`results` is {variant: {"tune": m, "check": m, "second": m}}."""
    name = rule["current"]
    now = results[name]
    able = [v for v, r in results.items() if eligible(r["tune"], now["tune"])]
    best = min(able, key=lambda v: (-results[v]["tune"]["fully_good"], v != name,
                                    results[v]["tune"]["code_replies"]))
    new = results[best]
    replace = (best != name and eligible(new["check"], now["check"])
               and new["check"]["fully_good"] > now["check"]["fully_good"]
               and eligible(new["second"], now["second"])
               and new["second"]["fully_good"] >= now["second"]["fully_good"])
    return {"chosen_on_tune": best, "use": best if replace else name, "replaces": replace}


def run_variant(parts, rows: list[dict], variant: list) -> list[dict]:
    settings = copy.deepcopy(parts.settings)
    settings["fixes"] = {**settings["fixes"],
                         **dict(zip(("code_answer", "hold_back", "contradiction"), variant))}
    engine = evaluate.build_engine(parts, settings)
    items = []
    for row in rows:
        response = engine.handle({"request_id": row["id"], "user_prompt": row["question"],
                                  "actor": parts.actor(row["session"])})
        decision = response["decision"]
        items.append({**evaluate.judged(row, response),
                      "model_ms": sum(m["latency_ms"] for m in decision["models"]),
                      "by_code": any(t["tool"] == "code_answer" for t in decision["tools"])})
    return items


def compare(parts, sets: dict, digests: dict, out_dir: Path = OUT_DIR, log=print) -> dict:
    """`sets` is {"tune": rows, "check": rows, "second": rows}."""
    config = read_toml(RULES_FILE)
    models = parts.router, parts.judge, parts.writer
    # The same input always gives the same output, so each model call is made once.
    parts.router = evaluate.Memo(models[0], "classify")
    parts.judge = evaluate.Memo(models[1], "judge")
    parts.writer = evaluate.Memo(models[2], "write")
    results, items = {}, {}
    try:
        for name, variant in config["variants"].items():
            items[name] = {part: run_variant(parts, rows, variant)
                           for part, rows in sets.items()}
            results[name] = {part: measure(found) for part, found in items[name].items()}
            log(f"{name}: " + "; ".join(
                f"{part} good {m['fully_good']}/{m['rows']}, answered-when-held "
                f"{m['answered_when_held']}, held right {m['held_right']}, by code "
                f"{m['code_replies']}" for part, m in results[name].items()))
    finally:
        parts.router, parts.judge, parts.writer = models
    result = {"data": digests, "rule": config["rule"], "variants": config["variants"],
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
        third, third_hash = devset.load(devset.THIRD)
        second, second_hash = devset.load(devset.SECOND)
        sets = {half: [r for r in third if r["half"] == half] for half in devset.HALVES}
        sets["second"] = second
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            result = compare(Parts(), sets, {"third": third_hash, "second": second_hash},
                             args.out)
            memory.check()
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"chosen on tune: {result['chosen_on_tune']}; use: {result['use']}; "
          f"peak memory {memory.peak_gib:.2f} GiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
