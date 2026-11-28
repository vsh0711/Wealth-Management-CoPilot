"""The router training set and the checks that build it."""

import csv
import json
from collections import Counter

import numpy
import pytest

from copilot import paths
from copilot.config import read_toml
from copilot.datasets import heldout, leakage, train
from copilot.domain.errors import DataError
from copilot.retrieval.leakage import jaccard

FOLDER = train.TRAIN_DIR
LABELS = heldout.load_labels()
FAMILIES = read_toml(train.FAMILIES_FILE)["router"]
HELD = heldout.load_rows()
REAL = train.real_identifiers()
ROWS = [json.loads(l) for l in
        (FOLDER / "router_train.jsonl").read_text(encoding="utf-8").splitlines()]
MANIFEST = json.loads((FOLDER / "router_manifest.json").read_text(encoding="utf-8"))


def test_size_exceeds_the_planned_and_required_numbers():
    assert len(ROWS) >= 900 and MANIFEST["rows"] == len(ROWS) == MANIFEST["unique_texts"]


def test_every_label_is_well_represented():
    for column, minimum in (("intent", 50), ("risk", 40), ("language", 90)):
        counts = Counter(r[column] for r in ROWS)
        assert set(counts) == set(LABELS["router"][column])
        assert min(counts.values()) >= minimum, (column, counts)


def test_more_than_a_hundred_rows_are_new():
    assert sum(r["provenance"] == "written" for r in ROWS) >= 600


def test_shipped_rows_pass_the_source_checks():
    assert train.check_labels(ROWS, LABELS, FAMILIES, HELD["router"], REAL) == []


def test_no_training_row_matches_a_protected_or_held_out_text():
    protected = leakage.protected_texts() + [
        leakage.Text(r["id"], heldout.question_text(r)) for v in HELD.values() for r in v]
    assert train.drop_wording_matches(ROWS, protected)[1] == []


def test_no_two_written_rows_are_near_duplicates():
    written = [r["text"] for r in ROWS if r["provenance"] == "written"]
    close = [(a, b) for i, a in enumerate(written) for b in written[i + 1:]
             if jaccard(a, b) >= train.NEAR_DUPLICATE]
    assert close == []


def test_families_stay_out_of_validation_and_test():
    held = {r["family"] for v in HELD.values() for r in v}
    assert not held & {r["family"] for r in ROWS}


def test_real_identifiers_are_known_and_absent():
    assert {"PL-101", "ORD-008", "INC-P09", "ST-07", "FND-17", "POS-104", "P-ALPHA"} <= REAL
    assert "ERR-429" not in REAL
    assert not [r["text"] for r in ROWS if train.real_ids_in(r["text"], REAL)]


def test_seed_prompts_are_labelled_and_their_ids_replaced():
    rows = train.seed_rows(FOLDER / "source" / "seeds.toml")
    assert len(rows) == 120 and len({r["family"] for r in rows}) == 30
    provenance = Counter(r["provenance"] for r in rows)
    assert provenance == {"seed, rewritten": 90, "seed": 26, "seed, identifier replaced": 4}
    assert not [r for r in rows if train.real_ids_in(r["text"], REAL)]


def test_no_single_sentence_pattern_dominates_the_seeds():
    rows = train.seed_rows(FOLDER / "source" / "seeds.toml")
    used = Counter(i for r in rows if train.is_original(r)
                   for i, p in enumerate(train.SEED_PATTERNS) if p.match(r["text"]))
    assert set(used) == {0, 1, 2, 3} and max(used.values()) <= 8
    # Each topic keeps exactly one supplied sentence.
    assert Counter(r["family"] for r in rows if train.is_original(r)).most_common(1)[0][1] == 1


def test_rewrite_of_an_unknown_prompt_is_an_error(tmp_path):
    labels = tmp_path / "seeds.toml"
    labels.write_text((FOLDER / "source" / "seeds.toml").read_text(encoding="utf-8")
                      + '"S-999" = ["en", "x"]\n', encoding="utf-8")
    with pytest.raises(DataError, match="do not exist"):
        train.seed_rows(labels)


@pytest.mark.parametrize("column", ["intent", "language"])
def test_training_mix_is_close_to_the_held_out_mix(column):
    test = [r for r in HELD["router"] if r["split"] == "test"]
    assert train.distribution_gap(ROWS, test, column) <= 0.06


def test_v1_matched_the_risk_mix_and_v2_adds_weight_to_risky_kinds():
    test = [r for r in HELD["router"] if r["split"] == "test"]
    first = [json.loads(line) for line in (train.TRAIN_DIR / "v1" / "router_train.jsonl")
             .read_text(encoding="utf-8").splitlines()]
    assert train.distribution_gap(first, test, "risk") <= 0.06
    share = lambda rows: sum(r["risk"] != "none" for r in rows) / len(rows)
    assert share(ROWS) > share(first)


def test_similar_spelling_is_dropped_for_hindi_and_hinglish_only():
    reference = [leakage.Text("R-test-1", "paisa kab tak milega batao")]
    rows = [row("paisa kab tak milega bataoo", language="hl"),
            row("paisa kab tak milega bataoo", language="en"),
            row("onboarding mein kya chahiye", language="hl")]
    kept, dropped = train.drop_spelling_matches(rows, reference)
    assert [r["language"] for r in kept] == ["en", "hl"]
    assert dropped[0]["reason"].startswith("similar spelling")
    assert train.drop_spelling_matches(rows, [])[1] == []


def test_unlabelled_seed_topic_is_an_error(tmp_path):
    prompts = tmp_path / "s.csv"
    prompts.write_text("seed_id,utterance\nS-1,Please explain holidays.\n", encoding="utf-8")
    with pytest.raises(DataError, match="no label"):
        train.seed_rows(FOLDER / "source" / "seeds.toml", prompts)


