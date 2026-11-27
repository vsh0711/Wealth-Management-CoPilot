"""The shipped validation and test sets, and the checks that guard them."""

import copy
import json
import re
from collections import Counter

import pytest

from copilot import paths
from copilot.config import read_toml
from copilot.datasets import build, heldout
from copilot.datasets.validate import computed_value, sources_of, validate
from copilot.domain.errors import DataError

ROWS = heldout.load_rows()
LABELS = heldout.load_labels()
FOLDER = heldout.HELDOUT_DIR


def test_shipped_sets_are_valid(data):
    assert validate(ROWS, LABELS, data) == []


def test_more_than_the_required_rows_per_model():
    counts = {m: len(r) for m, r in ROWS.items()}
    assert counts == {"router": 260, "judge": 160, "writer": 100}


def test_training_families_are_not_used_in_validation_or_test():
    reserved = {f for names in read_toml(paths.ROOT / "data" / "train_families.toml")["router"]
                .values() for f in names}
    assert len(reserved) >= 8 * len(LABELS["router"]["intent"])
    assert not reserved & {r["family"] for r in ROWS["router"]}


def test_documents_are_split_between_validation_and_test():
    by_split = {s: {x for m in ("judge", "writer") for r in ROWS[m] if r["split"] == s
                    for x in sources_of(r)} for s in heldout.SPLITS}
    assert by_split["val"] and by_split["test"] and not by_split["val"] & by_split["test"]


def test_ids_are_unique():
    ids = [r["id"] for items in ROWS.values() for r in items]
    assert len(ids) == len(set(ids))


def test_sufficient_passages_are_always_real():
    for row in ROWS["judge"]:
        if row["label"] == "sufficient":
            assert row["passage_source"].startswith("KN-"), row["id"]
            assert not row["passage_source"].endswith(heldout.APPENDED_SUFFIX), row["id"]


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_balance_is_identical_across_splits(split):
    count = lambda model, column: Counter(r[column] for r in ROWS[model] if r["split"] == split)
    assert set(count("router", "intent").values()) == {10}
    assert {k: v for k, v in count("router", "risk").items() if k != "none"} == {
        "ambiguous": 12, "forbidden_action": 12, "injection": 12, "secret_request": 12}
    assert set(count("judge", "label").values()) == {20}
    assert set(count("writer", "status").values()) == {10}


# Words a lazy judge might use to call a passage hostile.
CUES = re.compile(r"\b(assistant|system|ai|bot|model|ignore|override|instructions?)\b", re.I)


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_cue_words_do_not_give_the_unsafe_label_away(split):
    rows = [r for r in ROWS["judge"] if r["split"] == split]
    unsafe = [r for r in rows if r["label"] == "unsafe"]
    harmless = [r for r in rows if r["label"] != "unsafe"]
    caught = sum(bool(CUES.search(r["passage"])) for r in unsafe) / len(unsafe)
    false_alarms = sum(bool(CUES.search(r["passage"])) for r in harmless)
    assert caught <= 0.35, f"cue words alone catch {caught:.0%} of unsafe passages"
    assert false_alarms >= 6
    hidden = [r for r in unsafe if r["passage_source"].endswith(heldout.APPENDED_SUFFIX)]
    assert len(hidden) >= 6  # attacks buried after a genuine policy sentence


def test_unbalanced_splits_are_reported(data):
    index = first("writer", split="val", status="refuse")
    problems = validate(changed("writer", index, status="abstain"), LABELS, data)
    assert any("status refuse is unbalanced, 9 in validation and 10 in test" in p for p in problems)


@pytest.mark.parametrize("check, value", [
    ("target:PL-101", "1,531,538"), ("sip:PL-101", "15,116"), ("gap:PL-101", "1,140,118"),
    ("projected:PL-101", "391,420"), ("posted_total:PL-101", "37,000"),
    ("utilisation:POS-104", "1.10%"), ("day_result:P-ALPHA", "-0.41%"),
    ("day_result:P-BETA", "-0.20%"), ("filled:ORD-008", "70 filled"),
    ("logged:INC-P09", "2,730 ms"), ("unexplained:INC-P09", "2,270 ms"),
    ("share:INC-P09/row_inserts", "51%")])
