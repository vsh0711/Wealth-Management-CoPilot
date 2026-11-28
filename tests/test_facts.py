"""Code-written figures, and the rule that writer targets use only figures they are shown."""

import json
from decimal import Decimal

import pytest

from copilot.datasets import heldout, train, validate
from copilot.domain.errors import DataError, DomainError
from copilot.retrieval.documents import load_corpus


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.mark.parametrize("reference, expected", [
    ("computed:target:PL-101", "1,200,000 x 1.05^5 = 1,531,538"),
    ("computed:projected:PL-101", "250,000 x (1 + 0.09/12)^60 = 391,420"),
    ("computed:monthly:PL-101", "1,140,118 divided by 75.424 = 15,116"),
    ("computed:ledger:PL-101", "10,000 + 15,000 + 12,000 = Rs 37,000"),
    ("computed:carry:POS-104@1.00/KN-009", "1.10% of capital, which is above the 1.00% ceiling"),
    ("computed:day:P-BETA@-0.40/KN-009", "-0.40% loss stop in KN-009 is not reached"),
    ("computed:day:P-ALPHA@-0.40/KN-009", "-0.40% loss stop in KN-009 is reached"),
    ("computed:order:ORD-008", "filled 40 + 30 = 70; cancelled 30; open 0"),
    ("computed:timing:INC-P09", "unexplained 2,270 ms"),
    ("computed:effective:KN-004", "KN-004 applies from 2026-10-10"),
])
def test_figures_match_the_hand_worked_values(reference, expected, corpus, data):
    text = heldout.resolve(reference, corpus, data)
    assert text.startswith("Computed by code") and expected in text


@pytest.mark.parametrize("reference", [
    "computed:carry:POS-104", "computed:nonsense:PL-101", "computed:effective:KN-999",
    "computed:monthly:PL-999",
])
def test_bad_computed_references_are_refused(reference, corpus, data):
    with pytest.raises((DataError, DomainError)):
        heldout.resolve(reference, corpus, data)


def row(question, evidence, answer, calculation=""):
    return {"question": question, "evidence": [{"text": evidence}],
            "target": {"answer": answer, "assumptions": "", "calculation": calculation}}


def test_unsupported_numbers_ignore_identifiers_and_commas():
    shown = row("PL-101?", "KN-001 says 1200000 over 60 months", "PL-101: Rs 1,200,000 in 60 months.")
    assert validate.unsupported_numbers(shown) == []
    assert validate.unsupported_numbers(
        row("q", "base 1200000", "Rs 1,531,538", "x 1.05")) == ["1.05", "1531538"]
    assert validate.numbers("-0.40% and 0.4") == {Decimal("0.40")}


@pytest.mark.parametrize("path", [
    train.TRAIN_DIR / "writer_train.jsonl",
    *(heldout.HELDOUT_DIR / f"writer_{s}.jsonl" for s in heldout.SPLITS),
])
def test_every_writer_target_uses_only_figures_it_is_shown(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert not {r["id"]: m for r in rows if (m := validate.unsupported_numbers(r))}


def test_a_target_with_an_unshown_figure_fails_validation(data):
    rows = heldout.load_rows()
    target = next(r for r in rows["writer"]
                  if any(e["source"].startswith("computed:") for e in r["evidence"]))
    target["evidence"] = [e for e in target["evidence"]
                          if not e["source"].startswith("computed:")]
    assert any("evidence lacks" in p
               for p in validate.validate(rows, heldout.load_labels(), data))