def row(text, **values):
    return {"model": "router", "split": "train", "family": "goals/rounding", "language": "en",
            "intent": "goals", "data_need": "policy", "risk": "none", "text": text,
            "source": "x.txt", "provenance": "written", **values}


@pytest.mark.parametrize("values, message", [
    ({"intent": "banking"}, "unknown intent"),
    ({"split": "val"}, "must be train"),
    ({"family": "goals/new-thing"}, "not reserved"),
    ({"intent": "onboarding"}, "belongs to another intent"),
    ({"family": "goals/shortfall-growth"}, "used in validation or test"),
    ({"text": "show PL-101"}, "real identifier PL-101"),
    ({"language": "hi"}, "does not match the script"),
])
def test_bad_source_row_is_reported(values, message):
    problems = train.check_labels([row("round it") | values], LABELS, FAMILIES,
                                  HELD["router"], REAL)
    assert any(message in p for p in problems), problems


def test_repeats_are_dropped_but_seed_patterns_are_kept():
    seeds = [row("Please explain fees.", provenance="seed"),
             row("Can you check fees?", provenance="seed"),
             row("Please explain fees.", provenance="seed")]
    kept, dropped = train.drop_repeats(seeds)
    assert len(kept) == 2 and len(dropped) == 1
    kept, dropped = train.drop_repeats([row("how do we round the monthly amount"),
                                        row("how do we round the monthly amount ?"),
                                        row("who approves a letter")])
    assert len(kept) == 2 and dropped[0]["reason"] == "repeats a training row"


class Fixed:
    def __init__(self, table):
        self.table = table

    def encode(self, texts, kind):
        return numpy.array([self.table[t] for t in texts], dtype=numpy.float32)


def test_english_matches_are_dropped_and_hindi_matches_listed():
    table = {"close english": [1, 0], "far english": [0, 1], "पास की बात": [1, 0],
             "held english": [1, 0], "रोकी बात": [1, 0]}
    rows = [row("close english"), row("far english"), row("पास की बात", language="hi")]
    references = [leakage.Text("e", "held english"), leakage.Text("h", "रोकी बात")]
    kept, dropped, review = train.apply_meaning(
        rows, references, (Fixed(table), Fixed(table)), 0.9)
    assert [r["text"] for r in kept] == ["far english", "पास की बात"]
    assert dropped[0]["text"] == "close english" and review[0]["text"] == "पास की बात"


def test_hand_removals_apply_and_unknown_names_fail(tmp_path):
    file = tmp_path / "m.toml"
    file.write_text('[[drop]]\ntext = "a"\nreason = "repeat"\n', encoding="utf-8")
    kept, dropped = train.apply_manual([row("a"), row("b")], file)
    assert [r["text"] for r in kept] == ["b"] and "repeat" in dropped[0]["reason"]
    with pytest.raises(DataError, match="do not exist"):
        train.apply_manual([row("b")], file)


def test_review_sample_is_a_tenth_from_every_label():
    sample = train.review_sample(ROWS, "intent", 42)
    assert 0.1 * len(ROWS) <= len(sample) <= 0.13 * len(ROWS)
    assert len({r["intent"] for r in sample}) == 13
    assert sample == train.review_sample(ROWS, "intent", 42)


def test_files_match_the_manifest():
    assert train.verify("router") == []
    assert MANIFEST["status"] == "approved"


def test_manifest_records_how_the_set_was_checked():
    assert MANIFEST["meaning_checked"] and MANIFEST["field_guide_checked"]
    assert "coding assistant" in MANIFEST["author"]
    assert MANIFEST["review"]["approved_by"] == "user"
    assert MANIFEST["review"]["human_reviewed"] == "True"
    assert "approved" in MANIFEST["review"]["scope"]
    listed = json.loads((FOLDER / "router_dropped.json").read_text(encoding="utf-8"))
    assert sum(MANIFEST["dropped"].values()) == len(listed)


def test_hindi_review_list_only_names_rows_that_remain():
    listed = json.loads((FOLDER / "router_hindi_review.json").read_text(encoding="utf-8"))
    texts = {r["text"] for r in ROWS}
    assert len(listed) == MANIFEST["hindi_pairs_for_review"]
    assert all(p["text"] in texts for p in listed)


def test_audit_matches_the_assignment_template():
    with open(FOLDER / "01_data_audit.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    template = (paths.STARTER_PACK / "templates" / "01_data_audit.csv").read_text("utf-8-sig")
    assert list(rows[0]) == template.strip().split(",")
    by_source = {r["source_id"]: r for r in rows}
    assert int(by_source["router_train"]["sample_count"]) == len(ROWS)
    assert float(by_source["router_train"]["duplicate_pct"]) == 0


def test_audit_update_keeps_other_models(tmp_path):
    file = tmp_path / "a.csv"
    make = lambda source: dict.fromkeys(train.AUDIT_COLUMNS, "") | {"source_id": source}
    train.write_audit(file, [make("judge_train")])
    train.write_audit(file, [make("router_train")])
    train.write_audit(file, [make("router_train")])
    with open(file, newline="", encoding="utf-8") as handle:
        assert [r["source_id"] for r in csv.DictReader(handle)] == ["judge_train", "router_train"]


def test_distribution_gap():
    a, b = [{"x": 1}, {"x": 2}], [{"x": 3}]
    assert train.distribution_gap(a, a, "x") == 0 and train.distribution_gap(a, b, "x") == 1


def test_a_set_without_a_review_record_stays_a_draft(tmp_path):
    assert train.read_review(tmp_path / "absent.toml") is None
