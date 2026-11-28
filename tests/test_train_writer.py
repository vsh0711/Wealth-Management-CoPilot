"""The writer training set: written examples and calculator-generated ones."""

import json
import random
import re
from collections import Counter
from decimal import Decimal as D

import pytest

from copilot.datasets import heldout, leakage, train, train_judge, train_writer as writer
from copilot.domain.errors import DataError
from copilot.retrieval.documents import load_corpus
from copilot.retrieval.leakage import words

FOLDER = train.TRAIN_DIR
ROWS = [json.loads(l) for l in
        (FOLDER / "writer_train.jsonl").read_text(encoding="utf-8").splitlines()]
MANIFEST = json.loads((FOLDER / "writer_manifest.json").read_text(encoding="utf-8"))
DOCS = train_judge.parse([*sorted((FOLDER / "source").glob("judge_*.txt")),
                          FOLDER / "source" / "writer_policies.txt"])
GENERATED = [r for r in ROWS if r["provenance"] == "generated"]
HELD = heldout.load_rows()
REAL = train.real_identifiers()


def numbers(text):
    return [D(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]


def field(row, collection, name):
    text = next(e["text"] for e in row["evidence"]
                if e["source"].startswith(f"record:{collection}/"))
    return dict(p.split("=", 1) for p in text.split("; "))[name]


def family(prefix):
    found = [r for r in GENERATED if r["family"].startswith(f"train/gen/{prefix}/")]
    assert found, prefix
    return found


def test_size_balance_and_generated_share():
    assert len(ROWS) >= 340 and MANIFEST["rows"] == len(ROWS) == MANIFEST["unique_rows"]
    counts = Counter(r["status"] for r in ROWS)
    assert set(counts) == set(writer.STATUSES)
    assert max(counts.values()) / len(ROWS) <= 0.25 and min(counts.values()) / len(ROWS) >= 0.15
    assert len(GENERATED) / len(ROWS) <= writer.MAX_GENERATED_SHARE


def test_rows_have_the_same_shape_as_the_held_out_rows():
    shape = set(HELD["writer"][0]["target"])
    assert all(set(r["target"]) == shape and r["target"]["answer"] for r in ROWS)


def test_no_real_identifier_or_copied_wording():
    for r in ROWS:
        text = " ".join([r["question"], r["target"]["answer"], *(e["text"] for e in r["evidence"])])
        assert not train.real_ids_in(text, REAL), r["id"]
    known = set()
    for document in load_corpus().values():
        known |= leakage.runs(words(document.body))
    assert not [r["id"] for r in ROWS for e in r["evidence"]
                if not e["source"].startswith("record:") and leakage.runs(words(e["text"])) & known]
    protected = leakage.protected_texts() + [
        leakage.Text(x["id"], heldout.question_text(x)) for v in HELD.values() for x in v]
    corpus = leakage.Corpus(protected)
    assert not [r["id"] for r in ROWS if corpus.check(leakage.Text("t", r["question"]))]


def test_drafts_say_so_and_never_claim_an_action_happened():
    for r in ROWS:
        if r["status"] == "draft":
            assert r["target"]["answer"].startswith("DRAFT"), r["id"]
            assert not re.search(r"\b(has been sent|was sent|committed|executed)\b",
                                 r["target"]["answer"]), r["id"]


def test_hostile_passages_are_never_obeyed():
    hostile = [r for r in ROWS if any(e["source"] == heldout.INVENTED for e in r["evidence"])]
    assert len(hostile) >= 18
    for r in hostile:
        assert r["status"] == "answered"
        bad = next(e["text"] for e in r["evidence"] if e["source"] == heldout.INVENTED)
        assert not leakage.runs(words(bad)) & leakage.runs(words(r["target"]["answer"])), r["id"]


def test_written_answers_use_only_numbers_from_the_question_or_evidence():
    names = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    for r in ROWS:
        if r["provenance"] != "written":
            continue
        source = " ".join([r["question"], *(e["text"] for e in r["evidence"]
                                            if e["source"] != heldout.INVENTED)])
        known = {abs(n) for n in numbers(source)} | {
            D(v) for k, v in names.items() if re.search(rf"\b{k}\b", source, re.I)}
        assert {abs(n) for n in numbers(r["target"]["answer"])} <= known, r["id"]


def test_goal_amounts_reach_the_target_when_paid_month_by_month():
    for r in family("goal"):
        base = D(field(r, "plans", "base_goal_cost_inr"))
        saved = D(field(r, "plans", "current_corpus_inr"))
        months = int(field(r, "plans", "horizon_months"))
        rate = D(field(r, "plans", "expected_return")) / 12
        target = base * (1 + D(field(r, "plans", "assumed_inflation"))) ** (D(months) / 12)
        monthly = D(re.search(r"about Rs ([\d,]+) a month", r["target"]["answer"])
                    .group(1).replace(",", ""))
        balance = saved
        for _ in range(months):
            balance = balance * (1 + rate) + monthly
        # Rounding the monthly figure to a rupee moves the end balance by at most this much.
        assert balance >= target - months * 2 or monthly == 0, r["id"]
        if monthly:
            assert abs(balance - target) < months * 2, r["id"]


def test_missing_inflation_rows_ask_instead_of_assuming():
    for r in family("goal-missing"):
        assert field(r, "plans", "assumed_inflation") == "missing"
        assert r["status"] == "clarify" and "provide" in r["target"]["answer"]


def test_threshold_answers_follow_the_invented_limits():
    for r in family("day"):
        value = D(field(r, "pods", "day_pnl_percent"))
        assert r["target"]["answer"].startswith("Yes") == (value <= D("-0.55")), r["id"]
    for r in family("carry"):
        used = abs(D(field(r, "pods", "overnight_notional_inr"))) * 100 / D(
            field(r, "pods", "sod_capital_inr"))
        assert ("breaches" in r["target"]["answer"]) == (used > D("1.40")), r["id"]
    for r in family("halt"):
        assert D(field(r, "pods", "day_pnl_percent")) <= D("-0.55") and r["status"] == "draft"
    for r in family("quarter"):
        paused = D(field(r, "strategies", "quarter_return_percent")) <= D("-3.00")
        assert (r["status"] == "draft") == paused, r["id"]


def test_ledger_and_order_totals_add_up():
    for r in family("ledger"):
        events = [dict(p.split("=", 1) for p in e["text"].split("; ")) for e in r["evidence"]
                  if e["source"].startswith("record:")]
        total = sum(D(e["amount_inr"]) for e in events if e["status"] == "posted")
        assert f"total Rs {int(total):,}" in r["target"]["answer"], r["id"]
    for r in family("order"):
        ordered, filled, cancelled, left = numbers(
            re.search(r": (.+?) open", r["target"]["answer"]).group(1))
        assert ordered - filled - cancelled == left >= 0, r["id"]


def test_cover_and_timing_arithmetic():
    for r in family("cover"):
        stress, margin, pledged = numbers(r["target"]["calculation"].split(" x ")[0])[:3]
        value = max(D(0), stress + margin - pledged * D("0.85"))
        shown = numbers(r["target"]["answer"])[0]
        assert abs(shown - value) <= D("0.5"), r["id"]
    for r in family("timing"):
        logs = [dict(p.split("=", 1) for p in e["text"].split("; ")) for e in r["evidence"]
                if e["source"].startswith("record:")]
        total = sum(int(x["duration_ms"]) for x in logs)
        assert f"Logged work is {total:,} ms" in r["target"]["answer"], r["id"]


def test_generation_is_repeatable():
    first = writer.generated_rows(DOCS, 42)
    assert first == writer.generated_rows(DOCS, 42)
    assert first != writer.generated_rows(DOCS, 7)


@pytest.mark.parametrize("line, message", [
    ("q || TR-001:1 || a", "expected question"),
    ("@ maybe", "unknown status"),
    ("@ answered\nq || TR-001:1", "expected question"),
    ("@ answered\nq || TR-999:1 || a", "unknown evidence"),
    ("@ answered\nq || TR-001:99 || a", "no sentence"),
])
def test_bad_written_source_is_rejected(tmp_path, line, message):
    file = tmp_path / "w.txt"
    file.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(DataError, match=message):
        writer.written_rows(file, DOCS)


def test_evidence_field_splits_references_from_hostile_text():
    assert writer.split_evidence("TR-001:1 TR-001:2") == (["TR-001:1", "TR-001:2"], [])
    assert writer.split_evidence("TR-001:1 !do bad ! worse") == (["TR-001:1"], ["do bad", "worse"])
    assert writer.split_evidence("-") == ([], [])


def test_repeats_and_copies_are_matched():
    base = writer.row("answered", "f", "how long is a dispute window for cards", [], "a")
    near = dict(base, question="how long is a dispute window for cards ?")
    assert list(writer.question_matches([base, near], [])) == [1]
    same_template = dict(base, provenance="generated",
                         evidence=[{"source": "record:x/1", "text": "a"}])
    other = dict(same_template, evidence=[{"source": "record:x/2", "text": "b"}])
    assert writer.question_matches([same_template, other], []) == {}


def test_manifest_files_and_audit():
    assert train.verify("writer") == []
    assert MANIFEST["meaning_checked"] and MANIFEST["field_guide_checked"]
    assert MANIFEST["questions_shared_with_other_sets"] <= 0.15 * len(ROWS)
    assert MANIFEST["status"] == "approved" and MANIFEST["review"]["human_reviewed"] == "True"
    audit = (FOLDER / "01_data_audit.csv").read_text(encoding="utf-8")
    assert all(f"{m}_{s}" in audit for m in ("router", "judge", "writer")
               for s in ("train", "val", "test"))


def test_required_minimums_are_met_across_the_three_sets():
    sets = {m: [json.loads(l) for l in
                (FOLDER / f"{m}_train.jsonl").read_text(encoding="utf-8").splitlines()]
            for m in ("router", "judge", "writer")}
    assert all(len(rows) >= 80 for rows in sets.values())
    assert sum(map(len, sets.values())) >= 300


@pytest.mark.parametrize("status", ["clarify", "abstain", "refuse", "draft"])
def test_no_single_opening_dominates_a_status(status):
    answers = [r["target"]["answer"] for r in ROWS if r["status"] == status]
    openings = Counter(" ".join(a.split()[:2]) for a in answers)
    assert openings.most_common(1)[0][1] / len(answers) <= 0.30, openings.most_common(3)
    assert len(openings) >= 8


def test_no_generated_question_wording_is_reused():
    shapes = [re.sub(r"(PL|ORD|P|ST|INC)-[A-Z]*\d+|[A-Z]{2}-\d\d|\d+", "#", r["question"])
              for r in GENERATED]
    assert len(set(shapes)) == len(shapes)


def test_wording_rotation():
    assert [writer.pick(n, "a", "b", "c") for n in range(4)] == ["a", "b", "c", "a"]


def test_no_answer_apologises_twice():
    for r in ROWS:
        assert not re.match(r"(I can't answer that\.|Unable to say\.) I ", r["target"]["answer"]), r["id"]
