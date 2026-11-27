"""Choose routed R2 settings on the dev half, by a rule fixed here in advance.

    uv run python -m copilot.retrieval.tune

Rule, applied to settings with no forbidden or outdated result:
  1. highest recall within 10 returned sentences (fair across chunk sizes)
  2. then highest MRR@10
  3. then the fewest changes from the starting settings
  4. then the smallest change in chunk size, word threshold and fusion constant
The tool writes the result to eval/results; it does not edit the configuration.
"""

import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from copilot import paths
from copilot.domain.errors import DataError

# Settings approved before any tuning.
START = {"sentences_per_chunk": 2, "rrf_k": 60, "hinglish_min_words": 2}
# The word threshold is a design decision (Hinglish goes to the multilingual embedder),
# so it is held fixed and the other two settings are tuned around it.
GRID = {"sentences_per_chunk": (1, 2, 3),
        "rrf_k": (0, 1, 2, 5, 10, 30, 60, 100),
        "hinglish_min_words": (START["hinglish_min_words"],)}


def preference(row: dict) -> tuple:
    """Smaller sorts first."""
    changed = sum(row[name] != START[name] for name in START)
    distance = tuple(abs(row[name] - START[name]) for name in
                     ("sentences_per_chunk", "hinglish_min_words", "rrf_k"))
    return (-row["recall_in_10_sentences"], -row["mrr_at_10"], changed, distance)


def select(rows: list[dict]) -> dict:
    safe = [r for r in rows if r["forbidden_cases"] == 0 and r["stale_version_cases"] == 0]
    if not safe:
        raise DataError("no setting is free of forbidden and outdated results")
    return min(safe, key=preference)


def main() -> int:
    from copilot.config import load_settings
    from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
    from copilot.registry import load_registry
    from copilot.retrieval import evaluate as ev
    from copilot.retrieval.index import Index, build_index
    from copilot.retrieval.settings import load_retrieval_settings
    from copilot.runtime import cap_threads

    status, questions = ev.load_questions()
    if status != "approved":
        print(f"Not run: the question set is '{status}', not approved.")
        return 2
    dev = [q for q in questions if q.split == "dev" and not ev.is_record_question(q)]
    cap_threads(load_settings().threads)
    sessions = SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
    base, registry, made = load_retrieval_settings(), load_registry(), {}
    rows = []
    with tempfile.TemporaryDirectory() as scratch:
        for size in GRID["sentences_per_chunk"]:
            folder = Path(scratch) / f"size{size}"
            keys = dict.fromkeys(registry.embedders.values())
            from copilot.retrieval.embed import TransformerEmbedder
            for key in keys:
                made.setdefault(key, TransformerEmbedder(
                    registry.models[key], base.max_tokens, base.batch_size))
            build_index([made[k] for k in keys], size, folder)
            index = Index(folder)
            for rrf_k in GRID["rrf_k"]:
                for min_words in GRID["hinglish_min_words"]:
                    settings = replace(base, sentences_per_chunk=size, rrf_k=rrf_k,
                                       hinglish_min_words=min_words)
                    retriever = ev.build_configs(index, sessions, settings, registry,
                                                 made)["R2-routed"]
                    rows.append({"sentences_per_chunk": size, "rrf_k": rrf_k,
                                 "hinglish_min_words": min_words,
                                 **ev.score(ev.run(retriever, dev))})
            index.close()

    results = paths.EVAL_DIR / "results"
    ev.write_csv(results / "dev_sweep.csv", rows)
    best = select(rows)
    start = next(r for r in rows if all(r[k] == v for k, v in START.items()))
    summary = {"rule": __doc__.split("Rule, applied", 1)[1].split("The tool")[0].strip(),
               "settings_tried": len(rows), "dev_questions": len(dev),
               "start": start, "chosen": best}
    (results / "tuning.json").write_text(json.dumps(summary, indent=2) + "\n",
                                         encoding="utf-8", newline="\n")
    shown = ("sentences_per_chunk", "rrf_k", "hinglish_min_words", "recall_in_10_sentences",
             "recall_at_5", "mrr_at_10")
    print("start ", {k: start[k] for k in shown})
    print("chosen", {k: best[k] for k in shown})
    return 0


if __name__ == "__main__":
    sys.exit(main())
