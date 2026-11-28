"""Extra router validation and test rows, kept apart from the frozen files.

    uv run python -m copilot.datasets.extra              # build and check (status: draft)
    uv run python -m copilot.datasets.extra --freeze     # only after a person approved them
    uv run python -m copilot.datasets.extra --verify     # frozen files are unchanged

Fairness rule: in each split, for every combination of intent, data need, risk and
language, the extra set holds exactly `MULTIPLE` times as many rows as the frozen set, so
adding it changes the size of a split but not its mix. A row is rejected when it repeats a
protected text, a training row or a row of the other split (by wording, by spelling for
Hindi and Hinglish, or by meaning for English). Training uses the extra validation rows only
once they are frozen, and never reads test rows.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.datasets import build, heldout, leakage, train
from copilot.domain.errors import DataError
from copilot.retrieval.language import load_words
from copilot.retrieval.leakage import words

EXTRA_DIR = heldout.HELDOUT_DIR / "extra"
MULTIPLE = 2
SOURCES = {split: f"router_{split}.txt" for split in heldout.SPLITS}
OUTPUTS = {split: f"router_{split}_extra.jsonl" for split in heldout.SPLITS}
CELL = ("intent", "data_need", "risk", "language")


def load_rows(folder: Path = EXTRA_DIR) -> dict[str, list[dict]]:
    found = {}
    for split in heldout.SPLITS:
        rows = heldout.parse_router(folder / SOURCES[split])
        for number, row in enumerate(rows, 1):
            row["id"] = f"R-{split}x-{number:03d}"
        found[split] = rows
    return found


def existing_rows() -> dict[str, list[dict]]:
    """The frozen validation and test rows, and the training rows, as they are on disk."""
    read = lambda path: [json.loads(line)
                         for line in path.read_text(encoding="utf-8").splitlines()]
    return {"val": read(heldout.HELDOUT_DIR / "router_val.jsonl"),
            "test": read(heldout.HELDOUT_DIR / "router_test.jsonl"),
            "train": read(train.TRAIN_DIR / "router_train.jsonl")}


def validate(extra: dict, existing: dict, labels: dict) -> list[str]:
    problems = []
    rows = [r for split in heldout.SPLITS for r in extra[split]]
    for split in heldout.SPLITS:
        problems += [f"{r['id']}: split must be {split}" for r in extra[split]
                     if r["split"] != split]
    for row in rows:
        for name in CELL:
            if row[name] not in labels["router"][name]:
                problems.append(f"{row['id']}: unknown {name} {row[name]!r}")
        if (row["language"] == "hi") != bool(re.search(r"[\u0900-\u097F]", row["text"])):
            problems.append(f"{row['id']}: language does not match the script")

    seen = {tuple(words(r["text"])): f"an existing {name} row"
            for name, items in existing.items() for r in items}
    for row in rows:
        key = tuple(words(row["text"]))
        if key in seen:
            problems.append(f"{row['id']}: repeats {seen[key]}")
        seen[key] = row["id"]

    used = {r["family"] for items in existing.values() for r in items}
    families = {split: {r["family"] for r in extra[split]} for split in heldout.SPLITS}
    problems += [f"family {f} is already used" for f in sorted({r["family"] for r in rows} & used)]
    problems += [f"family {f} is in both splits"
                 for f in sorted(set.intersection(*families.values()))]

    cell = lambda r: tuple(r[name] for name in CELL)
    for split in heldout.SPLITS:
        have = Counter(map(cell, extra[split]))
        base = Counter(map(cell, existing[split]))
        problems += [f"{split} {'/'.join(key)}: need {MULTIPLE * base[key]} rows, "
                     f"have {have[key]}" for key in sorted(set(have) | set(base))
                     if have[key] != MULTIPLE * base[key]]
    return problems


def _text(source: str, row: dict) -> leakage.Text:
    return leakage.Text(source, row["text"], row["family"], row["split"])


def spelling_matches(candidates: list, references: list, plain) -> list[leakage.Finding]:
    """Hindi and Hinglish rows that closely resemble a reference letter for letter."""
    prepared = [(r, g) for r in references if (g := train.character_grams(r.text))]
    found = []
    for candidate in candidates:
        own = set() if plain(candidate) else train.character_grams(candidate.text)
        scores = [(len(own & g) / len(own | g), r) for r, g in prepared] if own else []
        score, match = max(scores, key=lambda pair: pair[0], default=(0.0, None))
        if score >= train.CHARACTER_OVERLAP:
            found.append(leakage.Finding("similar spelling", candidate, match, f"{score:.2f}"))
    return found


def scan(extra: dict, existing: dict, embedders=None) -> dict:
    """`rejected` must be empty to freeze; `to_read` is for a person."""
    protected = leakage.protected_texts()
    close = [t for t in protected if not t.source.startswith("field guide")]
    vocabulary = load_words()
    plain = lambda t: build.is_english(t, vocabulary)
    old = {name: [_text(f"{name} {r['id']}", r) for r in items]
           for name, items in existing.items()}
    new = {split: [_text(r["id"], r) for r in extra[split]] for split in heldout.SPLITS}
    level = None
    if embedders is not None:
        report = json.loads(
            (heldout.HELDOUT_DIR / "leakage_report.json").read_text(encoding="utf-8"))
        level = report["multilingual_calibration"]["threshold"]

    rejected, to_read = [], []
    for split, other in zip(heldout.SPLITS, reversed(heldout.SPLITS)):
        candidates, base = new[split], old[split]
        apart = old[other] + new[other] + old["train"]
        rejected += leakage.scan_against(candidates, protected + apart + base)
        corpus = leakage.Corpus(candidates)
        rejected += [f for c in candidates for f in corpus.check(c)
                     if f.other.family != c.family and f.text.source < f.other.source]
        rejected += spelling_matches(candidates, close + apart, plain)
        if embedders is None:
            continue
        english, multilingual = embedders
        first = [c for c in candidates if plain(c)]
        rest = [c for c in candidates if not plain(c)]
        # English: a close match outside this split is rejected.
        rejected += leakage.similar_meaning(
            first, [t for t in close + apart if plain(t)], english)
        # Hindi and Hinglish scores are less reliable, so a person reads the close pairs.
        to_read += leakage.similar_meaning(rest, close + apart, multilingual, level)
        # Closeness within a split is not leakage, only possible repetition.
        to_read += leakage.similar_meaning(first, [t for t in base if plain(t)], english)

    describe = lambda f: {"rule": f.rule, "row": f.text.source, "question": f.text.text,
                          "matches": f.other.source, "other": f.other.text, "detail": f.detail}
    return {"rows_checked": sum(map(len, new.values())),
            "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
            "meaning_checked": embedders is not None,
            "rejected": [describe(f) for f in rejected],
            "to_read": [describe(f) for f in to_read]}


def closeness_to_training(rows: list[dict], training: list[dict]) -> float:
    """Mean share of 4-character pieces each row has in common with its closest training row.

    Lower means the rows are further from what the model learned from.
    """
    prepared = [g for r in training if (g := train.character_grams(r["text"]))]
    best = [max(len(own & g) / len(own | g) for g in prepared)
            for r in rows if (own := train.character_grams(r["text"]))]
    return round(sum(best) / len(best), 4)


def review_table(extra: dict) -> str:
    lines = ["# Extra router validation and test rows: please review", ""]
    for split in heldout.SPLITS:
        lines += [f"## {split}: {len(extra[split])} rows", "",
                  "| ID | Utterance | Intent | Data | Risk | Lang |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {build.cell(r['text'])} | {r['intent']} | {r['data_need']} "
                  f"| {r['risk']} | {r['language']} |" for r in extra[split]]
        lines.append("")
    return "\n".join(lines)


def run(folder: Path = EXTRA_DIR, embedders=None, freeze: bool = False) -> dict:
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file():
        if json.loads(manifest_file.read_text(encoding="utf-8"))["status"] == "frozen":
            raise DataError("the extra rows are frozen; they cannot be rebuilt")
    extra, existing = load_rows(folder), existing_rows()
    problems = validate(extra, existing, heldout.load_labels())
    if problems:
        raise DataError("invalid rows:\n  " + "\n  ".join(problems))
    report = scan(extra, existing, embedders)
    review = build.read_review(folder)
    if freeze and review is None:
        raise DataError("cannot freeze: record who approved the rows in review.toml")
    if freeze and (report["rejected"] or not report["field_guide_checked"]
                   or not report["meaning_checked"]):
        raise DataError("cannot freeze: the leakage scan must be complete and have no rejections")

    files, counts = {}, {}
    for split, rows in extra.items():
        target = folder / OUTPUTS[split]
        build.write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                                    for r in rows))
        files[target.name] = {"rows": len(rows), "sha256": build.digest(target)}
        counts[split] = {c: dict(sorted(Counter(r[c] for r in rows).items())) for c in CELL}
    build.write(folder / "leakage_report.json",
                json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    build.write(folder / "review.md", review_table(extra))
    manifest = {
        "status": "frozen" if freeze else "draft",
        "author": "drafted by the coding assistant",
        "review": review,
        "files": files,
        "sources": {name: build.digest(folder / name) for name in SOURCES.values()},
        "counts": counts,
        "leakage": {"rejected": len(report["rejected"]), "to_read": len(report["to_read"])},
        "closeness_to_training": {
            f"{split} {kind}": closeness_to_training(rows, existing["train"])
            for split in heldout.SPLITS
            for kind, rows in (("frozen", existing[split]), ("extra", extra[split]))},
    }
    build.write(manifest_file, json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify(folder: Path = EXTRA_DIR) -> list[str]:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    changed = [n for n, v in manifest["files"].items()
               if not (folder / n).is_file() or build.digest(folder / n) != v["sha256"]]
    changed += [n for n, v in manifest["sources"].items()
                if not (folder / n).is_file() or build.digest(folder / n) != v]
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--verify", action="store_true")
    parser.add_argument("--no-meaning", action="store_true", help="cannot freeze with this")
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
        manifest = run(embedders=embedders, freeze=args.freeze)
    except DataError as exc:
        print(exc)
        return 1
    found = manifest["leakage"]
    for name, info in manifest["files"].items():
        print(f"{name}: {info['rows']} rows")
    print(f"status: {manifest['status']}; "
          f"{found['rejected']} rejected, {found['to_read']} to read "
          f"(files in {EXTRA_DIR.relative_to(paths.ROOT)})")
    print(f"closeness to training: {manifest['closeness_to_training']}")
    return 1 if found["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
