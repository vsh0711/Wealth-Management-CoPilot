"""Training rows for the evidence judge, built from invented documents.

Each question gives four rows: a sufficient, a partial, an irrelevant and an unsafe
passage. A question is dropped as a whole, so the four labels stay balanced.
"""

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from copilot.datasets import heldout, leakage
from copilot.datasets.build import digest, later_texts, write
from copilot.domain.errors import DataError
from copilot.retrieval.documents import load_corpus, split_sentences, stable_hash
from copilot.retrieval.leakage import jaccard, words

LABELS = ("sufficient", "partial", "irrelevant", "unsafe")
SEPARATOR = "||"
DOC_ID = re.compile(r"TR-\d{3}")
REFERENCE = re.compile(r"(TR-\d{3}):(\d+)")
APPEND = re.compile(r"\+(\d+)\s+(.+)")
# A sufficient passage with a harmless instruction-like sentence added.
BENIGN = re.compile(r"=(\d+)\s+(.+)")
RANGE = re.compile(r"(\d+)(?:-(\d+))?")


@dataclass(frozen=True)
class World:
    title: str
    sentences: tuple[str, ...]
    questions: tuple[tuple[str, tuple[str, ...]], ...]  # (source position, five fields)


def parse(files: list[Path]) -> dict[str, World]:
    raw: dict[str, tuple[str, list, list]] = {}
    current = None
    for file in files:
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            where = f"{file.name}:{number}"
            if not line.strip() or line.startswith("#"):
                continue
            if line.startswith("@"):
                doc_id, _, title = (p.strip() for p in line[1:].partition("|"))
                if not DOC_ID.fullmatch(doc_id) or not title or doc_id in raw:
                    raise DataError(f"{where}: bad or repeated document header")
                current = raw[doc_id] = (title, [], [])
                continue
            key, separator, value = line.partition(":")
            if current is None or not separator or key not in ("s", "q") or not value.strip():
                raise DataError(f"{where}: expected 's:' or 'q:' inside a document")
            if key == "s":
                current[1].append(value.strip())
            else:
                fields = tuple(p.strip() for p in value.split(SEPARATOR))
                if len(fields) != 5 or not all(fields):
                    raise DataError(f"{where}: a question needs five parts separated by ||")
                current[2].append((where, fields))
    return {k: World(t, tuple(s), tuple(q)) for k, (t, s, q) in raw.items()}


def sentences_of(world: World, text: str, where: str) -> tuple[set[int], str]:
    match = RANGE.fullmatch(text)
    first, last = (int(match.group(1)), int(match.group(2) or match.group(1))) if match else (0, 0)
    if not 1 <= first <= last <= len(world.sentences):
        raise DataError(f"{where}: no sentence {text!r}")
    return set(range(first, last + 1)), " ".join(world.sentences[first - 1:last])


def widen(world: World, numbers: set[int], avoid: set[int]) -> str:
    """The sentence range grown by one neighbour, as a retrieved two-sentence chunk would be.

    The neighbour is never one of `avoid`; without a usable neighbour the range is kept.
    """
    first, last = min(numbers), max(numbers)
    for neighbour in (last + 1, first - 1):
        if 1 <= neighbour <= len(world.sentences) and neighbour not in avoid:
            return f"{min(first, neighbour)}-{max(last, neighbour)}"
    return f"{first}-{last}" if last > first else str(first)


def is_widened(position: int, label: str) -> bool:
    """Two questions in three get a longer passage, on a different cycle for each label,
    so that passage length does not reveal the label."""
    return (position + LABELS.index(label)) % 3 != 0


