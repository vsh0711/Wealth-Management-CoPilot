"""Build and check the training sets.

    uv run python -m copilot.datasets.train --model router            # or judge, writer
    uv run python -m copilot.datasets.train --model router --verify   # files are unchanged

A training row is dropped, and listed with the reason, when it repeats another training
row, matches a protected text or a validation or test row by wording, is close in meaning
to one (English), or is named in manual_review.toml. Hindi and Hinglish rows that look
close in meaning are listed for a person to read.
"""

import argparse
import csv
import json
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.datasets import heldout, leakage
from copilot.datasets.build import digest, is_english, later_texts, write
from copilot.domain.errors import DataError
from copilot.retrieval.documents import stable_hash
from copilot.retrieval.language import load_words
from copilot.retrieval.leakage import jaccard, words
from copilot.retrieval.lookup import IDENTIFIER

TRAIN_DIR = paths.ROOT / "data" / "train"
FAMILIES_FILE = paths.ROOT / "data" / "train_families.toml"
SEED_FILE = paths.STARTER_PACK / "data" / "unlabelled_seed_utterances.csv"
SEED_PATTERNS = tuple(re.compile(p) for p in (
    r"^Please explain (.+)\.$", r"^Can you check (.+)\?$", r"^What happens with (.+)\?$",
    r"^Give a concise answer about (.+)\.$"))
# Two training rows sharing this share of their words count as one.
NEAR_DUPLICATE = 0.8
REVIEW_SHARE = 0.1
# Hindi and Hinglish spelling varies, so they are also compared by 4-character pieces.
CHARACTER_GRAM = 4
CHARACTER_OVERLAP = 0.5


def real_identifiers(root: Path = paths.STARTER_PACK) -> frozenset[str]:
    """Every record, product or document identifier in the supplied material."""
    found = set()
    for file in (*(root / "data").glob("*.json"), *(root / "corpus").glob("*.md")):
        found.update(m.upper() for m in IDENTIFIER.findall(file.read_text(encoding="utf-8")))
    # An error code is vocabulary, not a record.
    return frozenset(i for i in found if not i.startswith("ERR-"))


def real_ids_in(text: str, real: frozenset[str]) -> list[str]:
    return sorted({m.upper() for m in IDENTIFIER.findall(text)} & real)


def seed_rows(labels_file: Path, seed_file: Path = SEED_FILE) -> list[dict]:
    """The supplied prompts, labelled by topic, with real record IDs replaced."""
    config = read_toml(labels_file)
    topics, replacements = config["topics"], config["replace"]
    rewrites = dict(config.get("rewrites", {}))
    rows = []
    with open(seed_file, newline="", encoding="utf-8-sig") as handle:
        for record in csv.DictReader(handle):
            utterance = record["utterance"]
            match = next((m for p in SEED_PATTERNS if (m := p.match(utterance))), None)
            if match is None or match.group(1) not in topics:
                raise DataError(f"{record['seed_id']}: no label for {utterance!r}")
            intent, data_need, risk = topics[match.group(1)]
            text, language = utterance, "en"
            for old, new in replacements.items():
                text = text.replace(old, new)
            provenance = "seed, identifier replaced" if text != utterance else "seed"
            if record["seed_id"] in rewrites:
                language, text = rewrites.pop(record["seed_id"])
                provenance = "seed, rewritten"
            rows.append({
                "model": "router", "split": "train", "family": f"seed/{match.group(1)}",
                "language": language, "intent": intent, "data_need": data_need, "risk": risk,
                "text": text, "source": record["seed_id"], "provenance": provenance})
    if rewrites:
        raise DataError(f"rewrites name prompts that do not exist: {sorted(rewrites)}")
    return rows


def version_of(folder: Path, model: str) -> str:
    """"v2" once the expansion file for this model is part of the sources."""
    return "v2" if (folder / "source" / f"{model}_v2.txt").is_file() else "v1"


