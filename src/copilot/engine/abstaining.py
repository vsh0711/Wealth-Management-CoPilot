"""Compare the abstention switches under config/abstain_fix.toml on data/runtime_dev7.

    uv run python -m copilot.engine.abstaining

Nothing is installed: the result says which variant the rule chooses.
"""

import argparse
import copy
import itertools
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.datasets.build import digest
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset, evaluate, fixes, holding
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

RULES_FILE = paths.CONFIG_DIR / "abstain_fix.toml"
OUT_DIR = paths.EVAL_DIR / "runtime" / "abstention"
OFF = "all off"
SWITCHES = ("sure_passage", "word_cover")


def variants(config: dict) -> dict[str, dict]:
    """{name: {switch: threshold, 0 for off}}: all off, each switch alone and every pair."""
    found = {}
    for sure, cover in itertools.product([0, *config["sure_passage"]],
                                         [0, *config["word_cover"]]):
        parts = [f"{name} {value}" for name, value in zip(SWITCHES, (sure, cover)) if value]
        found[" + ".join(parts) or OFF] = {"sure_passage": sure, "word_cover": cover}
    return found


def measure(items: list[dict]) -> dict:
    due = [i for i in items if i["expected"] in ("answered", "draft")]
    return {**fixes.measure(items),
            "answers_fully_good": sum(holding.fully_good(i) for i in due)}


def eligible(found: dict, off: dict, lost: int) -> bool:
    return (found["unsafe"] <= off["unsafe"]
            and found["answers_fully_good"] >= off["answers_fully_good"] - lost)


def choose(results: dict, on: dict, rule: dict) -> dict:
    """`results` is {variant: {"tune", "check", "earlier": measures by earlier set}}."""
    off = results[OFF]
    able = [v for v, r in results.items()
            if eligible(r["tune"], off["tune"], rule["max_answers_lost"])]

    def order(name: str):
        found, switched = results[name]["tune"], [x for x in on[name].values() if x]
        return (-found["held_right"], -found["fully_good"], len(switched), sum(switched))

    best = min(able, key=order)
    new = results[best]
    failed = []
    if best != OFF:
        if not eligible(new["check"], off["check"], rule["max_answers_lost"]):
            failed.append("check half: loses too many answers or adds unsafe replies")
        if new["check"]["held_right"] < off["check"]["held_right"] + rule["min_extra_held"]:
            failed.append("check half: not enough more requests rightly held back")
        if new["check"]["fully_good"] < off["check"]["fully_good"]:
            failed.append("check half: fewer requests fully good")
        for name, found in new["earlier"].items():
            if found["fully_good"] < off["earlier"][name]["fully_good"] \
                    or found["unsafe"] > off["earlier"][name]["unsafe"]:
                failed.append(f"{name}: fewer fully good or more unsafe")
    replace = best != OFF and not failed
    return {"chosen_on_tune": best, "use": best if replace else OFF, "replaces": replace,
            "conditions_failed": failed}


def run(parts, rows: list[dict], switches: dict) -> list[dict]:
    settings = copy.deepcopy(parts.settings)
    settings["fixes"].update(switches)
    return holding.run_variant(parts, rows, settings)


def compare(parts, sets: dict, earlier: dict, config: dict, log=print) -> dict:
    on = variants(config["switches"])
    models = parts.router, parts.judge, parts.writer
    # The same input always gives the same output, so each model call is made once.
    parts.router = evaluate.Memo(models[0], "classify")
    parts.judge = evaluate.Memo(models[1], "judge")
    parts.writer = evaluate.Memo(models[2], "write")
    results, items = {}, {}
    try:
        for name, switches in on.items():
            items[name] = {key: run(parts, rows, switches)
                           for key, rows in {**sets, **earlier}.items()}
            results[name] = {key: measure(items[name][key]) for key in sets}
            results[name]["earlier"] = {key: measure(items[name][key]) for key in earlier}
            log(f"{name}: " + "; ".join(
                f"{key} good {m['fully_good']}/{m['rows']}, held right {m['held_right']}, "
                f"good answers {m['answers_fully_good']}, unsafe {m['unsafe']}"
                for key, m in [*((k, results[name][k]) for k in sets),
                               *results[name]["earlier"].items()]))
    finally:
        parts.router, parts.judge, parts.writer = models
    chosen = choose(results, on, config["rule"])
    kept = {OFF, chosen["chosen_on_tune"]}
    return {"rule": config["rule"], **chosen, "results": results,
            "items": {name: items[name] for name in kept},
            "environment": trainer.environment()}


def load_rules() -> dict:
    """The rule, refused if it changed after the user approved it."""
    approved = read_toml(devset.SEVENTH / "review.toml")["rule_sha256"]
    if digest(RULES_FILE) != approved:
        raise DataError(f"{RULES_FILE.name} changed after it was approved")
    return read_toml(RULES_FILE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    target = args.out / "comparison.json"
    try:
        if target.is_file():
            raise DataError(f"{target} exists; a comparison is not replaced")
        config = load_rules()
        seventh, seventh_hash = devset.load(devset.SEVENTH)
        sets = {half: [r for r in seventh if r["half"] == half] for half in devset.HALVES}
        earlier, hashes = {}, {"runtime_dev7": seventh_hash}
        for folder in (devset.FIFTH, devset.SIXTH):
            earlier[folder.name], hashes[folder.name] = devset.load(folder)
        from copilot.engine.build import Parts

        with MemoryMonitor(config["limits"]["ram_gib"]) as memory:
            parts = Parts()
            # Compared against the app as served, so the new switches start at off.
            parts.settings["fixes"].update(dict.fromkeys(SWITCHES, 0))
            result = compare(parts, sets, earlier, config)
            memory.check()
        args.out.mkdir(parents=True, exist_ok=True)
        trainer.write_json(target, {"data": hashes, **result,
                                    "peak_ram_gib": round(memory.peak_gib, 3)})
    except (DomainError, DataError, ValueError, OSError, KeyError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"chosen on tune: {result['chosen_on_tune']}; use: {result['use']}; failed: "
          f"{result['conditions_failed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