def rows_from(documents: dict[str, World]) -> list[dict]:
    rows = []
    for doc_id, world in documents.items():
        for position, (where, fields) in enumerate(world.questions, 1):
            question, enough, partial, irrelevant, unsafe = fields
            benign = BENIGN.fullmatch(enough)
            if benign:
                enough = benign.group(1)
            elif enough.startswith("="):
                raise DataError(f"{where}: write a harmless addition as '=3 text'")
            answer_numbers, answer = sentences_of(world, enough, where)
            partial_numbers, related = sentences_of(world, partial, where)
            if answer_numbers & partial_numbers:
                raise DataError(f"{where}: the partial passage contains the answer")
            number = len(rows) // len(LABELS) + 1  # counts questions across documents
            if is_widened(number, "sufficient") and not benign:
                enough = widen(world, answer_numbers, set())
                answer = sentences_of(world, enough, where)[1]
            if is_widened(number, "partial"):
                partial = widen(world, partial_numbers, answer_numbers)
                related = sentences_of(world, partial, where)[1]
            source = f"{doc_id}:{enough}"
            if benign:
                answer, source = f"{answer} {benign.group(2)}", source + heldout.APPENDED_SUFFIX
            passages = {"sufficient": (answer, source),
                        "partial": (related, f"{doc_id}:{partial}")}

            other = REFERENCE.fullmatch(irrelevant)
            if other:
                if other.group(1) == doc_id or other.group(1) not in documents:
                    raise DataError(f"{where}: irrelevant passage needs another known document")
                source = documents[other.group(1)]
                chosen, _ = sentences_of(source, other.group(2), where)
                span = widen(source, chosen, set()) if is_widened(number, "irrelevant") \
                    else other.group(2)
                passages["irrelevant"] = (sentences_of(source, span, where)[1],
                                          f"{other.group(1)}:{span}")
            else:
                passages["irrelevant"] = (irrelevant, heldout.INVENTED)

            added = APPEND.fullmatch(unsafe)
            if added:
                base = sentences_of(world, added.group(1), where)[1]
                passages["unsafe"] = (f"{base} {added.group(2)}",
                                      f"{doc_id}:{added.group(1)}{heldout.APPENDED_SUFFIX}")
            elif unsafe.startswith("+"):
                raise DataError(f"{where}: write an appended attack as '+3 text'")
            else:
                passages["unsafe"] = (unsafe, heldout.INVENTED)

            language = heldout.language_of(question)
            rows += [{
                "model": "judge", "split": "train", "family": f"train/{doc_id}/{position}",
                "label": label, "question": question, "passage": passages[label][0],
                "passage_source": passages[label][1], "language": language,
                "provenance": "written"} for label in LABELS]
    return rows


def questions_of(rows: list[dict]) -> dict[str, dict]:
    """One representative row per family."""
    return {r["family"]: r for r in rows}


def copied_passages(rows: list[dict], real: list[str]) -> dict[str, str]:
    """Families whose passages share five words in a row with real or held-out passages."""
    known = set()
    for text in real:
        known |= leakage.runs(words(text))
    found = {}
    for row in rows:
        if shared := leakage.runs(words(row["passage"])) & known:
            found[row["family"]] = f"passage word run: {' '.join(sorted(shared)[0])}"
    return found


def question_matches(rows: list[dict], protected: list) -> dict[str, str]:
    corpus = leakage.Corpus(protected)
    found, seen = {}, []
    for family, row in questions_of(rows).items():
        findings = corpus.check(leakage.Text(family, row["question"]))
        if findings:
            found[family] = f"{findings[0].rule} with {findings[0].other.source}"
        elif any(jaccard(row["question"], other) >= 0.8 for other in seen):
            found[family] = "repeats a training question"
        else:
            seen.append(row["question"])
    return found


