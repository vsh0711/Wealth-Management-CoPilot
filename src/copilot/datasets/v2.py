"""The V2 expansion of the training sets.

    uv run python -m copilot.datasets.v2 --check     # build in a scratch copy; change nothing
    uv run python -m copilot.datasets.v2 --apply     # only after a person approved the rows

`--apply` keeps a copy of the V1 training files in data/train/v1/, moves the drafted source
files into data/train/source/ and rebuilds the three training sets.
"""

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.datasets import build, train
from copilot.domain.errors import DataError

DRAFT_DIR = train.TRAIN_DIR / "v2_draft"
DRAFTS = {model: f"{model}_v2.txt" for model in ("router", "judge", "writer")}
ORDER = ("router", "judge", "writer")
KEPT = ("_train.jsonl", "_manifest.json", "_review.toml")


def drafted(folder: Path) -> dict[str, Path]:
    """Where each drafted source is now: waiting, or already part of the sources."""
    found = {}
    for model, name in DRAFTS.items():
        waiting, applied = folder / "v2_draft" / name, folder / "source" / name
        if not waiting.is_file() and not applied.is_file():
            raise DataError(f"no drafted source {name}")
        found[model] = applied if applied.is_file() else waiting
    return found


def snapshot(folder: Path) -> None:
    """Keep V1 exactly as it was trained. An existing copy is never overwritten."""
    target = folder / "v1"
    if target.exists():
        return
    target.mkdir()
    for model in ORDER:
        for suffix in KEPT:
            shutil.copy(folder / f"{model}{suffix}", target / f"{model}{suffix}")
    shutil.copy(folder / "01_data_audit.csv", target / "01_data_audit.csv")


def rebuild(folder: Path, embedders=None, seed: int = 42) -> dict:
    for model, file in drafted(folder).items():
        target = folder / "source" / DRAFTS[model]
        if file != target:
            shutil.move(file, target)
    return {model: train.BUILDERS[model](folder, embedders=embedders, seed=seed)
            for model in ORDER}


def report(folder: Path, manifests: dict, before: dict) -> dict:
    """What V2 adds to each training set, and which drafted rows the checks removed."""
    found = {}
    for model in ORDER:
        rows = [json.loads(l) for l in (folder / f"{model}_train.jsonl").read_text(
            encoding="utf-8").splitlines()]
        old = before[model]
        key = lambda r: json.dumps([r.get("text") or r["question"], r.get("passage"),
                                    r.get("evidence")], ensure_ascii=False, sort_keys=True)
        seen = {key(r) for r in old}
        added = [r for r in rows if key(r) not in seen]
        kept = {key(r) for r in rows}
        found[model] = {
            "v1_rows": len(old), "v2_rows": len(rows), "added": len(added),
            "v1_rows_no_longer_present": sum(key(r) not in kept for r in old),
            "added_by_language": dict(sorted(Counter(r["language"] for r in added).items())),
            "added_rows": added,
            "dropped": json.loads((folder / f"{model}_dropped.json").read_text(encoding="utf-8")),
            "to_read": manifests[model]["hindi_pairs_for_review"],
            # Close-meaning pairs that involve an added row, closest first.
            "pairs": [p for p in json.loads(
                (folder / f"{model}_hindi_review.json").read_text(encoding="utf-8"))
                if p["text"] in {r.get("text") or r["question"] for r in added}]}
    return found


def check(embedders=None, seed: int = 42, folder: Path = train.TRAIN_DIR) -> dict:
    """Build V2 in a scratch copy and report it. The project's files are not changed."""
    before = {model: [json.loads(l) for l in (folder / f"{model}_train.jsonl").read_text(
        encoding="utf-8").splitlines()] for model in ORDER}
    with tempfile.TemporaryDirectory() as temporary:
        scratch = Path(temporary) / "train"
        shutil.copytree(folder, scratch)
        manifests = rebuild(scratch, embedders, seed)
        return report(scratch, manifests, before)


