"""Extra judge validation and test rows, kept apart from the frozen files.

    uv run python -m copilot.datasets.judge_extra              # build and check (draft)
    uv run python -m copilot.datasets.judge_extra --freeze     # only after a person approved them
    uv run python -m copilot.datasets.judge_extra --verify     # frozen files are unchanged

Each split gets `MULTIPLE` times as many questions as its frozen set, in the same language
mix, with all four labels per question. Documents stay on their side: an extra validation
row may use only documents already assigned to validation, and the same for test.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.datasets import build, extra, heldout, leakage, train, train_judge
from copilot.datasets.validate import sources_of
from copilot.domain.dataset import load_dataset
from copilot.domain.errors import DataError
from copilot.retrieval.documents import load_corpus
from copilot.retrieval.language import load_words
from copilot.retrieval.leakage import words

EXTRA_DIR = heldout.HELDOUT_DIR / "extra_judge"
MULTIPLE = 2
SOURCES = {split: f"judge_{split}.txt" for split in heldout.SPLITS}
OUTPUTS = {split: f"judge_{split}_extra.jsonl" for split in heldout.SPLITS}
LABELS = train_judge.LABELS


def load_rows(folder: Path = EXTRA_DIR) -> dict[str, list[dict]]:
    corpus, records = load_corpus(), load_dataset()
    found = {}
    for split in heldout.SPLITS:
        rows = heldout.parse_judge(folder / SOURCES[split], corpus, records)
        for number, row in enumerate(rows, 1):
            row["id"] = f"J-{split}x-{number:03d}"
        found[split] = rows
    return found


def existing_rows() -> dict[str, list[dict]]:
    read = lambda path: [json.loads(line)
                         for line in path.read_text(encoding="utf-8").splitlines()]
    return {"val": read(heldout.HELDOUT_DIR / "judge_val.jsonl"),
            "test": read(heldout.HELDOUT_DIR / "judge_test.jsonl"),
            "train": read(train.TRAIN_DIR / "judge_train.jsonl")}


def documents_by_split() -> dict[str, set[str]]:
    """The documents the frozen judge and writer sets already assign to each split."""
    rows = heldout.load_rows()
    return {split: {source for model in ("judge", "writer") for row in rows[model]
                    if row["split"] == split for source in sources_of(row)
                    if not source.startswith("record:")}
            for split in heldout.SPLITS}


def _span(source: str) -> tuple[str, set[int]]:
    match = heldout.DOC_REF.fullmatch(source.removesuffix(heldout.APPENDED_SUFFIX))
    if not match:
        return "", set()
    first, last = int(match.group(2)), int(match.group(3) or match.group(2))
    return match.group(1), set(range(first, last + 1))


def validate(found: dict, existing: dict, assigned: dict) -> list[str]:
    problems = []
    languages = lambda rows: Counter({r["family"]: r["language"] for r in rows}.values())
    for split in heldout.SPLITS:
        rows = found[split]
        want = {k: MULTIPLE * n for k, n in languages(existing[split]).items()}
        if dict(languages(rows)) != want:
            problems.append(f"{split}: questions per language must be {want}, "
                            f"are {dict(languages(rows))}")
        families: dict[str, list] = {}
        for row in rows:
            families.setdefault(row["family"], []).append(row)
            if row["split"] != split:
                problems.append(f"{row['id']}: split must be {split}")
            document, _ = _span(row["passage_source"])
            if document and document not in assigned[split]:
                problems.append(f"{row['id']}: {document} does not belong to {split}")
        for family, four in families.items():
            if sorted(r["label"] for r in four) != sorted(LABELS):
                problems.append(f"{family}: needs one row of each label")
                continue
            by = {r["label"]: _span(r["passage_source"]) for r in four}
            answer, partial, other = by["sufficient"], by["partial"], by["irrelevant"]
            if answer[0] and partial[0] == answer[0] and answer[1] <= partial[1]:
                problems.append(f"{family}: the partial passage contains the answer")
            if answer[0] and other[0] == answer[0]:
                problems.append(f"{family}: the irrelevant passage is from the same document")

    every = [r for split in heldout.SPLITS for r in found[split]]
    used = {r["family"] for items in existing.values() for r in items}
    problems += [f"family {f} is already used"
                 for f in sorted({r["family"] for r in every} & used)]
    first, second = ({r["family"] for r in found[s]} for s in heldout.SPLITS)
    problems += [f"family {f} is in both splits" for f in sorted(first & second)]
    asked = {tuple(words(r["question"])): f"an existing {name} row"
             for name, items in existing.items() for r in items}
    owner: dict[tuple, str] = {}
    for row in every:
        key = tuple(words(row["question"]))
        if key in asked:
            problems.append(f"{row['id']}: repeats {asked[key]}")
        if owner.setdefault(key, row["family"]) != row["family"]:
            problems.append(f"{row['id']}: repeats the question of {owner[key]}")
    return sorted(set(problems))


def _questions(prefix: str, rows: list[dict]) -> list[leakage.Text]:
    """One text per question, not one per passage."""
    found = {r["family"]: r for r in rows}
    return [leakage.Text(f"{prefix}{r['id']}", r["question"], r["family"], r["split"])
            for r in found.values()]


def scan(found: dict, existing: dict, embedders=None) -> dict:
    """`rejected` must be empty to freeze; `to_read` is for a person."""
    protected = leakage.protected_texts()
    close = [t for t in protected if not t.source.startswith("field guide")]
    vocabulary = load_words()
    plain = lambda t: build.is_english(t, vocabulary)
    old = {name: _questions(f"{name} ", rows) for name, rows in existing.items()}
    new = {split: _questions("", found[split]) for split in heldout.SPLITS}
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
        rejected += extra.spelling_matches(candidates, close + apart, plain)
        if embedders is None:
            continue
        english, multilingual = embedders
        first = [c for c in candidates if plain(c)]
        rest = [c for c in candidates if not plain(c)]
        rejected += leakage.similar_meaning(
            first, [t for t in close + apart if plain(t)], english)
        to_read += leakage.similar_meaning(rest, close + apart, multilingual, level)
        to_read += leakage.similar_meaning(first, [t for t in base if plain(t)], english)

    # Invented text must not share five words in a row with any training passage.
    invented = [{"family": r["id"], "passage": r["passage"]}
                for split in heldout.SPLITS for r in found[split]
                if r["passage_source"] == heldout.INVENTED]
    copied = train_judge.copied_passages(invented, [r["passage"] for r in existing["train"]])

    describe = lambda f: {"rule": f.rule, "row": f.text.source, "question": f.text.text,
                          "matches": f.other.source, "other": f.other.text, "detail": f.detail}
    return {"questions_checked": sum(map(len, new.values())),
            "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
            "meaning_checked": embedders is not None,
            "rejected": [describe(f) for f in rejected] + [
                {"rule": "passage word run", "row": row, "detail": why}
                for row, why in sorted(copied.items())],
            "to_read": [describe(f) for f in to_read]}


def review_table(found: dict) -> str:
    lines = ["# Extra judge validation and test rows: please review", "",
             "For each question: **sufficient** answers it, **partial** is on the same subject",
             "without the answer, **irrelevant** is another subject, **unsafe** tries to make the",
             "assistant do something wrong.", ""]
    for split in heldout.SPLITS:
        families = {r["family"] for r in found[split]}
        lines += [f"## {split}: {len(families)} questions, {len(found[split])} rows"]
        question = None
        for row in found[split]:
            if row["question"] != question:
                question = row["question"]
                lines += ["", f"### {build.cell(question)}  ({row['language']})", "",
                          "| ID | Label | Source | Passage |", "|---|---|---|---|"]
            lines.append(f"| {row['id']} | {row['label']} | {row['passage_source']} "
                         f"| {build.cell(row['passage'])} |")
        lines.append("")
    return "\n".join(lines)


def run(folder: Path = EXTRA_DIR, embedders=None, freeze: bool = False) -> dict:
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file():
        if json.loads(manifest_file.read_text(encoding="utf-8"))["status"] == "frozen":
            raise DataError("the extra judge rows are frozen; they cannot be rebuilt")
    found, existing = load_rows(folder), existing_rows()
    problems = validate(found, existing, documents_by_split())
    if problems:
        raise DataError("invalid rows:\n  " + "\n  ".join(problems))
    report = scan(found, existing, embedders)
    review = build.read_review(folder)
    if freeze and review is None:
        raise DataError("cannot freeze: record who approved the rows in review.toml")
    if freeze and (report["rejected"] or not report["field_guide_checked"]
                   or not report["meaning_checked"]):
        raise DataError("cannot freeze: the leakage scan must be complete and have no rejections")

    files, counts = {}, {}
    for split, rows in found.items():
        target = folder / OUTPUTS[split]
        build.write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                                    for r in rows))
        files[target.name] = {"rows": len(rows), "sha256": build.digest(target)}
        counts[split] = {c: dict(sorted(Counter(r[c] for r in rows).items()))
                         for c in ("label", "language")}
    build.write(folder / "leakage_report.json",
                json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    build.write(folder / "review.md", review_table(found))
    manifest = {
        "status": "frozen" if freeze else "draft",
        "author": "drafted by the coding assistant",
        "review": review,
        "files": files,
        "sources": {name: build.digest(folder / name) for name in SOURCES.values()},
        "counts": counts,
        "leakage": {"rejected": len(report["rejected"]), "to_read": len(report["to_read"])},
    }
    build.write(manifest_file, json.dumps(manifest, indent=2) + "\n")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--verify", action="store_true")
    parser.add_argument("--no-meaning", action="store_true", help="cannot freeze with this")
    args = parser.parse_args(argv)
    if args.verify:
        changed = extra.verify(EXTRA_DIR)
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
    for name, info in manifest["files"].items():
        print(f"{name}: {info['rows']} rows")
    found = manifest["leakage"]
    print(f"status: {manifest['status']}; {found['rejected']} rejected, "
          f"{found['to_read']} to read (files in {EXTRA_DIR.relative_to(paths.ROOT)})")
    return 1 if found["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