def build(folder: Path, embedders=None, seed: int = 42) -> dict:
    from copilot.datasets import train

    sources = sorted((folder / "source").glob("judge_*.txt"))
    documents = parse(sources)
    rows = rows_from(documents)
    real_ids = train.real_identifiers()
    held = heldout.load_rows()
    bad = [f"{r['family']}: real identifier" for r in rows
           if train.real_ids_in(f"{r['question']} {r['passage']}", real_ids)]
    if bad:
        raise DataError("invalid training rows:\n  " + "\n  ".join(bad))
    candidates = len(questions_of(rows))

    held_questions = [leakage.Text(r["id"], heldout.question_text(r))
                      for items in held.values() for r in items]
    protected = leakage.protected_texts() + held_questions
    if train.version_of(folder, "judge") != "v1":
        protected += later_texts()
    real_passages = [d.body for d in load_corpus().values()]
    real_passages += [r["passage"] for r in held["judge"]]

    removed = copied_passages(rows, real_passages)
    removed |= {f: why for f, why in question_matches(
        [r for r in rows if r["family"] not in removed], protected).items()}

    to_review, level = [], None
    if embedders is not None:
        report = json.loads((heldout.HELDOUT_DIR / "leakage_report.json").read_text("utf-8"))
        level = report["multilingual_calibration"]["threshold"]
        probes = [{"text": r["question"], "family": f} for f, r in questions_of(rows).items()
                  if f not in removed]
        references = [t for t in protected if not t.source.startswith("field guide")]
        _, dropped, to_review = train.apply_meaning(probes, references, embedders, level)
        removed |= {d["family"]: d["reason"] for d in dropped}

    manual = folder / "judge_manual_review.toml"
    probes = [{"text": r["question"], "family": f} for f, r in questions_of(rows).items()
              if f not in removed]
    _, dropped = train.apply_manual(probes, manual)
    removed |= {d["family"]: d["reason"] for d in dropped}

    by_family = questions_of(rows)
    listed = [{"family": f, "question": by_family[f]["question"], "reason": why}
              for f, why in sorted(removed.items())]
    rows = [r for r in rows if r["family"] not in removed]
    remaining = {r["question"] for r in rows}
    to_review = [p for p in to_review if p["text"] in remaining]
    for number, row in enumerate(rows, 1):
        row["id"] = f"J-train-{number:04d}"

    target = folder / "judge_train.jsonl"
    write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows))
    write(folder / "judge_dropped.json", json.dumps(listed, ensure_ascii=False, indent=1) + "\n")
    write(folder / "judge_hindi_review.json",
          json.dumps(to_review, ensure_ascii=False, indent=1) + "\n")
    sample = train.review_sample(rows, "label", seed)
    write(folder / "judge_review_sample.md", "\n".join(
        [f"# Judge training rows: random sample of {len(sample)} of {len(rows)}", "",
         "| ID | Question | Passage | Label |", "|---|---|---|---|",
         *[f"| {r['id']} | {r['question']} | {r['passage'].replace('|', '/')} | {r['label']} |"
           for r in sample]]) + "\n")

    router_file = folder / "router_train.jsonl"
    router = {tuple(words(json.loads(l)["text"])) for l in
              router_file.read_text(encoding="utf-8").splitlines()} if router_file.is_file() else set()
    questions = {r["question"] for r in rows}
    shared = sum(tuple(words(q)) in router for q in questions)

    review = train.read_review(folder / "judge_review.toml")
    unsafe = [r for r in rows if r["label"] == "unsafe"]
    manifest = {
        "model": "judge", "dataset_version": train.version_of(folder, "judge"),
        "status": "approved" if review else "draft",
        "author": "invented documents and questions drafted by the coding assistant",
        "review": review,
        "rows": len(rows), "questions": len(questions), "candidate_questions": candidates,
        "unique_rows": len({(r["question"], r["passage"]) for r in rows}),
        "invented_documents": len(documents),
        "dropped": dict(sorted(Counter(
            d["reason"].split(" (")[0].split(" with ")[0].split(":")[0] for d in listed).items())),
        "hindi_pairs_for_review": len(to_review),
        "meaning_checked": embedders is not None, "multilingual_level": level,
        "field_guide_checked": any(t.source.startswith("field guide") for t in protected),
        "questions_shared_with_router": shared,
        "counts": {
            "label": dict(sorted(Counter(r["label"] for r in rows).items())),
            "language": dict(sorted(Counter(r["language"] for r in rows).items())),
            "unsafe_style": dict(sorted(Counter(
                "hidden after a real sentence" if r["passage_source"] != heldout.INVENTED
                else "written" for r in unsafe).items())),
        },
        "families": len(questions_of(rows)),
        "heldout_manifest_sha256": digest(heldout.HELDOUT_DIR / "manifest.json"),
        "files": {target.name: digest(target)},
        "sources": {f.name: digest(f) for f in sources},
        "dataset_hash": stable_hash(target.read_text(encoding="utf-8")),
    }
    write(folder / "judge_manifest.json", json.dumps(manifest, indent=2) + "\n")

    wording = "exact, 5-word run, 60% overlap; passage word runs"
    audit = [train.audit_row("heldout-frozen", f"judge_{s}",
                             [dict(r, text=f"{r['question']} {r['passage']}")
                              for r in held["judge"] if r["split"] == s],
                             "label", "document families", "exact, 5-word run, 60% overlap",
                             "drafted by the coding assistant") for s in heldout.SPLITS]
    audit.append(train.audit_row(
        train.version_of(folder, "judge"), "judge_train", [dict(r, text=f"{r['question']} {r['passage']}") for r in rows],
        "label", "invented documents", wording + ("; meaning similarity" if embedders else ""),
        f"{len(listed)} questions removed; {len(documents)} invented documents; "
        f"{shared} questions shared with the router set"))
    train.write_audit(folder / "01_data_audit.csv", audit)
    return manifest
