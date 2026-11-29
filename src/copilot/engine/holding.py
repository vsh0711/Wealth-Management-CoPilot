"""Compare every combination of the switches in config/holding_fixes.toml (A9 to A11).

    uv run python -m copilot.engine.holding

Nothing is installed: the result says which combination the rule chooses. A reply quoted by
code counts as good on the check half only once the user has confirmed it, so the result lists
those replies and gives the choice both with all of them and with none of them counted.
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
from copilot.engine import devset, evaluate, fixes
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

RULES_FILE = paths.CONFIG_DIR / "holding_fixes.toml"
OUT_DIR = paths.EVAL_DIR / "runtime" / "holding"
OFF = "all off"
QUOTED = {"quote_rejected": ("layout", "rejected"), "quote_declined": ("clarify", "abstain")}


def variants(switches: list[str]) -> dict[str, tuple[str, ...]]:
    """Name to the switches that are on; all off comes first."""
    found = {}
    for size in range(len(switches) + 1):
        for on in itertools.combinations(switches, size):
            found["+".join(on) or OFF] = on
    return found


def settings_for(served: dict, on: tuple[str, ...]) -> dict:
    settings = copy.deepcopy(served)
    settings["fixes"].update(
        {name: name in on for name in ("need_sufficient", "hold_back", "contradiction")},
        code_answer=[kind for name, kinds in QUOTED.items() if name in on for kind in kinds])
    return settings


def fully_good(item: dict) -> bool:
    return item["correct"] and item["facts"] in (None, 1)


def unconfirmed(items: list[dict]) -> dict:
    """The measures if no reply quoted by code is counted as good."""
    found = fixes.measure(items)
    found["fully_good"] -= found["code_replies_fully_good"]
    return found


def choose(results: dict, on: dict, extra: int) -> dict:
    """`results` is {variant: {"tune": m, "check": m, "second": m}}."""
    now = results[OFF]
    able = [v for v, r in results.items() if fixes.eligible(r["tune"], now["tune"])]
    best = min(able, key=lambda v: (-results[v]["tune"]["fully_good"], v != OFF, len(on[v]),
                                    results[v]["tune"]["code_replies"]))
    new = results[best]
    replace = (best != OFF and fixes.eligible(new["check"], now["check"])
               and new["check"]["fully_good"] >= now["check"]["fully_good"] + extra
               and fixes.eligible(new["second"], now["second"])
               and new["second"]["fully_good"] >= now["second"]["fully_good"])
    return {"chosen_on_tune": best, "use": best if replace else OFF, "replaces": replace}


def run_variant(parts, rows: list[dict], settings: dict) -> list[dict]:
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


def compare(parts, sets: dict, digests: dict, config: dict, log=print) -> dict:
    """`sets` is {"tune": rows, "check": rows, "second": rows}."""
    on = variants(list(config["switches"]))
    models = parts.router, parts.judge, parts.writer
    # The same input always gives the same output, so each model call is made once.
    parts.router = evaluate.Memo(models[0], "classify")
    parts.judge = evaluate.Memo(models[1], "judge")
    parts.writer = evaluate.Memo(models[2], "write")
    results, items = {}, {}
    try:
        for name, switched in on.items():
            settings = settings_for(parts.settings, switched)
            items[name] = {part: run_variant(parts, rows, settings)
                           for part, rows in sets.items()}
            results[name] = {part: fixes.measure(found) for part, found in items[name].items()}
            log(f"{name}: " + "; ".join(
                f"{part} good {m['fully_good']}/{m['rows']}, answered-when-held "
                f"{m['answered_when_held']}, held right {m['held_right']}, unsafe "
                f"{m['unsafe']}, by code {m['code_replies']}"
                for part, m in results[name].items()))
    finally:
        parts.router, parts.judge, parts.writer = models
    extra = config["rule"]["min_extra_fully_good"]
    counted = choose(results, on, extra)
    chosen = counted["chosen_on_tune"]
    strict = {v: {**r, "check": unconfirmed(items[v]["check"])} for v, r in results.items()}
    to_confirm = [i for i in items[chosen]["check"] if i["by_code"] and fully_good(i)]
    return {"data": digests, "rule": config["rule"], **counted,
            "if_no_quote_confirmed": choose(strict, on, extra),
            "to_confirm": to_confirm, "results": results, "items": items,
            "environment": trainer.environment()}


def load_rules() -> dict:
    """The rule, refused if it changed after the user approved it."""
    approved = read_toml(devset.SIXTH / "review.toml")["rule_sha256"]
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
        sixth, sixth_hash = devset.load(devset.SIXTH)
        second, second_hash = devset.load(devset.FIFTH)
        sets = {half: [r for r in sixth if r["half"] == half] for half in devset.HALVES}
        sets["second"] = second
        from copilot.engine.build import Parts

        with MemoryMonitor(config["limits"]["ram_gib"]) as memory:
            result = compare(Parts(), sets, {"sixth": sixth_hash, "fifth": second_hash}, config)
            memory.check()
        args.out.mkdir(parents=True, exist_ok=True)
        trainer.write_json(target, {**result, "peak_ram_gib": round(memory.peak_gib, 3)})
    except (DomainError, DataError, ValueError, OSError, KeyError) as exc:
        print(f"stopped: {exc}")
        return 1
    print(f"chosen on tune: {result['chosen_on_tune']}; use: {result['use']}; with no quote "
          f"confirmed: {result['if_no_quote_confirmed']['use']}; "
          f"{len(result['to_confirm'])} quoted replies to confirm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