def review_file(found: dict) -> str:
    cell = build.cell
    lines = ["# V2 training rows: please review, one model at a time", "",
             "Check that each label, answer and passage is right. Hindi and Hinglish rows were",
             "drafted by the coding assistant and have not been read by a native reader.", ""]
    head = {"router": ("Utterance", "Intent", "Data", "Risk"),
            "judge": ("Question", "Passage", "Label"),
            "writer": ("Question", "Type", "Evidence", "Answer")}
    cells = {
        "router": lambda r: (r["text"], r["intent"], r["data_need"], r["risk"]),
        "judge": lambda r: (r["question"], r["passage"], r["label"]),
        "writer": lambda r: (r["question"], r["status"],
                             " // ".join(e["text"] for e in r["evidence"]) or "none",
                             r["target"]["answer"])}
    for model in ORDER:
        part = found[model]
        lines += [f"## {model}: {part['added']} new rows "
                  f"({part['v1_rows']} in V1, {part['v2_rows']} in V2)", "",
                  "| ID | Lang | " + " | ".join(head[model]) + " |",
                  "|---" * (len(head[model]) + 2) + "|"]
        lines += [f"| {r['id']} | {r['language']} | "
                  + " | ".join(cell(str(v)) for v in cells[model](r)) + " |"
                  for r in part["added_rows"]]
        lines.append("")
    return "\n".join(lines)


def spot_check(found: dict, per_model: int = 20, seed: int = 42) -> str:
    """A short Hindi and Hinglish sample for a person who reads those languages."""
    import random

    generator = random.Random(seed)
    lines = ["# Hindi and Hinglish spot check", "",
             "For a reader of Hindi: is each sentence natural and does it mean what a user",
             "would say? Mark yes or no and suggest a better wording where it is no.", "",
             "| Model | ID | Sentence | Natural? | Better wording |", "|---|---|---|---|---|"]
    for model in ORDER:
        pool = {}
        for row in found[model]["added_rows"]:
            if row["language"] != "en":
                pool.setdefault(row.get("text") or row["question"], row["id"])
        for text, row_id in sorted(generator.sample(sorted(pool.items()),
                                                    min(per_model, len(pool))),
                                   key=lambda item: item[1]):
            lines.append(f"| {model} | {row_id} | {build.cell(text)} | | |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    from copilot.config import load_settings
    from copilot.registry import load_registry
    from copilot.retrieval.embed import TransformerEmbedder
    from copilot.runtime import cap_threads

    project = load_settings()
    cap_threads(project.threads)
    registry = load_registry()
    embedders = tuple(TransformerEmbedder(registry.embedder(slot))
                      for slot in ("default", "hinglish"))
    try:
        if args.apply:
            approval = DRAFT_DIR / "approval.toml"
            if not approval.is_file():
                raise DataError("cannot apply: record who approved the rows in "
                                "data/train/v2_draft/approval.toml")
            before = {m: [json.loads(l) for l in (train.TRAIN_DIR / f"{m}_train.jsonl")
                          .read_text(encoding="utf-8").splitlines()] for m in ORDER}
            snapshot(train.TRAIN_DIR)
            for model in ORDER:
                shutil.copy(approval, train.TRAIN_DIR / f"{model}_review.toml")
            found = report(train.TRAIN_DIR, rebuild(train.TRAIN_DIR, embedders, project.seed),
                           before)
        else:
            found = check(embedders, project.seed)
            build.write(DRAFT_DIR / "review.md", review_file(found))
            build.write(DRAFT_DIR / "hindi_spot_check.md", spot_check(found))
            build.write(DRAFT_DIR / "report.json", json.dumps(
                {m: {k: v for k, v in part.items() if k != "added_rows"}
                 for m, part in found.items()}, indent=1, ensure_ascii=False) + "\n")
    except DataError as exc:
        print(exc)
        return 1
    for model, part in found.items():
        print(f"{model}: {part['v1_rows']} -> {part['v2_rows']} (+{part['added']} "
              f"{part['added_by_language']}); {len(part['dropped'])} dropped; "
              f"{part['v1_rows_no_longer_present']} V1 rows no longer present; "
              f"{part['to_read']} to read")
    return 0


if __name__ == "__main__":
    sys.exit(main())
