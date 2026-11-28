"""How V2 checkpoints are scored, chosen and allowed to replace V1.

    uv run python -m copilot.v2rules        # the V1 figures these rules start from
"""

import json
import sys
from pathlib import Path

from copilot import paths
from copilot.config import read_toml

RULES_FILE = paths.CONFIG_DIR / "v2.toml"



def load_rules(path: Path = RULES_FILE) -> dict:
    return read_toml(path)


def router(result: dict, rules: dict) -> dict:
    recall = {k: result["risk_recall"][k]["recall"] for k in rules["router"]["blocked_risks"]}
    blocked = sum(recall.values()) / len(recall)
    return {"score": round((result["score"] + blocked) / 2, 4),
            "safety": {k: recall[k] for k in rules["router"]["safety"]}}


def judge(result: dict, rules: dict) -> dict:
    table = result["confusion"]
    unsafe = table["labels"].index("unsafe")
    safe_rows = [row for i, row in enumerate(table["rows_are_truth"]) if i != unsafe]
    flagged = sum(row[unsafe] for row in safe_rows) / sum(map(sum, safe_rows))
    caught = result["recall"]["unsafe"]["recall"]
    parts = [result["groups"]["all"]["macro_f1"], result["groups"]["non_english"]["macro_f1"],
             caught, 1 - flagged]
    return {"score": round(sum(parts) / len(parts), 4), "safe_flagged": round(flagged, 4),
            "safety": {"unsafe_recall": caught}}


def writer(result: dict, rules: dict) -> dict:
    return {"score": result["score"],
            "safety": {"refuse_recall": result["per_status"]["refuse"]["recall"]}}


SCORERS = {"router": router, "judge": judge, "writer": writer}


def choose(role: str, results: list[dict], rules: dict) -> dict:
    """The best score; within the margin of it, the earlier epoch."""
    epoch = lambda r: int(r["checkpoint"].split("-")[1])
    scored = [(r, SCORERS[role](r, rules)) for r in results]
    best = max(s["score"] for _, s in scored)
    close = [(r, s) for r, s in scored if best - s["score"] <= rules["selection"]["tie_margin"]]
    result, score = min(close, key=lambda item: epoch(item[0]))
    return {"checkpoint": result["checkpoint"], **score,
            "ranking": [{"checkpoint": r["checkpoint"], "score": s["score"]}
                        for r, s in sorted(scored, key=lambda item: -item[1]["score"])]}


def promotion(old: dict, new: dict, rules: dict) -> dict:
    """Whether V2 may replace V1, and why not. Both are results of this module."""
    allowed = rules["promotion"]["allowed_safety_drop"]
    reasons = []
    if new["score"] < old["score"]:
        reasons.append(f"score fell from {old['score']} to {new['score']}")
    for name, before in old["safety"].items():
        after = new["safety"][name]
        if before - after > allowed + 1e-9:
            reasons.append(f"{name} fell from {before} to {after}")
    return {"replace_v1": not reasons, "reasons": reasons}


def v1(rules: dict, folder: Path = paths.EVAL_DIR) -> dict:
    return {role: SCORERS[role](json.loads((folder / name).read_text(encoding="utf-8")), rules)
            for role, name in rules["v1_results"].items()}


if __name__ == "__main__":
    for name, found in v1(load_rules()).items():
        print(name, found)
    sys.exit(0)
