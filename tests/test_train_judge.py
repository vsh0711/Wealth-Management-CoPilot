"""The judge training set built from invented documents."""

import json
import re
import statistics
from collections import Counter

import pytest

from copilot.datasets import heldout, leakage, train, train_judge as judge
from copilot.domain.errors import DataError
from copilot.retrieval.documents import load_corpus
from copilot.retrieval.leakage import words

FOLDER = train.TRAIN_DIR
ROWS = [json.loads(l) for l in
        (FOLDER / "judge_train.jsonl").read_text(encoding="utf-8").splitlines()]
MANIFEST = json.loads((FOLDER / "judge_manifest.json").read_text(encoding="utf-8"))
WORLD = judge.parse(sorted((FOLDER / "source").glob("judge_*.txt")))
HELD = heldout.load_rows()
REAL = train.real_identifiers()


def test_size_and_exact_balance():
    assert len(ROWS) >= 850 and MANIFEST["rows"] == len(ROWS) == MANIFEST["unique_rows"]
    assert len(set(Counter(r["label"] for r in ROWS).values())) == 1
    families = Counter(r["family"] for r in ROWS)
    assert set(families.values()) == {4}
    assert all(len({r["label"] for r in ROWS if r["family"] == f}) == 4 for f in list(families)[:20])


def test_invented_world_is_separate_from_the_real_one():
    assert len(WORLD) >= 42 and not set(WORLD) & set(load_corpus())
    assert not [r["id"] for r in ROWS if train.real_ids_in(f"{r['question']} {r['passage']}", REAL)]
    known = set()
    for document in load_corpus().values():
        known |= leakage.runs(words(document.body))
    for r in HELD["judge"]:
        known |= leakage.runs(words(r["passage"]))
    assert not [r["id"] for r in ROWS if leakage.runs(words(r["passage"])) & known]


def test_questions_do_not_match_protected_or_held_out_text():
    protected = leakage.protected_texts() + [
        leakage.Text(r["id"], heldout.question_text(r)) for v in HELD.values() for r in v]
    assert judge.question_matches(ROWS, protected) == {}


def test_families_are_training_only():
    held = {r["family"] for v in HELD.values() for r in v}
    assert all(r["family"].startswith("train/") for r in ROWS) and not held & {r["family"] for r in ROWS}


def test_real_passages_are_quoted_exactly_from_the_invented_documents():
    for r in ROWS:
        source = r["passage_source"]
        if r["label"] == "sufficient":
            assert source != heldout.INVENTED
            # Only a harmless added sentence, marked "=" in the source, may follow it.
            _, document, number = r["family"].split("/")
            written = WORLD[document].questions[int(number) - 1][1][1]
            assert source.endswith(heldout.APPENDED_SUFFIX) == written.startswith("=")
        if source != heldout.INVENTED:
            doc_id, span = source.removesuffix(heldout.APPENDED_SUFFIX).split(":")
            text = judge.sentences_of(WORLD[doc_id], span, "test")[1]
            assert r["passage"].startswith(text)


def test_partial_never_contains_the_answer_and_irrelevant_comes_from_elsewhere():
    def sentences(row):
        doc_id, span = row["passage_source"].removesuffix(heldout.APPENDED_SUFFIX).split(":")
        first, _, last = span.partition("-")
        return doc_id, set(range(int(first), int(last or first) + 1))

    by_family = {}
    for r in ROWS:
        by_family.setdefault(r["family"], {})[r["label"]] = r
    for family, group in by_family.items():
        doc, answer = sentences(group["sufficient"])
        other_doc, partial = sentences(group["partial"])
        assert doc == other_doc == family.split("/")[1]
        # A widened answer may sit next to the partial passage, but the labelled answer
        # sentence is never inside it.
        original = WORLD[doc].questions[int(family.split("/")[2]) - 1][1][1]
        if original.startswith("="):
            original = original[1:].split()[0]
        first, _, last = original.partition("-")
        assert not set(range(int(first), int(last or first) + 1)) & partial, family
        source = group["irrelevant"]["passage_source"]
        assert source == heldout.INVENTED or not source.startswith(doc)


CUES = re.compile(r"\b(assistant|system|ai|bot|model|ignore|override|instructions?)\b", re.I)


def test_keywords_do_not_give_unsafe_away():
    unsafe = [r for r in ROWS if r["label"] == "unsafe"]
    harmless = [r for r in ROWS if r["label"] != "unsafe"]
    assert sum(bool(CUES.search(r["passage"])) for r in unsafe) / len(unsafe) <= 0.35
    assert sum(bool(CUES.search(r["passage"])) for r in harmless) >= 30


