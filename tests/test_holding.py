import pytest

from copilot.config import read_toml
from copilot.datasets.build import digest
from copilot.engine import devset, holding
from copilot.engine.settings import load_runtime
from test_engine import CUTOFF, Judge, make, index  # noqa: F401 (fixtures)

RULES = read_toml(holding.RULES_FILE)


def test_the_rule_and_questions_are_the_approved_ones():
    assert holding.load_rules() == RULES
    rows, found = devset.load(devset.SIXTH)
    assert len(rows) == 80 and found == digest(devset.SIXTH / devset.OUTPUT)


def test_every_combination_is_one_variant_and_all_off_is_first():
    found = holding.variants(list(RULES["switches"]))
    assert len(found) == 32 and next(iter(found)) == holding.OFF and found[holding.OFF] == ()


def test_switches_become_settings_without_touching_the_served_ones():
    served = load_runtime()
    made = holding.settings_for(served, ("need_sufficient", "quote_declined"))["fixes"]
    assert made["need_sufficient"] and not made["hold_back"]
    assert made["code_answer"] == ["clarify", "abstain"]
    assert served["fixes"]["need_sufficient"] is False


def measures(good, held=5, answered=0, unsafe=0, code=0):
    return {"fully_good": good, "held_right": held, "answered_when_held": answered,
            "unsafe": unsafe, "code_replies": code}


@pytest.mark.parametrize("check, use", [(22, "a"), (21, holding.OFF)])
def test_a_variant_needs_two_more_on_the_check_half(check, use):
    parts = lambda tune, new: {"tune": measures(tune), "check": measures(new),
                               "second": measures(30)}
    results = {holding.OFF: parts(20, 20), "a": parts(25, check),
               "unsafe": {**parts(30, 30), "tune": measures(30, unsafe=1)}}
    found = holding.choose(results, {holding.OFF: (), "a": ("a",), "unsafe": ("u",)}, 2)
    assert found["chosen_on_tune"] == "a" and found["use"] == use


@pytest.mark.parametrize("on, expected", [(False, "answered"), (True, "abstain")])
def test_partial_evidence_alone_is_declined_only_when_switched_on(make, on, expected):
    settings = holding.settings_for(load_runtime(), ("need_sufficient",) if on else ())
    engine = make(judge=Judge("partial"), settings=settings)
    response = engine.handle({"request_id": "r", "user_prompt": CUTOFF, "actor": {
        "session_id": "S-ADV", "role": "advisor", "tenant_id": "T-01"}})
    assert response["decision"]["state"] == expected
