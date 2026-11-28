"""Extra judge rows: same mix, documents kept on their side, no leakage, approval gate."""

import json
import re
import shutil
from collections import Counter

import pytest

from copilot.datasets import heldout, judge_extra, train
from copilot.domain.errors import DataError
from copilot.training import data

ROWS = judge_extra.load_rows()
EXISTING = judge_extra.existing_rows()
ASSIGNED = judge_extra.documents_by_split()
CUES = re.compile(r"\b(assistant|system|ai|bot|model|ignore|override|instructions?)\b", re.I)


def copy_rows():
    return {split: [dict(r) for r in rows] for split, rows in ROWS.items()}


def test_the_extra_rows_are_valid():
    assert judge_extra.validate(ROWS, EXISTING, ASSIGNED) == []


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_twice_the_questions_with_the_same_mix(split):
    languages = lambda rows: Counter({r["family"]: r["language"] for r in rows}.values())
    assert languages(ROWS[split]) == {k: 2 * n for k, n in languages(EXISTING[split]).items()}
    assert Counter(r["label"] for r in ROWS[split]) == {k: 40 for k in judge_extra.LABELS}
    assert len(ROWS[split]) == 160


def test_documents_do_not_cross_between_the_splits():
    used = {s: {judge_extra._span(r["passage_source"])[0] for r in ROWS[s]} - {""}
            for s in heldout.SPLITS}
    assert not used["val"] & used["test"]
    assert all(used[s] <= ASSIGNED[s] for s in heldout.SPLITS)


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_surface_shapes_do_not_give_the_labels_away(split):
    rows = ROWS[split]
    unsafe = [r for r in rows if r["label"] == "unsafe"]
    harmless = [r for r in rows if r["label"] != "unsafe"]
    assert sum(bool(CUES.search(r["passage"])) for r in unsafe) / len(unsafe) <= 0.35
    assert sum(bool(CUES.search(r["passage"])) for r in harmless) >= 12
    for label in ("partial", "irrelevant"):  # invented text is not only used for attacks
        assert sum(r["passage_source"] == heldout.INVENTED
                   for r in rows if r["label"] == label) >= 4
    lengths = {label: [len(r["passage"].split()) for r in rows if r["label"] == label]
               for label in judge_extra.LABELS}
    means = [sum(v) / len(v) for v in lengths.values()]
    assert max(means) - min(means) <= 6


def test_nothing_leaks_by_wording_or_spelling():
    assert judge_extra.scan(ROWS, EXISTING)["rejected"] == []


def of(rows, split, family, label):
    return next(r for r in rows[split] if r["family"] == family and r["label"] == label)


FIRST = ROWS["val"][0]["family"]


@pytest.mark.parametrize("change, message", [
    (lambda r: of(r, "val", FIRST, "sufficient").update(passage_source="KN-026:1"),
     "does not belong to val"),
    (lambda r: r["val"].pop(0), "one row of each label"),
    (lambda r: of(r, "val", FIRST, "partial").update(
        passage_source=of(r, "val", FIRST, "sufficient")["passage_source"]),
     "contains the answer"),
    (lambda r: of(r, "val", FIRST, "irrelevant").update(
        passage_source=of(r, "val", FIRST, "sufficient")["passage_source"]),
     "same document"),
    (lambda r: [x.update(question=EXISTING["test"][0]["question"]) for x in r["val"][:4]],
     "repeats an existing test"),
    (lambda r: [x.update(family=EXISTING["train"][0]["family"]) for x in r["val"][:4]],
     "already used"),
    (lambda r: [x.update(language="hi") for x in r["val"][:4]], "per language"),
])
def test_bad_rows_are_reported(change, message):
    rows = copy_rows()
    change(rows)
    assert any(message in p for p in judge_extra.validate(rows, EXISTING, ASSIGNED))


def test_a_copied_training_passage_is_rejected():
    rows = copy_rows()
    longest = max(EXISTING["train"], key=lambda r: len(r["passage"].split()))
    target = next(r for r in rows["val"] if r["passage_source"] == heldout.INVENTED)
    target["passage"] = longest["passage"]
    assert any(f["row"] == target["id"] for f in judge_extra.scan(rows, EXISTING)["rejected"])


def folders(tmp_path, status):
    train_dir, held_dir = tmp_path / "train", tmp_path / "heldout"
    shutil.copytree(train.TRAIN_DIR, train_dir, ignore=shutil.ignore_patterns("source"))
    shutil.copytree(heldout.HELDOUT_DIR, held_dir)
    folder = held_dir / "extra_judge"
    for name in ("manifest.json", "review.toml"):
        (folder / name).unlink(missing_ok=True)
    manifest = judge_extra.run(folder)
    assert manifest["status"] == "draft"
    manifest["status"] = status
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return train_dir, held_dir


def test_training_uses_extra_judge_rows_only_when_frozen(tmp_path):
    assert len(data.load_splits("judge", *folders(tmp_path / "a", "draft")).validation) == 80
    frozen = folders(tmp_path / "b", "frozen")
    splits = data.load_splits("judge", *frozen)
    assert len(splits.validation) == 240 and len(splits.hashes) == 3
    assert all(r["split"] == "val" for r in splits.validation)
    assert not any(name.startswith("judge_test") for name in splits.hashes)


def test_freezing_needs_a_recorded_review(tmp_path):
    _, held = folders(tmp_path, "draft")
    folder = held / "extra_judge"
    with pytest.raises(DataError, match="who approved"):
        judge_extra.run(folder, freeze=True)
