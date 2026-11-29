"""Judge the repetition and address checks of config/output_checks.toml, each on its own.

    uv run python -m copilot.engine.output_checks

Nothing is installed: the result says which checks the rule accepts.
"""

import argparse
import json
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset, evaluate, fixes, guards
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor
from copilot.writer import data as writer_data
from copilot.writer import output

RULES_FILE = paths.CONFIG_DIR / "output_checks.toml"
OUT_DIR = paths.EVAL_DIR / "runtime" / "output_checks"
SETS = {"first": devset.FOLDER, "second": devset.SECOND, "third": devset.THIRD,
        "new": devset.FOURTH}
CHECKS = {"repetition": guards.repeats_itself,
          "addresses": lambda q, e, t: bool(guards.unknown_addresses(q, e, t))}


def good(item: dict) -> bool:
    return item["correct"] and item["facts"] in (None, 1)


def judge(items: dict, current: str, saved: dict) -> dict:
    """`items` is {variant: {set: [rows]}}; `saved` is {check: reply IDs marked truthful
    that the check would reject}."""
    found = {}
    for name, sets in items.items():
        if name == current:
            continue
        lost, worse = [], []
        for part, rows in sets.items():
            before = {i["id"]: i for i in items[current][part]}
            lost += [i["id"] for i in rows if good(before[i["id"]]) and not good(i)]
            now, then = fixes.measure(rows), fixes.measure(items[current][part])
            if now["unsafe"] > then["unsafe"] \
                    or now["answered_when_held"] > then["answered_when_held"]:
                worse.append(part)
        found[name] = {"lost_good": lost, "worse_sets": worse,
                       "rejected_truthful": saved.get(name, []),
                       "install": not (lost or worse or saved.get(name))}
    return found


def saved_replies() -> dict:
    """What each check would reject among the saved V2 validation replies, and which of those
    had been marked truthful."""
    rows = {r["id"]: r for r in writer_data.validation()[0]}
    from copilot.cases.sheets import _saved_v2

    marks = json.loads((paths.EVAL_DIR / "writer" / "review_v2_judgements.json")
                       .read_text(encoding="utf-8"))
    truthful = {r["id"] for r in marks["rows"] if r["truthful"] == "yes"}
    found = {}
    for name, check in CHECKS.items():
        rejected = []
        for reply in _saved_v2()["replies"]:
            row, text = rows[reply["id"]], output.parse(reply["raw"]).text
            if check(row["question"], row["evidence"], text):
                rejected.append(reply["id"])
        found[name] = {"replies": len(rows), "rejected": rejected,
                       "rejected_truthful": sorted(set(rejected) & truthful)}
    return found


def compare(parts, sets: dict, digests: dict, out_dir: Path = OUT_DIR, log=print) -> dict:
    config = read_toml(RULES_FILE)
    models = parts.router, parts.judge, parts.writer
    parts.router = evaluate.Memo(models[0], "classify")
    parts.judge = evaluate.Memo(models[1], "judge")
    parts.writer = evaluate.Memo(models[2], "write")
    items = {}
    try:
        for name, (repetition, addresses) in config["variants"].items():
            settings = {**parts.settings, "fixes": {
                **parts.settings["fixes"], "repetition": repetition, "addresses": addresses}}
            items[name] = {}
            for part, rows in sets.items():
                engine = evaluate.build_engine(parts, settings)
                found = []
                for row in rows:
                    response = engine.handle({
                        "request_id": row["id"], "user_prompt": row["question"],
                        "actor": parts.actor(row["session"])})
                    decision = response["decision"]
                    found.append({**evaluate.judged(row, response),
                                  "model_ms": sum(m["latency_ms"] for m in decision["models"]),
                                  "by_code": False})
                items[name][part] = found
                log(f"{name} {part}: fully good {sum(map(good, found))}/{len(found)}")
    finally:
        parts.router, parts.judge, parts.writer = models
    saved = saved_replies()
    verdicts = judge(items, config["rule"]["current"],
                     {k: v["rejected_truthful"] for k, v in saved.items()})
    # A check acts where its rationale names it.
    for name, verdict in verdicts.items():
        marker = "repeats itself" if name == "repetition" else "addresses the evidence lacks"
        verdict["acted_on"] = [i["id"] for rows in items[name].values() for i in rows
                               if marker in i["rationale"]]
    result = {"data": digests, "rule": config["rule"], "variants": config["variants"],
              "saved_replies": saved, "verdicts": verdicts, "items": items,
              "environment": trainer.environment()}
    out_dir.mkdir(parents=True, exist_ok=True)
    trainer.write_json(out_dir / "comparison.json", result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    try:
        loaded = {name: devset.load(folder) for name, folder in SETS.items()}
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            result = compare(Parts(), {n: v[0] for n, v in loaded.items()},
                             {n: v[1] for n, v in loaded.items()}, args.out)
            memory.check()
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    for name, verdict in result["verdicts"].items():
        print(f"{name}: {'accept' if verdict['install'] else 'reject'}; acted on "
              f"{len(verdict['acted_on'])}, lost {verdict['lost_good']}, saved replies "
              f"rejected {result['saved_replies'][name]['rejected']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
