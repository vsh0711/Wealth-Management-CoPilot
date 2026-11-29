"""The two switches that decline before the writer, and the rule that chooses between them."""

import copy
from types import SimpleNamespace

import pytest

from copilot.engine import abstaining, abstention
from test_engine import CUTOFF, SETTINGS, Judge, ask, index, make, state  # noqa: F401


def passage(label="sufficient", confidence=0.6, text="The cutoff is 15:00 on business days"):
    return SimpleNamespace(label=label, confidence=confidence,
                           hit=SimpleNamespace(title="Redemption policy", text=text))


def test_both_switches_are_off_at_zero():
    assert abstention.reason("anything", [], set(), 0, 0) is None


def test_a_sure_passage_is_needed():
    assert abstention.reason("q", [passage(confidence=0.49)], set(), 0.5, 0)
    assert abstention.reason("q", [passage("partial", 0.9)], set(), 0.5, 0)
    assert abstention.reason("q", [passage(confidence=0.5)], set(), 0.5, 0) is None


def test_word_cover_counts_content_words_found_in_the_passages():
    shown = [passage()]
    assert abstention.covered("What is the cutoff on business days?", shown, set()) == 1
    assert abstention.covered("What is the brokerage cutoff?", shown, set()) == 0.5
    assert abstention.reason("brokerage fee cutoff", shown, set(), 0, 0.5)
    # A question with no English content word is not declined by this switch.
    assert abstention.reason("शुल्क कितना है?", shown, set(), 0, 0.5) is None


@pytest.mark.parametrize("switch", ["sure_passage", "word_cover"])
def test_the_engine_declines_only_when_a_switch_is_on(make, switch):  # noqa: F811
    asked = "Zebra giraffe penguin walrus: what is the cutoff?"
    assert state(ask(make(judge=Judge("partial")), asked)) == "answered"
    settings = copy.deepcopy(SETTINGS)
    settings["fixes"][switch] = 0.5
    found = ask(make(judge=Judge("partial"), settings=settings), asked)
    assert state(found) == "abstain" and found["decision"]["route"] == "retrieval"
    # A named record is never declined by these switches.
    named = ask(make(judge=Judge("partial"), settings=settings),
                "For plan PL-101, show the target corpus and funding gap.")
    assert state(named) != "abstain"


def measured(held, good, answers, unsafe=0):
    return {"held_right": held, "fully_good": good, "answers_fully_good": answers,
            "unsafe": unsafe}


def test_the_rule_keeps_the_served_app_unless_every_condition_holds():
    on = abstaining.variants({"sure_passage": [0.5], "word_cover": [0.2]})
    assert set(on) == {"all off", "sure_passage 0.5", "word_cover 0.2",
                       "sure_passage 0.5 + word_cover 0.2"}
    rule = {"max_answers_lost": 1, "min_extra_held": 3}
    off = {"tune": measured(5, 20, 15), "check": measured(5, 20, 15),
           "earlier": {"a": measured(5, 40, 30)}}
    good = {"tune": measured(9, 23, 14), "check": measured(8, 22, 14),
            "earlier": {"a": measured(6, 40, 29)}}
    costly = {**good, "tune": measured(15, 22, 7)}  # loses too many answers
    results = {"all off": off, "sure_passage 0.5": good, "word_cover 0.2": costly,
               "sure_passage 0.5 + word_cover 0.2": off}
    assert abstaining.choose(results, on, rule)["use"] == "sure_passage 0.5"
    results["sure_passage 0.5"] = {**good, "check": measured(7, 22, 14)}
    found = abstaining.choose(results, on, rule)
    assert found["use"] == "all off" and found["chosen_on_tune"] == "sure_passage 0.5"
    results["sure_passage 0.5"] = {**good, "earlier": {"a": measured(9, 39, 29)}}
    assert abstaining.choose(results, on, rule)["use"] == "all off"
