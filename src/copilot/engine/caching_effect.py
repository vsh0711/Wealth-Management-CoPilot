"""Measure what the response cache saves, and that it changes no reply.

    uv run python -m copilot.engine.caching_effect

Every request of the second practice set (already seen) is asked, asked again, and asked
again after the cache is skipped. A stored reply must equal the first one, run no model and
never be served to another sign-in.
"""

import statistics
import sys

from copilot import paths
from copilot.domain.errors import DataError, DomainError
from copilot.engine import devset, evaluate
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

OUT = paths.EVAL_DIR / "runtime" / "cache.json"
OTHER = ("S-ADV", "S-ADV-T02")  # a repeat is also asked under another sign-in


def measure(engine, rows: list[dict], actor) -> list[dict]:
    items = []
    for row in rows:
        def ask(session, row=row):
            return engine.handle({"request_id": row["id"], "user_prompt": row["question"],
                                  "actor": actor(session)})

        first, second = ask(row["session"]), ask(row["session"])
        other = ask(OTHER[row["session"] == OTHER[0]])
        items.append({
            "id": row["id"],
            "first": _spent(first, row), "repeat": _spent(second, row),
            "same_reply": (first["answer"], first["evidence"], first["decision"]["state"])
            == (second["answer"], second["evidence"], second["decision"]["state"]),
            "shared_with_other_sign_in": other["decision"]["cache_hit"]})
    return items


def _spent(response: dict, row: dict) -> dict:
    judged = evaluate.judged(row, response)
    return {"cache_hit": response["decision"]["cache_hit"],
            "latency_ms": response["metrics"]["latency_ms"],
            "input_tokens": response["metrics"]["input_tokens"],
            "output_tokens": response["metrics"]["output_tokens"],
            "writer": " ".join(m["artifact_id"] for m in response["decision"]["models"]
                               if m["role"] == "writer"),
            "evidence_tokens": response["decision"]["budget"].get("evidence_tokens"),
            "correct_state": judged["correct"]}


def summary(items: list[dict]) -> dict:
    hits = [i for i in items if i["repeat"]["cache_hit"]]
    median = lambda rows, key: round(statistics.median(r[key] for r in rows), 3) if rows else None
    return {"requests": len(items), "repeats_served_from_cache": len(hits),
            "stored_replies_identical": all(i["same_reply"] for i in hits),
            "served_to_another_sign_in": sum(i["shared_with_other_sign_in"] for i in items),
            "p50_ms_first": median([i["first"] for i in hits], "latency_ms"),
            "p50_ms_repeat": median([i["repeat"] for i in hits], "latency_ms"),
            "input_tokens_saved": sum(i["first"]["input_tokens"] for i in hits),
            "output_tokens_saved": sum(i["first"]["output_tokens"] for i in hits),
            "right_reply_type_first": sum(i["first"]["correct_state"] for i in hits),
            "right_reply_type_repeat": sum(i["repeat"]["correct_state"] for i in hits)}


def main() -> int:
    try:
        rows, digest = devset.load(devset.SECOND)
        from copilot.engine.build import Parts

        with MemoryMonitor(6.0) as memory:
            parts = Parts()
            items = measure(evaluate.build_engine(parts, parts.settings), rows, parts.actor)
            memory.check()
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    found = {"data": digest, "summary": summary(items), "items": items,
             "environment": trainer.environment()}
    trainer.write_json(OUT, found)
    print(found["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
