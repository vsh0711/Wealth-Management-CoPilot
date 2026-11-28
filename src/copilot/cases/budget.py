"""What tighter token limits do to the app (V2), on the second practice set.

    uv run python -m copilot.cases.budget

The practice requests have been seen before; nothing is chosen from this.
"""

import sys

from copilot import paths
from copilot.config import read_toml
from copilot.domain.errors import DataError, DomainError
from copilot.engine import answering, devset, evaluate
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

OUT = paths.EVAL_DIR / "runtime" / "budget.json"


def run_limit(parts, rows: list[dict], limit: int | None) -> dict:
    engine = evaluate.build_engine(parts, parts.settings)
    items, over, kept, offered = [], 0, 0, 0
    for row in rows:
        body = {"request_id": row["id"], "user_prompt": row["question"],
                "actor": parts.actor(row["session"])}
        if limit is not None:
            body["max_total_tokens"] = limit
        response = engine.handle(body, fresh=True)
        decision = response["decision"]
        over += decision["route"] == "budget"
        kept += decision["budget"].get("evidence_kept") or 0
        offered += decision["budget"].get("evidence_offered") or 0
        items.append({**evaluate.judged(row, response),
                      "model_ms": sum(m["latency_ms"] for m in decision["models"])})
    found = answering.measure(items)
    return {"max_total_tokens": limit, **found, "refused_for_budget": over,
            "evidence_offered": offered, "evidence_kept": kept, "items": items}


def main() -> int:
    try:
        rows, digest = devset.load(devset.SECOND)
        limits = [None, *read_toml(paths.CONFIG_DIR / "evaluation.toml")["budget"]["limits"]]
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            parts = Parts()
            run_limit(parts, rows[:3], None)  # first-use start-up is not timed
            found = []
            for limit in limits:
                found.append(run_limit(parts, rows, limit))
                last = found[-1]
                print(f"limit {limit}: fully good {last['fully_good']}/{last['rows']}, over "
                      f"budget {last['refused_for_budget']}, evidence {last['evidence_kept']}/"
                      f"{last['evidence_offered']}, p95 {last['p95_ms']} ms", flush=True)
            memory.check()
        trainer.write_json(OUT, {"data": digest, "peak_ram_gib": round(memory.peak_gib, 3),
                                 "limits": found, "environment": trainer.environment()})
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
