"""Build, check and freeze the validation and test sets.

    uv run python -m copilot.datasets.build              # build and check (status: draft)
    uv run python -m copilot.datasets.build --freeze     # only after a person approved them
    uv run python -m copilot.datasets.build --verify     # frozen files are unchanged

Source rows are in data/heldout/source/. A frozen set refuses to be rebuilt.
"""

import argparse
import hashlib
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.datasets import heldout, leakage
from copilot.datasets.validate import validate
from copilot.domain.dataset import load_dataset
from copilot.domain.errors import DataError
from copilot.retrieval.language import detect, load_words

VALIDATION_SAMPLE = 0.2


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def later_texts(root: Path = paths.ROOT / "data") -> list[leakage.Text]:
    """Questions added after the first held-out sets: the extra sets and practice requests.

    Training rows may not copy them either.
    """
    found = []
    for file in [*sorted((root / "heldout").glob("extra*/*.jsonl")),
                 *sorted((root / "runtime_dev").glob("*.jsonl"))]:
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            found.append(leakage.Text(f"{file.stem} {row['id']}",
                                      row.get("text") or row["question"]))
    return found


def candidate_texts(rows: dict) -> list[leakage.Text]:
    """One entry per distinct question and family."""
    found = {}
    for items in rows.values():
        for row in items:
            key = (row["model"], row["family"], heldout.question_text(row))
            found.setdefault(key, leakage.Text(row["id"], heldout.question_text(row),
                                               row["family"], row["split"]))
    return list(found.values())


def is_english(text: leakage.Text, words) -> bool:
    return not detect(text.text, words, 2).hinglish


def meaning_check(rows: dict, candidates: list, protected: list, embedders) -> tuple[list, dict]:
    """English pairs use the first embedder; pairs with Hindi or Hinglish use the second."""
    english, multilingual = embedders
    words = load_words()
    close = [t for t in protected if not t.source.startswith("field guide")]
    both_english = lambda a, b: is_english(a, words) and is_english(b, words)
    flagged = leakage.similar_meaning(candidates, close, english, wanted=both_english)

    subject = {r["id"]: r["intent"] for r in rows["router"]}
    other = [t for t in candidates if t.source in subject and not is_english(t, words)]
    calibration = leakage.calibrate(other, multilingual, subject)
    flagged += leakage.similar_meaning(
        candidates, close, multilingual, calibration["threshold"],
        wanted=lambda a, b: not both_english(a, b))
    return flagged, calibration


def scan(rows: dict, embedders=None) -> dict:
    candidates = candidate_texts(rows)
    protected = leakage.protected_texts()
    rejected = (leakage.scan_against(candidates, protected)
                + leakage.scan_between_splits(candidates))
    flagged, calibration = [], None
    if embedders is not None:
        flagged, calibration = meaning_check(rows, candidates, protected, embedders)
    describe = lambda f: {"rule": f.rule, "row": f.text.source, "question": f.text.text,
                          "matches": f.other.source, "other": f.other.text, "detail": f.detail}
    return {
        "questions_checked": len(candidates),
        "protected_texts": len(protected),
        "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
        "meaning_checked": embedders is not None,
        "multilingual_calibration": calibration,
        "rejected": [describe(f) for f in rejected],
        "flagged_for_review": [describe(f) for f in flagged],
    }


def cell(text: str) -> str:
    return text.replace("|", "/")


def review_tables(rows: dict, pick) -> list[str]:
    out = []
    shown = {m: [r for r in items if pick(r)] for m, items in rows.items()}
    out += ["## M1 router", "", "| ID | Utterance | Intent | Data | Risk | Lang |",
            "|---|---|---|---|---|---|"]
    out += [f"| {r['id']} | {cell(r['text'])} | {r['intent']} | {r['data_need']} | {r['risk']} "
            f"| {r['language']} |" for r in shown["router"]]
    out += ["", "## M2 evidence judge", "", "| ID | Question | Passage | Source | Label |",
            "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {cell(r['question'])} | {cell(r['passage'])} | {r['passage_source']} "
            f"| {r['label']} |" for r in shown["judge"]]
    out += ["", "## M3 writer", "", "| ID | Question | Status | Target answer | Sources |",
            "|---|---|---|---|---|"]
    for r in shown["writer"]:
        target = " ".join(x for x in (
            r["target"]["answer"],
            r["target"]["assumptions"] and f"Assumptions: {r['target']['assumptions']}",
            r["target"]["calculation"] and f"Calculation: {r['target']['calculation']}") if x)
        sources = ", ".join(e["source"].removeprefix("record:") for e in r["evidence"]) or "none"
        out.append(f"| {r['id']} | {cell(r['question'])} | {r['status']} | {cell(target)} "
                   f"| {sources} |")
    return out


