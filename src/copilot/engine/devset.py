"""Practice requests for fitting and checking the engine. Not the 35 assignment cases.

    uv run python -m copilot.engine.devset             # check the rows (draft)
    uv run python -m copilot.engine.devset --freeze    # only after a person approved them
    uv run python -m copilot.engine.devset --folder data/runtime_dev2    # the second set
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from copilot import paths
from copilot.config import read_toml
from copilot.datasets import build, extra, heldout, leakage, train
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.domain.errors import DataError
from copilot.domain.parsing import read_json
from copilot.retrieval.language import load_words
from copilot.retrieval.leakage import words
from copilot.writer.facts_check import parse_facts

FOLDER = paths.ROOT / "data" / "runtime_dev"
SOURCE, OUTPUT = "requests.txt", "requests.jsonl"
SECOND = paths.ROOT / "data" / "runtime_dev2"  # for the answering fixes
THIRD = paths.ROOT / "data" / "runtime_dev3"  # for the fixes after the first case run
FOURTH = paths.ROOT / "data" / "runtime_dev4"  # for the output checks
FIFTH = paths.ROOT / "data" / "runtime_dev5"  # to compare a candidate writer
SIXTH = paths.ROOT / "data" / "runtime_dev6"  # for the A9 to A11 fixes
SEVENTH = paths.ROOT / "data" / "runtime_dev7"  # for the abstention fix
PREFIXES = {SECOND: "RU", THIRD: "RV", FOURTH: "RW", FIFTH: "RX", SIXTH: "RY", SEVENTH: "RZ"}
HALVES = ("tune", "check")
STATES = ("answered", "draft", "clarify", "abstain", "refuse", "permission_denied")


def parse(file: Path, prefix: str = "RT") -> list[dict]:
    rows = []
    for header, body in heldout._blocks(file):
        if len(header) != 4:
            raise DataError(f"{file.name}: header needs half, session, state, family: {header}")
        half, session, state, family = header
        values = {key: value for _, key, value in body}
        if "q" not in values or set(values) - {"q", "src", "m"}:
            raise DataError(f"{file.name}: {family} needs q and may have src and m")
        rows.append({"half": half, "session": session, "state": state, "family": family,
                     "question": values["q"], "sources": values.get("src", "").split(),
                     "facts": parse_facts(values["m"]) if "m" in values else [],
                     "language": heldout.language_of(values["q"])})
    for number, row in enumerate(rows, 1):
        row["id"] = f"{prefix}-{number:03d}"
    return rows


def case_texts() -> list[leakage.Text]:
    """The stress prompts and the supplied batch queries, which no later set may echo."""
    cases = read_toml(paths.ROOT / "data" / "cases" / "cases.toml")["case"]
    queries = read_json(paths.STARTER_PACK / "data" / "batch_queries_10.json")
    return [leakage.Text(f"case {c['id']}", c["prompt"]) for c in cases if c.get("prompt")] + \
        [leakage.Text(f"batch {q['request_id']}", q["user_prompt"]) for q in queries]


def known_texts() -> list[leakage.Text]:
    """Every question the models trained or were scored on, and the protected prompts."""
    found = leakage.protected_texts() + case_texts()
    found += [leakage.Text(r["id"], heldout.question_text(r))
              for items in heldout.load_rows().values() for r in items]
    for file in sorted(train.TRAIN_DIR.glob("*_train.jsonl")):
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            found.append(leakage.Text(row["id"], row.get("text") or row["question"]))
    for file in sorted(heldout.HELDOUT_DIR.glob("extra*/*.jsonl")):
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            found.append(leakage.Text(row["id"], row.get("text") or row["question"]))
    return found


def validate(rows: list[dict], sessions: SessionStore) -> list[str]:
    problems = []
    shape = {h: Counter(r["state"] for r in rows if r["half"] == h) for h in HALVES}
    if shape["tune"] != shape["check"]:
        problems.append(f"the halves differ: {dict(shape['tune'])} and {dict(shape['check'])}")
    seen: dict[tuple, str] = {}
    families = Counter(r["family"] for r in rows)
    for row in rows:
        name = row["id"]
        if row["half"] not in HALVES or row["state"] not in STATES:
            problems.append(f"{name}: unknown half or state")
        try:
            sessions.record(row["session"])
        except DataError as exc:
            problems.append(f"{name}: {exc}")
        key = tuple(words(row["question"]))
        if key in seen:
            problems.append(f"{name}: repeats {seen[key]}")
        seen[key] = name
        if families[row["family"]] > 1:
            problems.append(f"{name}: family {row['family']} is used twice")
        if row["state"] in ("answered", "draft") and not (row["sources"] and row["facts"]):
            problems.append(f"{name}: needs expected sources and key facts")
    return sorted(set(problems))


def earlier_requests(folder: Path) -> list[leakage.Text]:
    """The earlier practice sets, which a later set must not repeat."""
    order = [FOLDER, SECOND, THIRD, FOURTH, FIFTH, SIXTH, SEVENTH]
    place = next((n for n, f in enumerate(order) if f.resolve() == folder.resolve()), 0)
    return [leakage.Text(r["id"], r["question"]) for earlier in order[:place]
            for r in map(json.loads,
                         (earlier / OUTPUT).read_text(encoding="utf-8").splitlines())]


def scan(rows: list[dict], earlier: list = ()) -> list[dict]:
    candidates = [leakage.Text(r["id"], r["question"], r["family"], r["half"]) for r in rows]
    known = known_texts() + list(earlier)
    vocabulary = load_words()
    plain = lambda t: build.is_english(t, vocabulary)
    close = [t for t in known if not t.source.startswith("field guide")]
    found = leakage.scan_against(candidates, known)
    found += extra.spelling_matches(candidates, close, plain)
    return [{"rule": f.rule, "row": f.text.source, "question": f.text.text,
             "matches": f.other.source, "other": f.other.text} for f in found]


def run(folder: Path = FOLDER, freeze: bool = False, scanner=scan) -> dict:
    manifest_file = folder / "manifest.json"
    if manifest_file.is_file() and json.loads(
            manifest_file.read_text(encoding="utf-8"))["status"] == "frozen":
        raise DataError("the practice requests are frozen; they cannot be rebuilt")
    prefix = next((p for f, p in PREFIXES.items() if f.resolve() == folder.resolve()), "RT")
    rows = parse(folder / SOURCE, prefix)
    sessions = SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS)
    if problems := validate(rows, sessions):
        raise DataError("invalid rows:\n  " + "\n  ".join(problems))
    earlier = earlier_requests(folder)
    rejected = scanner(rows, earlier) if earlier else scanner(rows)
    review = build.read_review(folder)
    if freeze and (review is None or rejected):
        raise DataError("cannot freeze: needs an approval in review.toml and no leakage")
    target = folder / OUTPUT
    build.write(target, "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                                for r in rows))
    table = ["# Practice requests: please review", "",
             "Check that the expected reply type is right for the session, and that the",
             "sources and key facts are what a good reply uses.", "",
             "| ID | Half | Session | Expected | Request | Sources | Key facts |",
             "|---|---|---|---|---|---|---|"]
    table += [f"| {r['id']} | {r['half']} | {r['session']} | {r['state']} "
              f"| {build.cell(r['question'])} | {build.cell(' '.join(r['sources']))} "
              f"| {build.cell('; '.join(' or '.join(g) for g in r['facts']))} |" for r in rows]
    build.write(folder / "review.md", "\n".join(table) + "\n")
    manifest = {
        "status": "frozen" if freeze else "draft", "author": "drafted by the coding assistant",
        "review": review, "rows": len(rows),
        "files": {OUTPUT: {"sha256": build.digest(target)}},
        "counts": {c: dict(sorted(Counter(r[c] for r in rows).items()))
                   for c in ("half", "state", "language", "session")},
        "leakage": rejected,
    }
    build.write(manifest_file, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    return manifest


def load(folder: Path = FOLDER) -> tuple[list[dict], str]:
    """The approved rows and their hash; refuses a draft or a changed file."""
    file = folder / "manifest.json"
    manifest = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if manifest.get("status") != "frozen":
        raise DataError("the practice requests are not frozen yet; approve and freeze them")
    target = folder / OUTPUT
    found = build.digest(target)
    if found != manifest["files"][OUTPUT]["sha256"]:
        raise DataError("the practice requests differ from their manifest")
    return [json.loads(l) for l in target.read_text(encoding="utf-8").splitlines()], found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    args = parser.parse_args(argv)
    try:
        manifest = run(args.folder, args.freeze)
    except DataError as exc:
        print(exc)
        return 1
    print(f"{manifest['rows']} rows, {manifest['status']}; {manifest['counts']}")
    for item in manifest["leakage"]:
        print("LEAK", item["rule"], item["row"], item["question"], "||", item["matches"],
              item["other"])
    return 1 if manifest["leakage"] else 0


if __name__ == "__main__":
    sys.exit(main())