def router_rows(folder: Path = TRAIN_DIR / "source", seeds: bool = True) -> list[dict]:
    rows = []
    for file in sorted(folder.glob("router_*.txt")):
        for row in heldout.parse_router(file):
            rows.append({**row, "source": file.name, "provenance": "written"})
    if seeds:
        rows += seed_rows(folder / "seeds.toml")
    return rows


def check_labels(rows: list[dict], labels: dict, families: dict, held: list[dict],
                 real: frozenset[str]) -> list[str]:
    """Problems that mean the source is wrong and must be fixed, not dropped."""
    problems = []
    reserved = {f for names in families.values() for f in names}
    held_families = {r["family"] for r in held}
    for row in rows:
        where = f"{row['source']} {row['text']!r}"
        for name in ("intent", "data_need", "risk", "language"):
            if row[name] not in labels["router"][name]:
                problems.append(f"{where}: unknown {name} {row[name]!r}")
        if row["split"] != "train":
            problems.append(f"{where}: split must be train")
        if row["provenance"] == "written":
            if row["family"] not in reserved:
                problems.append(f"{where}: family {row['family']} is not reserved for training")
            elif not row["family"].startswith(_prefix(row["family"], families, row["intent"])):
                problems.append(f"{where}: family {row['family']} belongs to another intent")
        if row["family"] in held_families:
            problems.append(f"{where}: family is used in validation or test")
        if found := real_ids_in(row["text"], real):
            problems.append(f"{where}: real identifier {', '.join(found)}")
        if (row["language"] == "hi") != bool(re.search(r"[ऀ-ॿ]", row["text"])):
            problems.append(f"{where}: language does not match the script")
    return problems


def _prefix(family: str, families: dict, intent: str) -> str:
    """The family itself when it is reserved for this intent, else an impossible prefix."""
    return family if family in families.get(intent, ()) else "\0"


def is_original(row: dict) -> bool:
    """A supplied prompt still in its original sentence pattern."""
    return row["provenance"] in ("seed", "seed, identifier replaced")