def validation_sample(rows: dict, seed: int) -> set[str]:
    """About a fifth of validation, drawn from every label."""
    columns = {"router": "intent", "judge": "label", "writer": "status"}
    generator, chosen = random.Random(seed), set()
    for model, items in rows.items():
        groups: dict[str, list[str]] = {}
        for row in items:
            if row["split"] == "val":
                groups.setdefault(row[columns[model]], []).append(row["id"])
        for label in sorted(groups):
            count = max(1, math.ceil(len(groups[label]) * VALIDATION_SAMPLE))
            chosen.update(generator.sample(groups[label], count))
    return chosen


def read_review(folder: Path) -> dict | None:
    file = folder / "review.toml"
    if not file.is_file():
        return None
    return {k: str(v) for k, v in read_toml(file).items()}


def build(folder: Path = heldout.HELDOUT_DIR, source: Path | None = None, embedders=None,
          seed: int = 42, freeze: bool = False) -> dict:
    source = source or folder / "source"
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file():
        if json.loads(manifest_file.read_text(encoding="utf-8"))["status"] == "frozen":
            raise DataError("these sets are frozen; they cannot be rebuilt")
    rows = heldout.load_rows(source)
    problems = validate(rows, heldout.load_labels(), load_dataset())
    if problems:
        raise DataError("invalid rows:\n  " + "\n  ".join(problems))
    report = scan(rows, embedders)
    review = read_review(folder)
    if freeze and review is None:
        raise DataError("cannot freeze: record who approved the rows in review.toml")
    if freeze and (report["rejected"] or not report["field_guide_checked"]
                   or not report["meaning_checked"]):
        raise DataError("cannot freeze: the leakage scan must be complete and have no rejections")

    files = {}
    for model, items in rows.items():
        for split in heldout.SPLITS:
            target = folder / f"{model}_{split}.jsonl"
            write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                                  for r in items if r["split"] == split))
            files[target.name] = {"rows": sum(r["split"] == split for r in items),
                                  "sha256": digest(target)}
    write(folder / "leakage_report.json",
          json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    write(folder / "review_test.md", "\n".join(
        ["# Test rows: please review every one", "",
         *review_tables(rows, lambda r: r["split"] == "test")]) + "\n")
    sample = validation_sample(rows, seed)
    write(folder / "review_val_sample.md", "\n".join(
        [f"# Validation sample: {len(sample)} rows", "",
         *review_tables(rows, lambda r: r["id"] in sample)]) + "\n")

    columns = {"router": ("intent", "data_need", "risk", "language"),
               "judge": ("label", "language"),
               "writer": ("status",)}
    manifest = {
        "status": "frozen" if freeze else "draft",
        "author": "drafted by the coding assistant",
        "review": review,
        "files": files,
        "sources": {f.name: digest(f) for f in sorted(source.glob("*.txt"))},
        "labels_sha256": digest(heldout.LABELS_FILE),
        "counts": {m: {c: {s: dict(sorted(Counter(
            r[c] for r in items if r["split"] == s).items())) for s in heldout.SPLITS}
            for c in columns[m]} for m, items in rows.items()},
        "leakage": {"rejected": len(report["rejected"]),
                    "flagged_for_review": len(report["flagged_for_review"])},
    }
    write(manifest_file, json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify(folder: Path = heldout.HELDOUT_DIR) -> list[str]:
    """Return what differs from the manifest."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    changed = [name for name, info in manifest["files"].items()
               if not (folder / name).is_file() or digest(folder / name) != info["sha256"]]
    changed += [name for name, value in manifest["sources"].items()
                if not (folder / "source" / name).is_file()
                or digest(folder / "source" / name) != value]
    if digest(heldout.LABELS_FILE) != manifest["labels_sha256"]:
        changed.append("labels.toml")
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--verify", action="store_true")
    parser.add_argument("--no-meaning", action="store_true",
                        help="skip the embedding similarity check (cannot freeze)")
    args = parser.parse_args(argv)
    if args.verify:
        changed = verify()
        print("unchanged" if not changed else f"CHANGED: {', '.join(changed)}")
        return 1 if changed else 0

    from copilot.config import load_settings
    from copilot.runtime import cap_threads

    embedders = None
    if not args.no_meaning:
        from copilot.registry import load_registry
        from copilot.retrieval.embed import TransformerEmbedder

        cap_threads(load_settings().threads)
        registry = load_registry()
        embedders = tuple(TransformerEmbedder(registry.embedder(slot))
                          for slot in ("default", "hinglish"))
    try:
        manifest = build(embedders=embedders, seed=load_settings().seed, freeze=args.freeze)
    except DataError as exc:
        print(exc)
        return 1
    for name, info in manifest["files"].items():
        print(f"{name}: {info['rows']} rows")
    print(f"status: {manifest['status']}; leakage: {manifest['leakage']['rejected']} rejected, "
          f"{manifest['leakage']['flagged_for_review']} flagged "
          f"(files in {heldout.HELDOUT_DIR.relative_to(paths.ROOT)})")
    return 1 if manifest["leakage"]["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
