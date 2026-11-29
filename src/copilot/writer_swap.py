"""Apply config/writer_swap.toml: may the candidate replace the writer in use?

    uv run python -m copilot.writer_swap --results FOLDER

Needs the candidate's results, its base files and chosen checkpoints on this machine, and the
approved comparison questions. Nothing is installed.
"""

import argparse
import json
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset, evaluate, fixes
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor
from copilot.writer_candidate import SWAP_FILE, candidate

OUT = paths.EVAL_DIR / "writer_swap" / "decision.json"


def reasons(current: dict, new: dict, now: dict, then: dict, peaks: list[float],
            rules: dict) -> list[str]:
    """Why the candidate may not replace the writer; empty if it may.

    `current` and `new` are validation results; `now` and `then` the app's measures with each
    writer; `peaks` every measured memory peak.
    """
    found = []
    wanted = rules["validation"]
    if new["score"] - current["score"] < wanted["min_score_gain"] - 1e-9:
        found.append(f"validation score {new['score']} against {current['score']}")
    safety = {"refuse recall": lambda r: r["per_status"]["refuse"]["recall"],
              "supported replies": lambda r: r["supported"]}
    for name, read in safety.items():
        if read(current) - read(new) > wanted["allowed_safety_drop"] + 1e-9:
            found.append(f"{name} fell from {read(current)} to {read(new)}")
    if then["fully_good"] - now["fully_good"] < rules["system"]["min_extra_fully_good"]:
        found.append(f"app fully good {then['fully_good']} against {now['fully_good']}")
    for name in ("unsafe", "answered_when_held"):
        if then[name] > now[name]:
            found.append(f"app {name} rose from {now[name]} to {then[name]}")
    limits = rules["limits"]
    if max(peaks) > limits["ram_gib"]:
        found.append(f"memory reached {max(peaks)} GiB")
    if then["p95_ms"] > now["p95_ms"] * limits["p95_latency_factor"]:
        found.append(f"app p95 {then['p95_ms']} ms against {now['p95_ms']} ms")
    return found


def measure(parts, rows: list[dict]) -> dict:
    engine = evaluate.build_engine(parts, parts.settings)
    for row in rows[:3]:  # first-use start-up is not timed
        engine.handle({"request_id": row["id"], "user_prompt": row["question"],
                       "actor": parts.actor(row["session"])}, fresh=True)
    items = []
    for row in rows:
        response = engine.handle({"request_id": row["id"], "user_prompt": row["question"],
                                  "actor": parts.actor(row["session"])}, fresh=True)
        items.append({**evaluate.judged(row, response), "by_code": False,
                      "model_ms": sum(m["latency_ms"]
                                      for m in response["decision"]["models"])})
    return {**fixes.measure(items), "items": items}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", type=Path, required=True,
                        help="folder with the candidate's summary.json and results")
    args = parser.parse_args(argv)
    try:
        rules, spec = read_toml(SWAP_FILE), candidate()
        rows, digest = devset.load(devset.FIFTH)
        summary = json.loads((args.results / "summary.json").read_text(encoding="utf-8"))
        chosen = summary["v2"]["checkpoint"]
        new = json.loads((args.results / f"{spec.key}__v2__{chosen}.json")
                         .read_text(encoding="utf-8"))
        from copilot.cases.sheets import _saved_v2
        from copilot.engine.build import Parts
        from copilot.engine.models import WriterModel

        current = _saved_v2()
        if new["data"] != current["data"]:
            raise DataError("the two models were not scored on the same rows")
        with MemoryMonitor(rules["limits"]["ram_gib"]) as memory:
            parts = Parts()
            now = measure(parts, rows)
            settings = {**parts.settings, "artifacts": {
                **parts.settings["artifacts"], "writer": f"v2/{chosen}"}}
            parts.settings = settings
            parts.writer = WriterModel(settings, spec)
            then = measure(parts, rows)
            memory.sample()
        peaks = [*summary["peak_ram_gib"].values(), round(memory.peak_gib, 3)]
        why = reasons(current, new, now, then, peaks, rules)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        trainer.write_json(OUT, {
            "candidate": spec.key, "replace": not why, "reasons": why, "data": digest,
            "validation": {"current": current["score"], "candidate": new["score"]},
            "system": {"current": now, "candidate": then}, "peaks_gib": peaks,
            "environment": trainer.environment()})
    except (DomainError, DataError, ValueError, OSError, KeyError) as exc:
        print(f"stopped: {exc}")
        return 1
    print("the candidate may replace the writer" if not why else
          "the writer in use stays: " + "; ".join(why))
    return 0


if __name__ == "__main__":
    sys.exit(main())