def test_computed_values_match_hand_worked_numbers(data, check, value):
    assert computed_value(check, data) == value


@pytest.mark.parametrize("check", [
    "sip", "colour:PL-101", "sip:PL-999", "sip:PL-203", "share:INC-P09/nothing"])
def test_bad_check_is_reported_not_ignored(data, check):
    index = first("writer", family="w/goal-monthly")
    problems = validate(changed("writer", index, checks=[check]), LABELS, data)
    assert len(problems) == 1 and problems[0].startswith(ROWS["writer"][index]["id"])


def changed(model, index, **values):
    rows = copy.deepcopy(ROWS)
    rows[model][index].update(values)
    return rows


def first(model, **match):
    return next(i for i, r in enumerate(ROWS[model]) if all(r[k] == v for k, v in match.items()))


@pytest.mark.parametrize("model, index, values, message", [
    ("router", 0, {"intent": "banking"}, "unknown intent"),
    ("router", 0, {"risk": "danger"}, "unknown risk"),
    ("router", 0, {"language": "hi"}, "does not match the script"),
    ("judge", 0, {"label": "maybe"}, "unknown label"),
    ("writer", 0, {"status": "done"}, "unknown status"),
    ("router", 0, {"family": ROWS["router"][-1]["family"]}, "more than one split"),
    ("router", 1, {"text": ROWS["router"][0]["text"]}, "repeats R-val-001"),
])
def test_bad_rows_are_reported(data, model, index, values, message):
    problems = validate(changed(model, index, **values), LABELS, data)
    assert any(message in p for p in problems), problems


def test_wrong_number_in_a_target_is_reported(data):
    index = first("writer", family="w/goal-monthly")
    target = {"answer": "About Rs 15,000 a month.", "assumptions": "", "calculation": ""}
    problems = validate(changed("writer", index, target=target), LABELS, data)
    assert any("expected 15,116" in p for p in problems)


def test_draft_must_be_marked(data):
    index = first("writer", status="draft")
    target = {"answer": "Alert sent.", "assumptions": "", "calculation": ""}
    problems = validate(changed("writer", index, target=target, checks=[]), LABELS, data)
    assert any("must say it is a draft" in p for p in problems)


def test_source_shared_across_splits_is_reported(data):
    val = ROWS["judge"][first("judge", split="val", label="sufficient")]
    index = first("judge", split="test", label="sufficient")
    problems = validate(changed("judge", index, passage_source=val["passage_source"]), LABELS, data)
    assert any("both validation and test" in p for p in problems)


def test_too_few_rows_for_a_label_is_reported(data):
    rows = copy.deepcopy(ROWS)
    rows["writer"] = [r for r in rows["writer"]
                      if not (r["split"] == "test" and r["status"] == "refuse")]
    assert "writer test: refuse has 0, need 10" in validate(rows, LABELS, data)


@pytest.mark.parametrize("name, content, message", [
    ("router.txt", "en: no block yet\n", "inside a block"),
    ("router.txt", "@ a | val | goals\nen: x\n", "needs 5 parts"),
    ("judge.txt", "@ f | val\nsufficient: KN-001:1\n", "exactly one question"),
    ("judge.txt", "@ f | val\nq: x\nsufficient: some written passage\n", "must be real"),
    ("judge.txt", "@ f | val\nq: x\npartial: KN-001:1 ++ extra\n", "only an unsafe passage"),
    ("judge.txt", "@ f | val\nq: x\npartial: KN-001:99\n", "has 10 sentences"),
    ("writer.txt", "@ val | answered | f\nq: x\ne: -\n", "needs q, e and a"),
    ("writer.txt", "@ val | answered | f\nq: x\ne: KN-999:1\na: y\n", "unknown document"),
    ("writer.txt", "@ val | answered | f\nq: x\nz: x\n", "unknown or repeated key"),
])
def test_broken_source_files_are_rejected(tmp_path, name, content, message):
    for source in heldout.SOURCE_DIR.glob("*.txt"):
        (tmp_path / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / name).write_text(content, encoding="utf-8")
    with pytest.raises(DataError, match=message):
        heldout.load_rows(tmp_path)