def drop_repeats(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    kept, dropped, seen = [], [], []
    for row in rows:
        tokens = tuple(words(row["text"]))
        # Supplied prompts differ only in their opening words by design; compare exactly.
        match = next((other for other_tokens, other in seen if tokens == other_tokens or (
            not (is_original(row) and is_original(other))
            and jaccard(row["text"], other["text"]) >= NEAR_DUPLICATE)), None)
        if match is None:
            seen.append((tokens, row))
            kept.append(row)
        else:
            dropped.append({**row, "reason": "repeats a training row", "other": match["text"]})
    return kept, dropped


def drop_wording_matches(rows: list[dict], protected: list) -> tuple[list[dict], list[dict]]:
    corpus = leakage.Corpus(protected)
    kept, dropped = [], []
    for row in rows:
        findings = corpus.check(leakage.Text("train", row["text"]))
        if findings:
            first = findings[0]
            dropped.append({**row, "reason": f"{first.rule} with {first.other.source}",
                            "other": first.other.text})
        else:
            kept.append(row)
    return kept, dropped


def character_grams(text: str) -> set[str]:
    joined = " ".join(words(text))
    return {joined[i:i + CHARACTER_GRAM] for i in range(len(joined) - CHARACTER_GRAM + 1)}


def drop_spelling_matches(rows: list[dict], references: list) -> tuple[list[dict], list[dict]]:
    """Drop non-English rows that closely resemble a reference letter for letter."""
    prepared = [(r, grams) for r in references if (grams := character_grams(r.text))]
    kept, dropped = [], []
    for row in rows:
        own = character_grams(row["text"]) if row["language"] != "en" else set()
        best, match = 0.0, None
        for reference, grams in prepared if own else ():
            score = len(own & grams) / len(own | grams)
            if score > best:
                best, match = score, reference
        if best >= CHARACTER_OVERLAP:
            dropped.append({**row, "reason": f"similar spelling ({best:.2f}) to {match.source}",
                            "other": match.text})
        else:
            kept.append(row)
    return kept, dropped


def meaning_matches(rows: list[dict], references: list, embedder, threshold: float) -> dict:
    """{row position: (score, reference)} for rows at or above the threshold."""
    if not rows or not references:
        return {}
    a = embedder.encode([r["text"] for r in rows], "query")
    b = embedder.encode([r.text for r in references], "query")
    scores = a @ b.T
    found = {}
    for i in range(len(rows)):
        j = int(scores[i].argmax())
        if float(scores[i][j]) >= threshold:
            found[i] = (round(float(scores[i][j]), 3), references[j])
    return found


def apply_meaning(rows: list[dict], references: list, embedders,
                  multilingual_level: float) -> tuple[list[dict], list[dict], list[dict]]:
    """English matches are dropped; Hindi and Hinglish matches are listed for review."""
    english, multilingual = embedders
    vocabulary = load_words()
    plain = lambda text: is_english(leakage.Text("", text), vocabulary)
    first = [r for r in rows if plain(r["text"])]
    rest = [r for r in rows if not plain(r["text"])]

    close = meaning_matches(first, [x for x in references if plain(x.text)], english,
                            leakage.SIMILARITY_FLAG)
    dropped = [{**first[i], "reason": f"close in meaning ({score}) to {other.source}",
                "other": other.text} for i, (score, other) in close.items()]
    removed = {id(first[i]) for i in close}
    review = [{"text": rest[i]["text"], "score": score, "matches": other.source,
               "other": other.text}
              for i, (score, other) in meaning_matches(
                  rest, references, multilingual, multilingual_level).items()]
    review.sort(key=lambda r: -r["score"])
    return [r for r in rows if id(r) not in removed], dropped, review


def apply_manual(rows: list[dict], file: Path) -> tuple[list[dict], list[dict]]:
    decisions = {d["text"]: d["reason"] for d in read_toml(file).get("drop", [])} \
        if file.is_file() else {}
    unknown = set(decisions) - {r["text"] for r in rows}
    if unknown:
        raise DataError(f"manual_review.toml names rows that do not exist: {sorted(unknown)}")
    return ([r for r in rows if r["text"] not in decisions],
            [{**r, "reason": f"removed by hand: {decisions[r['text']]}", "other": ""}
             for r in rows if r["text"] in decisions])


def review_sample(rows: list[dict], column: str, seed: int) -> list[dict]:
    """About a tenth of the rows, drawn from every label."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row[column], []).append(row)
    generator, chosen = random.Random(seed), []
    for label in sorted(groups):
        count = max(1, math.ceil(len(groups[label]) * REVIEW_SHARE))
        chosen += generator.sample(groups[label], count)
    return sorted(chosen, key=lambda r: r["id"])


def read_review(file: Path) -> dict | None:
    if not file.is_file():
        return None
    return {k: str(v) for k, v in read_toml(file).items()}


def build_router(folder: Path = TRAIN_DIR, embedders=None, seed: int = 42) -> dict:
    labels = heldout.load_labels()
    held = heldout.load_rows()
    rows = router_rows(folder / "source")
    problems = check_labels(rows, labels, read_toml(FAMILIES_FILE)["router"], held["router"],
                            real_identifiers())
    if problems:
        raise DataError("invalid training rows:\n  " + "\n  ".join(problems))
    total = len(rows)

    held_texts = [leakage.Text(r["id"], heldout.question_text(r))
                  for items in held.values() for r in items]
    protected = leakage.protected_texts() + held_texts
    if version_of(folder, "router") != "v1":
        protected += later_texts()
    # Supplied prompts come first so that written rows yield to them.
    rows.sort(key=lambda r: not r["provenance"].startswith("seed"))
    rows, dropped = drop_repeats(rows)
    rows, more = drop_wording_matches(rows, protected)
    dropped += more
    rows, more = drop_spelling_matches(
        rows, [t for t in protected if not t.source.startswith("field guide")])
    dropped += more

    to_review, level = [], None
    if embedders is not None:
        report = json.loads((heldout.HELDOUT_DIR / "leakage_report.json").read_text("utf-8"))
        level = report["multilingual_calibration"]["threshold"]
        references = [t for t in protected if not t.source.startswith("field guide")]
        rows, more, to_review = apply_meaning(rows, references, embedders, level)
        dropped += more
    rows, more = apply_manual(rows, folder / "manual_review.toml")
    dropped += more
    remaining = {r["text"] for r in rows}
    to_review = [pair for pair in to_review if pair["text"] in remaining]

    for number, row in enumerate(rows, 1):
        row["id"] = f"R-train-{number:04d}"
    target = folder / "router_train.jsonl"
    write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))
    write(folder / "router_dropped.json", json.dumps(
        [{k: d[k] for k in ("text", "family", "reason", "other")} for d in dropped],
        ensure_ascii=False, indent=1) + "\n")
    write(folder / "router_hindi_review.json",
          json.dumps(to_review, ensure_ascii=False, indent=1) + "\n")

    sample = review_sample(rows, "intent", seed)
    write(folder / "router_review_sample.md", "\n".join(
        [f"# Router training rows: random sample of {len(sample)} of {len(rows)}", "",
         "| ID | Utterance | Intent | Data | Risk | Lang |", "|---|---|---|---|---|---|",
         *[f"| {r['id']} | {r['text'].replace('|', '/')} | {r['intent']} | {r['data_need']} "
           f"| {r['risk']} | {r['language']} |" for r in sample]]) + "\n")

    reasons = Counter(d["reason"].split(" (")[0].split(" with ")[0] for d in dropped)
    review = read_review(folder / "router_review.toml")
    manifest = {
        "model": "router", "dataset_version": version_of(folder, "router"),
        "status": "approved" if review else "draft",
        "author": "supplied seed prompts labelled, and new rows written, by the coding assistant",
        "review": review,
        "rows": len(rows), "candidates": total,
        "unique_texts": len({tuple(words(r["text"])) for r in rows}),
        "dropped": dict(sorted(reasons.items())),
        "hindi_pairs_for_review": len(to_review),
        "meaning_checked": embedders is not None, "multilingual_level": level,
        "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
        "counts": {c: dict(sorted(Counter(r[c] for r in rows).items()))
                   for c in ("intent", "data_need", "risk", "language", "provenance")},
        "families": len({r["family"] for r in rows}),
        "heldout_manifest_sha256": digest(heldout.HELDOUT_DIR / "manifest.json"),
        "files": {target.name: digest(target)},
        "sources": {f.name: digest(f) for f in sorted((folder / "source").glob("router_*.txt"))}
        | {"seeds.toml": digest(folder / "source" / "seeds.toml")},
        "dataset_hash": stable_hash(target.read_text(encoding="utf-8")),
    }
    write(folder / "router_manifest.json", json.dumps(manifest, indent=2) + "\n")
    write_audit(folder / "01_data_audit.csv",
                router_audit(rows, held["router"], manifest))
    return manifest


AUDIT_COLUMNS = ("dataset_version", "source_id", "sample_count", "unique_count",
                 "duplicate_pct", "label_count", "split_strategy", "leakage_tests", "notes")


def distribution_gap(first: list[dict], second: list[dict], column: str) -> float:
    """Total variation distance between two label distributions: 0 same, 1 disjoint."""
    a, b = Counter(r[column] for r in first), Counter(r[column] for r in second)
    return round(sum(abs(a[k] / len(first) - b[k] / len(second)) for k in a | b) / 2, 3)


def audit_row(version: str, source: str, rows: list[dict], label: str, strategy: str,
              tests: str, notes: str) -> dict:
    unique = len({tuple(words(r["text"])) for r in rows})
    return dict(zip(AUDIT_COLUMNS, (
        version, source, len(rows), unique, round(100 * (1 - unique / len(rows)), 2),
        len({r[label] for r in rows}), strategy, tests, notes)))


def router_audit(train_rows: list[dict], held: list[dict], manifest: dict) -> list[dict]:
    wording = "exact, 5-word run, 60% overlap"
    dropped = sum(manifest["dropped"].values())
    out = []
    for split in heldout.SPLITS:
        part = [r for r in held if r["split"] == split]
        out.append(audit_row("heldout-frozen", f"router_{split}", part, "intent",
                             "scenario families", wording, "drafted by the coding assistant"))
    test = [r for r in held if r["split"] == "test"]
    counts = manifest["counts"]
    written = counts["provenance"].get("written", 0)
    notes = (f"{dropped} candidates removed; intent counts {min(counts['intent'].values())}-"
             f"{max(counts['intent'].values())}; gap from test: intent "
             f"{distribution_gap(train_rows, test, 'intent')}, language "
             f"{distribution_gap(train_rows, test, 'language')}, risk "
             f"{distribution_gap(train_rows, test, 'risk')}; "
             f"{written} written, {counts['provenance'].get('seed, rewritten', 0)} seeds "
             f"rewritten, {len(train_rows) - written - counts['provenance'].get('seed, rewritten', 0)} "
             "seeds unchanged or with replaced IDs")
    tests = wording + ("; meaning similarity" if manifest["meaning_checked"] else "")
    out.append(audit_row("v1", "router_train", train_rows, "intent", "scenario families",
                         tests, notes))
    return out


def write_audit(path: Path, rows: list[dict]) -> None:
    """Replace this model's rows in the audit table and keep the others."""
    kept = []
    if path.is_file():
        with open(path, newline="", encoding="utf-8") as handle:
            sources = {r["source_id"] for r in rows}
            kept = [r for r in csv.DictReader(handle) if r["source_id"] not in sources]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=AUDIT_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(kept + rows, key=lambda r: r["source_id"]))


