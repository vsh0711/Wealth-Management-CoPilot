import copy
from collections import Counter

import pytest

from copilot.datasets import writer_extra as extra
from copilot.domain.errors import DataError


@pytest.fixture(scope="module")
def data():
    existing = extra.existing_rows()
    return (extra.load_rows(), existing, extra.sources_by_split(existing),
            extra.frozen_facts(), extra.training_rows())


def problems(data, found=None, facts=None):
    base, existing, assigned, frozen, _ = data
    return extra.validate(found or base, existing, assigned, facts or frozen)


def test_the_extra_rows_are_valid_and_balanced(data):
    found, _, _, facts, _ = data
    assert problems(data) == []
    for rows in found.values():
        counts = Counter((r["status"], r["language"]) for r in rows)
        assert len(rows) == 100 and set(counts.values()) == {10, 6, 4}
    assert len(facts) == 100


def test_the_splits_use_different_sources(data):
    assigned = data[2]
    assert not assigned["val"] & assigned["test"]


@pytest.mark.parametrize("change,message", [
    (lambda r: r.update(evidence=[{"source": "KN-007:1", "text": "x"}]), "does not belong"),
    (lambda r: r["target"].update(answer="It is 987654."), "evidence lacks"),
    (lambda r: r.update(facts=[["zebra"]]), "own target lacks"),
    (lambda r: r.update(family="w/goal-target"), "already used"),
    (lambda r: r.update(question="What is gold trading at today?"), "repeats")])
def test_bad_extra_rows_are_reported(data, change, message):
    found = copy.deepcopy(data[0])
    change(found["val"][0])
    assert any(message in p for p in problems(data, found))


def test_every_earlier_row_needs_key_facts(data):
    facts = dict(data[3])
    del facts["W-test-001"]
    assert "W-test-001: no key facts" in problems(data, facts=facts)


def test_training_draft_is_balanced_and_not_english(data):
    drafts = data[4]
    assert extra.check_training(drafts, data[1]) == []
    assert Counter(r["language"] for r in drafts) == {"hi": 60, "hl": 40}
    assert set(Counter(r["status"] for r in drafts).values()) == {20}
    english = dict(drafts[0], question="Where is the locker?", language="en")
    assert any("English" in p for p in extra.check_training([english], data[1]))


def test_a_row_without_a_key_fact_line_is_refused(tmp_path):
    for split in ("val", "test"):
        (tmp_path / f"writer_{split}.txt").write_text(
            f"@ {split} | abstain | z/{split}\nq: x?\ne: -\na: No.\n", encoding="utf-8")
    with pytest.raises(DataError, match="'m:' line"):
        extra.load_rows(tmp_path)


def test_freezing_needs_an_approval(tmp_path):
    import shutil

    for name in (*extra.SOURCES.values(), extra.FACTS_SOURCE):
        shutil.copy(extra.EXTRA_DIR / name, tmp_path / name)
    assert extra.run(tmp_path)["status"] == "draft"
    with pytest.raises(DataError, match="approved"):
        extra.run(tmp_path, freeze=True)