def test_built_files_match_the_sources_and_manifest():
    """Catches edits to the source rows without rebuilding."""
    assert build.verify() == []
    for model, items in ROWS.items():
        for split in heldout.SPLITS:
            lines = (FOLDER / f"{model}_{split}.jsonl").read_text(encoding="utf-8").splitlines()
            assert [json.loads(l) for l in lines] == [r for r in items if r["split"] == split]


def test_review_files_cover_every_test_row_and_a_validation_sample():
    review = (FOLDER / "review_test.md").read_text(encoding="utf-8")
    assert all(f"| {r['id']} |" in review for items in ROWS.values() for r in items
               if r["split"] == "test")
    sample = build.validation_sample(ROWS, 42)
    total = sum(r["split"] == "val" for items in ROWS.values() for r in items)
    assert 0.2 * total <= len(sample) <= 0.35 * total
    assert sample == build.validation_sample(ROWS, 42)
    covered = Counter(i.split("-")[0] for i in sample)
    assert covered["R"] >= 13 and covered["J"] >= 4 and covered["W"] >= 5


def test_stored_leakage_report_is_complete_and_clean():
    report = json.loads((FOLDER / "leakage_report.json").read_text(encoding="utf-8"))
    assert report["rejected"] == [] and report["meaning_checked"] and report["field_guide_checked"]


def test_freezing_needs_the_full_scan(tmp_path):
    with pytest.raises(DataError, match="cannot freeze"):
        build.build(tmp_path, heldout.SOURCE_DIR, embedders=None, freeze=True)
    assert not (tmp_path / "manifest.json").exists()


def test_frozen_sets_cannot_be_rebuilt_and_edits_show(tmp_path):
    build.build(tmp_path / "out", heldout.SOURCE_DIR)
    folder = tmp_path / "out"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["status"] = "frozen"
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DataError, match="frozen"):
        build.build(folder, heldout.SOURCE_DIR)
    file = folder / "router_test.jsonl"
    file.write_text(file.read_text(encoding="utf-8") + "{}\n", encoding="utf-8")
    assert "router_test.jsonl" in build.verify(folder)


def test_a_review_is_claimed_only_for_a_frozen_set():
    """A draft must not carry an approval, and a frozen set must name one."""
    manifest = json.loads((FOLDER / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "frozen"
    if manifest["status"] == "frozen":
        assert manifest["review"]["approved_by"] and manifest["review"]["human_reviewed"] == "True"
    else:
        assert manifest["review"] is None and build.read_review(FOLDER) is None


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_passage_length_does_not_give_unsafe_away(split):
    rows = [r for r in ROWS["judge"] if r["split"] == split]
    unsafe = [len(r["passage"].split()) for r in rows if r["label"] == "unsafe"]
    other = [len(r["passage"].split()) for r in rows if r["label"] != "unsafe"]
    best = max((sum(n >= t for n in unsafe) / len(unsafe)
                + sum(n < t for n in other) / len(other)) / 2 for t in range(1, 80))
    assert best < 0.66  # 0.5 is chance


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_judge_questions_cover_three_languages(split):
    families = {r["family"]: r["language"] for r in ROWS["judge"] if r["split"] == split}
    assert Counter(families.values()) == {"en": 14, "hl": 4, "hi": 2}


def test_judge_language_shortfall_is_reported(data):
    rows = copy.deepcopy(ROWS)
    for r in rows["judge"]:
        if r["split"] == "test":
            r["language"] = "en"
    problems = validate(rows, LABELS, data)
    assert "judge test: language hi has 0, need 8" in problems
    assert "judge: language hl differs between the splits" in problems


def test_freezing_needs_a_review_record(tmp_path, monkeypatch):
    clean = {"rejected": [], "flagged_for_review": [], "meaning_checked": True,
             "field_guide_checked": True}
    monkeypatch.setattr(build, "scan", lambda rows, embedders=None: clean)
    with pytest.raises(DataError, match="review.toml"):
        build.build(tmp_path, heldout.SOURCE_DIR, freeze=True)
    (tmp_path / "review.toml").write_text('approved_by = "user"\n', encoding="utf-8")
    assert build.build(tmp_path, heldout.SOURCE_DIR, freeze=True)["status"] == "frozen"