def verify(model: str, folder: Path = TRAIN_DIR) -> list[str]:
    manifest = json.loads((folder / f"{model}_manifest.json").read_text(encoding="utf-8"))
    changed = [n for n, v in manifest["files"].items()
               if not (folder / n).is_file() or digest(folder / n) != v]
    changed += [n for n, v in manifest["sources"].items()
                if not (folder / "source" / n).is_file() or digest(folder / "source" / n) != v]
    if digest(heldout.HELDOUT_DIR / "manifest.json") != manifest["heldout_manifest_sha256"]:
        changed.append("held-out sets changed since this training set was checked")
    return changed


def build_judge(folder: Path = TRAIN_DIR, embedders=None, seed: int = 42) -> dict:
    from copilot.datasets import train_judge

    return train_judge.build(folder, embedders, seed)


def build_writer(folder: Path = TRAIN_DIR, embedders=None, seed: int = 42) -> dict:
    from copilot.datasets import train_writer

    return train_writer.build(folder, embedders, seed)


BUILDERS = {"router": build_router, "judge": build_judge, "writer": build_writer}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True, choices=BUILDERS)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-meaning", action="store_true", help="skip the similarity checks")
    args = parser.parse_args(argv)
    if args.verify:
        changed = verify(args.model)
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
        manifest = BUILDERS[args.model](embedders=embedders, seed=load_settings().seed)
    except DataError as exc:
        print(exc)
        return 1
    print(f"{args.model}: {manifest['rows']} rows ({manifest['status']})")
    print(f"dropped: {manifest['dropped']}")
    print(f"Hindi or Hinglish pairs to read: {manifest['hindi_pairs_for_review']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
