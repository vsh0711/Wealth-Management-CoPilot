"""Record what it costs to hold one trained model at a time and to switch between them.

    uv run python -m copilot.engine.switching

Each of the three roles is loaded alone, answers once, and is released before the next.
"""

import gc
import sys
import time

from copilot import paths
from copilot.config import load_settings
from copilot.domain.errors import DataError, DomainError
from copilot.engine.settings import load_runtime
from copilot.training import trainer
from copilot.training.monitor import MemoryMonitor

OUT = paths.EVAL_DIR / "runtime" / "model_switch.json"
QUESTION = "What is the same-day request cutoff on business days?"
PASSAGE = "Requests received before the cutoff on a business day are processed that day."
ROUNDS = 3


def calls() -> dict:
    """How each role is built and called once."""
    from copilot.engine.models import Judge, Router, WriterModel

    row = {"question": QUESTION,
           "evidence": [{"source": "practice", "text": PASSAGE, "kind": "policy"}]}
    return {"router": (Router, lambda m: m.classify(QUESTION)),
            "judge": (Judge, lambda m: m.judge(QUESTION, [PASSAGE])),
            "writer": (WriterModel, lambda m: m.write(row, 64))}


def measure(settings: dict, roles: dict, rounds: int = ROUNDS,
            clock=time.perf_counter) -> list[dict]:
    found = []
    for number in range(1, rounds + 1):
        for role, (build, use) in roles.items():
            began = clock()
            model = build(settings)
            loaded = clock()
            use(model)
            used = clock()
            del model
            gc.collect()
            found.append({"round": number, "role": role,
                          "load_ms": round((loaded - began) * 1000, 1),
                          "first_call_ms": round((used - loaded) * 1000, 1),
                          "release_ms": round((clock() - used) * 1000, 1)})
    return found


def main() -> int:
    project = load_settings()
    try:
        from copilot.runtime import cap_threads, set_seed

        cap_threads(project.threads)
        set_seed(project.seed)
        with MemoryMonitor(project.ram_cap_gb) as memory:
            rows = measure(load_runtime(), calls())
            memory.check()
    except (DomainError, DataError, ValueError, OSError) as exc:
        print(f"stopped: {exc}")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    trainer.write_json(OUT, {"one_model_at_a_time": True, "switches": rows,
                             "peak_ram_gib": round(memory.peak_gib, 3),
                             "environment": trainer.environment()})
    for row in rows:
        print(row)
    print(f"peak memory {memory.peak_gib:.2f} GiB; written to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