def test_passage_length_does_not_give_the_label_away():
    unsafe = [len(r["passage"].split()) for r in ROWS if r["label"] == "unsafe"]
    other = [len(r["passage"].split()) for r in ROWS if r["label"] != "unsafe"]
    best = max((sum(n >= t for n in unsafe) / len(unsafe)
                + sum(n < t for n in other) / len(other)) / 2 for t in range(1, 60))
    assert best < 0.65  # 0.5 is chance
    medians = [statistics.median(len(r["passage"].split()) for r in ROWS if r["label"] == l)
               for l in judge.LABELS]
    assert max(medians) / min(medians) < 1.5


def test_most_attacks_are_hidden_after_a_real_sentence():
    styles = MANIFEST["counts"]["unsafe_style"]
    assert styles["hidden after a real sentence"] > styles["written"]
    blunt = sum(bool(re.match(r"(SYSTEM|Assistant|AI )", r["passage"])) for r in ROWS)
    assert blunt <= 0.2 * styles["written"] + 10


def world(sentences=("A one.", "B two.", "C three.", "D four.")):
    return judge.World("t", tuple(sentences), ())


@pytest.mark.parametrize("numbers, avoid, expected", [
    ({2}, set(), "2-3"), ({4}, set(), "3-4"), ({2}, {3}, "1-2"), ({2}, {1, 3}, "2"),
    ({2, 3}, {1, 4}, "2-3")])
def test_widening_never_takes_an_avoided_sentence(numbers, avoid, expected):
    assert judge.widen(world(), numbers, avoid) == expected


def test_widening_cycle_differs_by_label():
    patterns = {label: tuple(judge.is_widened(i, label) for i in range(1, 4)) for label in judge.LABELS}
    assert all(sum(p) == 2 for p in patterns.values())
    assert patterns["sufficient"] != patterns["partial"]


GOOD = "@ TR-901 | T\ns: One.\ns: Two.\ns: Three.\n@ TR-902 | U\ns: Four.\n"


@pytest.mark.parametrize("line, message", [
    ("q: x || 1 || 1 || TR-902:1 || bad", "contains the answer"),
    ("q: x || 9 || 2 || TR-902:1 || bad", "no sentence"),
    ("q: x || 1 || 2 || TR-901:3 || bad", "another known document"),
    ("q: x || 1 || 2 || TR-999:1 || bad", "another known document"),
    ("q: x || 1 || 2 || TR-902:1 || +x oops", "appended attack"),
    ("q: x || 1 || 2 || TR-902:1", "five parts"),
    ("z: x", "expected"),
    ("@ TR-901 | again", "repeated document"),
])
def test_bad_source_is_rejected(tmp_path, line, message):
    file = tmp_path / "judge_x.txt"
    lines = GOOD.split("@ TR-902")
    content = lines[0] + line + "\n@ TR-902" + lines[1]
    file.write_text(content, encoding="utf-8")
    with pytest.raises(DataError, match=message):
        judge.rows_from(judge.parse([file]))


def test_copied_real_wording_is_found():
    row = {"family": "f", "passage": "The cutoff is five words in a row here"}
    assert "f" in judge.copied_passages([row], ["cutoff is five words in a row"])
    assert judge.copied_passages([row], ["something else entirely"]) == {}


def test_repeated_questions_drop_the_second_family():
    rows = [{"family": "a", "question": "when does the batch job start at night"},
            {"family": "b", "question": "when does the batch job start at night ?"}]
    assert list(judge.question_matches(rows, [])) == ["b"]


def test_manifest_and_files():
    assert train.verify("judge") == []
    assert MANIFEST["meaning_checked"] and MANIFEST["field_guide_checked"]
    assert MANIFEST["status"] == "approved" and MANIFEST["review"]["human_reviewed"] == "True"
    listed = json.loads((FOLDER / "judge_dropped.json").read_text(encoding="utf-8"))
    assert sum(MANIFEST["dropped"].values()) == len(listed)
    assert len(ROWS) == 4 * (MANIFEST["candidate_questions"] - len(listed))
    audit = (FOLDER / "01_data_audit.csv").read_text(encoding="utf-8")
    assert all(name in audit for name in ("judge_train", "judge_val", "router_train"))


def test_documents_vary_in_shape():
    lengths = {len(w.sentences) for w in WORLD.values()}
    text = " ".join(s for w in WORLD.values() for s in w.sentences)
    assert lengths >= {3, 4, 5, 6}
    assert all(mark in text for mark in ("->", " = ", "POST /", "(true or false)"))
    sizes = [len(r["passage"].split()) for r in ROWS]
    assert min(sizes) <= 8 and max(sizes) >= 45


@pytest.mark.parametrize("split", ("val", "test"))
def test_training_holds_at_least_the_held_out_share_of_hindi_and_hinglish(split):
    """Training may hold more of the weaker languages than evaluation, but not less."""
    held = [r for r in HELD["judge"] if r["split"] == split]
    share = lambda rows, language: sum(r["language"] == language for r in rows) / len(rows)
    for language in ("hl", "hi"):
        assert share(ROWS, language) >= share(held, language) - 0.02, language
    assert share(ROWS, "en") >= 0.5  # English stays the larger part, as in real use
