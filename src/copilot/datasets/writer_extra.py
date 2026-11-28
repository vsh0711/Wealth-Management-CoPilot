"""Extra writer validation and test rows, and the draft Hindi and Hinglish training rows.

    uv run python -m copilot.datasets.writer_extra              # build and check (draft)
    uv run python -m copilot.datasets.writer_extra --freeze     # only after a person approved them
    uv run python -m copilot.datasets.writer_extra --verify     # frozen files are unchanged

Each split gets `MULTIPLE` times as many questions as its frozen set. Documents and records
stay on their side. Every row, old and new, also gets key facts used for scoring. The
training rows are only checked here; they join the training set in a later, separate step.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.datasets import build, extra, heldout, judge_extra, leakage, train, train_judge
from copilot.datasets import train_writer
from copilot.datasets.validate import computed_value, sources_of, unsupported_numbers
from copilot.domain.dataset import load_dataset
from copilot.domain.errors import DataError, DomainError
from copilot.retrieval.documents import load_corpus
from copilot.retrieval.language import load_words
from copilot.retrieval.leakage import words
from copilot.writer.facts_check import missing_facts, parse_facts

EXTRA_DIR = heldout.HELDOUT_DIR / "extra_writer"
MULTIPLE = 2
SOURCES = {split: f"writer_{split}.txt" for split in heldout.SPLITS}
OUTPUTS = {split: f"writer_{split}_extra.jsonl" for split in heldout.SPLITS}
FACTS_SOURCE = "frozen_facts.txt"
FACTS_OUTPUT = "facts.json"
TRAIN_DRAFT = train.TRAIN_DIR / "source" / "writer_languages.txt"
# Questions per language in each split, the same for every status.
LANGUAGES = {"en": 10, "hl": 6, "hi": 4}


def load_rows(folder: Path = EXTRA_DIR) -> dict[str, list[dict]]:
    corpus, records = load_corpus(), load_dataset()
    found = {}
    for split in heldout.SPLITS:
        file = folder / SOURCES[split]
        key_facts, kept = [], []
        for line in file.read_text(encoding="utf-8").splitlines():
            if line.startswith("m:"):
                key_facts.append(line[2:].strip())
            else:
                kept.append(line)
        blocks = sum(line.startswith("@") for line in kept)
        if blocks != len(key_facts):
            raise DataError(f"{file.name}: every row needs exactly one 'm:' line")
        rows = []
        # The shared parser does not know the "m" key, so it reads the file without it.
        for header, body in heldout._blocks(file):
            body = [item for item in body if item[1] != "m"]
            values = {key: value for _, key, value in body}
            split_name, status, family = header
            references = [] if values["e"] == "-" else values["e"].split()
            rows.append({
                "model": "writer", "split": split_name, "family": family, "status": status,
                "question": values["q"],
                "evidence": [{"source": r, "text": heldout.resolve(r, corpus, records)}
                             for r in references],
                "target": {"answer": values["a"], "assumptions": values.get("s", ""),
                           "calculation": values.get("c", "")},
                "checks": values.get("k", "").split(),
                "language": heldout.language_of(values["q"])})
        for number, (row, line) in enumerate(zip(rows, key_facts), 1):
            row["id"] = f"W-{split}x-{number:03d}"
            row["facts"] = parse_facts(line)
        found[split] = rows
    return found


def existing_rows() -> dict[str, list[dict]]:
    read = lambda path: [json.loads(line)
                         for line in path.read_text(encoding="utf-8").splitlines()]
    return {"val": read(heldout.HELDOUT_DIR / "writer_val.jsonl"),
            "test": read(heldout.HELDOUT_DIR / "writer_test.jsonl"),
            "train": read(train.TRAIN_DIR / "writer_train.jsonl")}


def frozen_facts(folder: Path = EXTRA_DIR) -> dict[str, list[list[str]]]:
    found = {}
    for line in (folder / FACTS_SOURCE).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            row_id, separator, groups = line.partition(" : ")
            if not separator or row_id.strip() in found:
                raise DataError(f"{FACTS_SOURCE}: bad or repeated line: {line}")
            found[row_id.strip()] = parse_facts(groups)
    return found


def sources_by_split(existing: dict) -> dict[str, set[str]]:
    """Documents and records each split may use."""
    documents = judge_extra.documents_by_split()
    return {split: documents[split]
            | {s for row in existing[split] for s in sources_of(row) if s.startswith("record:")}
            for split in heldout.SPLITS}


def _target_text(row: dict) -> str:
    return " ".join(v for v in row["target"].values() if v)


def validate(found: dict, existing: dict, assigned: dict, facts: dict) -> list[str]:
    problems = []
    data = load_dataset()
    statuses = heldout.load_labels()["writer"]["status"]
    asked = {tuple(words(r["question"])): r["id"]
             for rows in existing.values() for r in rows}
    families = {r["family"] for rows in existing.values() for r in rows}
    owners: dict[str, str] = {}
    for split in heldout.SPLITS:
        rows = found[split]
        for status in statuses:
            have = Counter(r["language"] for r in rows if r["status"] == status)
            if dict(have) != LANGUAGES:
                problems.append(f"{split} {status}: languages must be {LANGUAGES}, "
                                f"are {dict(have)}")
        for row in rows:
            name = row["id"]
            if row["split"] != split or row["status"] not in statuses:
                problems.append(f"{name}: wrong split or status")
            for source in sources_of(row):
                if source not in assigned[split]:
                    problems.append(f"{name}: {source} does not belong to {split}")
            if row["family"] in families or owners.setdefault(row["family"], name) != name:
                problems.append(f"{name}: family {row['family']} is already used")
            key = tuple(words(row["question"]))
            if key in asked:
                problems.append(f"{name}: repeats {asked[key]}")
            asked[key] = name
            problems += _row_problems(row, data)
        for row in existing[split]:
            if row["id"] not in facts:
                problems.append(f"{row['id']}: no key facts")
            elif lacking := missing_facts(_target_text(row), facts[row["id"]]):
                problems.append(f"{row['id']}: its own target lacks {lacking}")
    return sorted(set(problems))


def _row_problems(row: dict, data) -> list[str]:
    name, found = row["id"], []
    if missing := unsupported_numbers(row):
        found.append(f"{name}: the evidence lacks {', '.join(missing)}")
    written = f"{row['target']['answer']} {row['target']['calculation']}"
    for check in row["checks"]:
        try:
            if computed_value(check, data) not in written:
                found.append(f"{name}: expected the value of {check} in the target")
        except DomainError as exc:
            found.append(f"{name}: {exc}")
    if row["status"] == "draft" and "DRAFT" not in row["target"]["answer"]:
        found.append(f"{name}: a draft must say it is a draft")
    if row["status"] == "answered" and not row["evidence"]:
        found.append(f"{name}: an answer needs evidence")
    if lacking := missing_facts(_target_text(row), row["facts"]):
        found.append(f"{name}: its own target lacks {lacking}")
    return found


def training_rows(file: Path = TRAIN_DRAFT) -> list[dict]:
    folder = file.parent
    documents = train_judge.parse([*sorted(folder.glob("judge_*.txt")),
                                   folder / "writer_policies.txt"])
    rows = train_writer.written_rows(file, documents)
    for number, row in enumerate(rows, 1):
        row["family"], row["id"] = f"train/wl/{number}", f"W-lang-{number:03d}"
    return rows


def _texts(rows: list[dict]) -> list[leakage.Text]:
    return [leakage.Text(r["id"], r["question"], r["family"], r["split"]) for r in rows]


def scan(found: dict, existing: dict, drafts: list[dict], embedders=None) -> dict:
    """`rejected` must be empty to freeze; `to_read` is for a person."""
    protected = leakage.protected_texts()
    close = [t for t in protected if not t.source.startswith("field guide")]
    vocabulary = load_words()
    plain = lambda t: build.is_english(t, vocabulary)
    old = {name: _texts(rows) for name, rows in existing.items()}
    new = {split: _texts(found[split]) for split in heldout.SPLITS}
    training = _texts(drafts)
    level = None
    if embedders is not None:
        report = json.loads(
            (heldout.HELDOUT_DIR / "leakage_report.json").read_text(encoding="utf-8"))
        level = report["multilingual_calibration"]["threshold"]

    groups = [(new["val"], old["test"] + new["test"] + old["train"] + training, old["val"]),
              (new["test"], old["val"] + new["val"] + old["train"] + training, old["test"]),
              (training, old["val"] + old["test"] + new["val"] + new["test"], old["train"])]
    rejected, to_read = [], []
    for candidates, apart, own in groups:
        rejected += leakage.scan_against(candidates, protected + apart + own)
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
        to_read += leakage.similar_meaning(first, [t for t in own if plain(t)], english)

    describe = lambda f: {"rule": f.rule, "row": f.text.source, "question": f.text.text,
                          "matches": f.other.source, "other": f.other.text, "detail": f.detail}
    return {"questions_checked": sum(map(len, new.values())) + len(training),
            "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
            "meaning_checked": embedders is not None,
            "rejected": [describe(f) for f in rejected],
            "to_read": [describe(f) for f in to_read]}


def check_training(drafts: list[dict], existing: dict) -> list[str]:
    problems = [f"{r['id']}: the evidence lacks {', '.join(missing)}"
                for r in drafts if (missing := unsupported_numbers(r))]
    problems += [f"{r['id']}: a draft must say it is a draft" for r in drafts
                 if r["status"] == "draft" and "DRAFT" not in r["target"]["answer"]]
    # Once the expansion is applied, the drafted rows are themselves in the training set.
    asked = {tuple(words(r["question"])): r["id"] for r in existing["train"]
             if not r["family"].startswith("train/wl/")}
    for row in drafts:
        key = tuple(words(row["question"]))
        if key in asked:
            problems.append(f"{row['id']}: repeats {asked[key]}")
        asked[key] = row["id"]
        if row["language"] == "en":
            problems.append(f"{row['id']}: the question reads as English")
    return problems


def review_table(found: dict, drafts: list[dict], existing: dict, facts: dict) -> str:
    cell = build.cell
    shown = lambda groups: cell("; ".join(" or ".join(g) for g in groups))
    evidence = lambda r: cell(" ".join(e["source"] for e in r["evidence"]) or "none")
    lines = ["# Extra writer rows: please review", "",
             "Check that each answer is true to its evidence, that the response type is right,",
             "and that the key facts are what a good answer must say.", ""]
    for split in heldout.SPLITS:
        lines += [f"## New {split} questions: {len(found[split])}", "",
                  "| ID | Lang | Type | Question | Evidence | Target answer | Key facts |",
                  "|---|---|---|---|---|---|---|"]
        lines += [f"| {r['id']} | {r['language']} | {r['status']} | {cell(r['question'])} "
                  f"| {evidence(r)} | {cell(_target_text(r))} | {shown(r['facts'])} |"
                  for r in found[split]]
        lines.append("")
    lines += [f"## New training rows (not yet used): {len(drafts)}", "",
              "| ID | Lang | Type | Question | Evidence text | Target answer |",
              "|---|---|---|---|---|---|"]
    lines += [f"| {r['id']} | {r['language']} | {r['status']} | {cell(r['question'])} "
              f"| {cell(' // '.join(e['text'] for e in r['evidence']) or 'none')} "
              f"| {cell(_target_text(r))} |" for r in drafts]
    lines += ["", "## Key facts added to the 100 earlier rows", "",
              "| ID | Question | Key facts |", "|---|---|---|"]
    lines += [f"| {r['id']} | {cell(r['question'])} | {shown(facts[r['id']])} |"
              for split in heldout.SPLITS for r in existing[split]]
    return "\n".join(lines) + "\n"


def run(folder: Path = EXTRA_DIR, embedders=None, freeze: bool = False) -> dict:
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file():
        if json.loads(manifest_file.read_text(encoding="utf-8"))["status"] == "frozen":
            raise DataError("the extra writer rows are frozen; they cannot be rebuilt")
    found, existing, facts = load_rows(folder), existing_rows(), frozen_facts(folder)
    drafts = training_rows()
    problems = validate(found, existing, sources_by_split(existing), facts)
    problems += check_training(drafts, existing)
    if problems:
        raise DataError("invalid rows:\n  " + "\n  ".join(problems))
    report = scan(found, existing, drafts, embedders)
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
                         for c in ("status", "language")}
    target = folder / FACTS_OUTPUT
    build.write(target, json.dumps(facts, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    files[target.name] = {"rows": len(facts), "sha256": build.digest(target)}
    build.write(folder / "leakage_report.json",
                json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    build.write(folder / "review.md", review_table(found, drafts, existing, facts))
    manifest = {
        "status": "frozen" if freeze else "draft",
        "author": "drafted by the coding assistant",
        "review": review,
        "files": files,
        "sources": {name: build.digest(folder / name)
                    for name in (*SOURCES.values(), FACTS_SOURCE)},
        "counts": counts,
        "training_draft": {"rows": len(drafts), "sha256": build.digest(TRAIN_DRAFT),
                           "language": dict(sorted(Counter(r["language"] for r in drafts).items())),
                           "status": dict(sorted(Counter(r["status"] for r in drafts).items()))},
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
    print(f"training draft: {manifest['training_draft']}")
    found = manifest["leakage"]
    print(f"status: {manifest['status']}; {found['rejected']} rejected, "
          f"{found['to_read']} to read (files in {EXTRA_DIR.relative_to(paths.ROOT)})")
    return 1 if found["rejected"] else 0


if __name__ == "__main__":
    sys.exit(main())
