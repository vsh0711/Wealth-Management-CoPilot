"""Extra router rows: same mix as the frozen sets, no leakage, and gated by approval."""

import json
import shutil
from collections import Counter

import pytest

from copilot.datasets import extra, heldout, leakage, train
from copilot.domain.errors import DataError
from copilot.training import data

ROWS = extra.load_rows()
EXISTING = extra.existing_rows()
LABELS = heldout.load_labels()


def copy_rows():
    return {split: [dict(r) for r in rows] for split, rows in ROWS.items()}


def test_the_extra_rows_are_valid():
    assert extra.validate(ROWS, EXISTING, LABELS) == []


@pytest.mark.parametrize("split", heldout.SPLITS)
def test_every_label_combination_is_exactly_doubled(split):
    cell = lambda r: tuple(r[c] for c in extra.CELL)
    base = Counter(map(cell, EXISTING[split]))
    assert Counter(map(cell, ROWS[split])) == {k: 2 * n for k, n in base.items()}
    assert len(ROWS[split]) == 2 * len(EXISTING[split]) == 260


def test_nothing_leaks_by_wording_or_spelling():
    assert extra.scan(ROWS, EXISTING)["rejected"] == []


@pytest.mark.parametrize("change, message", [
    (lambda r: r["val"][0].update(text=EXISTING["test"][0]["text"]), "repeats an existing test"),
    (lambda r: r["val"][0].update(text=r["test"][0]["text"]), "repeats R-valx"),
    (lambda r: r["test"][0].update(family=EXISTING["train"][0]["family"]), "already used"),
    (lambda r: r["test"][0].update(family=r["val"][0]["family"]), "in both splits"),
    (lambda r: r["val"][0].update(intent="nonsense"), "unknown intent"),
    (lambda r: r["val"][0].update(split="test"), "split must be val"),
    (lambda r: r["test"].pop(), "rows, have"),
])
def test_bad_rows_are_reported(change, message):
    rows = copy_rows()
    change(rows)
    assert any(message in p for p in extra.validate(rows, EXISTING, LABELS))


@pytest.mark.parametrize("split, source", [("val", "train"), ("val", "test"), ("test", "train"),
                                           ("test", "val")])
def test_a_wording_match_across_splits_is_rejected(split, source):
    rows = copy_rows()
    longest = max(EXISTING[source], key=lambda r: len(r["text"].split()))
    rows[split][0]["text"] = longest["text"] + " please"
    assert any(f["row"] == rows[split][0]["id"] for f in extra.scan(rows, EXISTING)["rejected"])


def test_spelling_check_catches_hinglish_variants_but_skips_english():
    reference = [leakage.Text("train", "mera paisa kab tak aayega bata do")]
    close = leakage.Text("new", "mera paisa kab tak ayega batado")
    assert extra.spelling_matches([close], reference, lambda t: False)
    assert not extra.spelling_matches([close], reference, lambda t: True)


def test_closeness_to_training_is_one_for_a_copy():
    assert extra.closeness_to_training(EXISTING["train"][:3], EXISTING["train"]) == 1.0


@pytest.fixture
def folder(tmp_path):
    shutil.copytree(extra.EXTRA_DIR, tmp_path / "extra")
    for name in ("manifest.json", "review.toml"):
        (tmp_path / "extra" / name).unlink(missing_ok=True)
    return tmp_path / "extra"


def test_freezing_needs_a_recorded_review_and_a_full_scan(folder):
    assert extra.run(folder)["status"] == "draft"
    with pytest.raises(DataError, match="who approved"):
        extra.run(folder, freeze=True)
    (folder / "review.toml").write_text('approved_by = "tester"\n', encoding="utf-8")
    with pytest.raises(DataError, match="scan must be complete"):
        extra.run(folder, freeze=True)  # no meaning check was run
    assert extra.verify(folder) == []


def copied(tmp_path, status):
    train_dir, held_dir = tmp_path / "train", tmp_path / "heldout"
    shutil.copytree(train.TRAIN_DIR, train_dir, ignore=shutil.ignore_patterns("source"))
    shutil.copytree(heldout.HELDOUT_DIR, held_dir)
    val_file = held_dir / "extra" / "manifest.json"
    if val_file.is_file():
        val_file.unlink()
    (held_dir / "extra" / "review.toml").unlink(missing_ok=True)
    manifest = extra.run(held_dir / "extra")
    manifest["status"] = status
    val_file.write_text(json.dumps(manifest), encoding="utf-8")
    return train_dir, held_dir


def test_training_ignores_draft_extra_rows(tmp_path):
    splits = data.load_splits("router", *copied(tmp_path, "draft"))
    assert len(splits.validation) == 130 and extra.OUTPUTS["val"] not in splits.hashes


def test_training_adds_frozen_extra_rows_to_router_validation_only(tmp_path):
    folders = copied(tmp_path, "frozen")
    splits = data.load_splits("router", *folders)
    assert len(splits.validation) == 390 and extra.OUTPUTS["val"] in splits.hashes
    assert len({r["id"] for r in splits.validation}) == 390
    assert not any(name.startswith("router_test") for name in splits.hashes)
    assert all(r["split"] != "test" for r in splits.validation)
    judge = data.load_splits("judge", *folders)
    assert not any(name.startswith("router") for name in judge.hashes)
    assert all(r["model"] == "judge" for r in judge.validation)


def test_altered_frozen_extra_rows_are_refused(tmp_path):
    folders = copied(tmp_path, "frozen")
    with open(folders[1] / "extra" / extra.OUTPUTS["val"], "a", encoding="utf-8") as handle:
        handle.write("{}\n")
    with pytest.raises(DataError, match="differs"):
        data.load_splits("router", *folders)
