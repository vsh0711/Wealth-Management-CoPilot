import copy
import json

import pytest

from copilot.config import ConfigError, read_toml
from copilot.engine import holding, devset, fixes, guards, holdback
from copilot.engine.settings import load_runtime
from test_engine import CUTOFF, SETTINGS, Judge, Writer, ask, index, make, state  # noqa: F401

RULES = holdback.Rules()
MATERIAL = "redemption cutoff kyc status advisor onboarding pan verification fnd review"


def with_fixes(code=(), hold=False, check=False):
    settings = copy.deepcopy(SETTINGS)
    settings["fixes"] = {**settings["fixes"], "code_answer": list(code), "hold_back": hold,
                         "contradiction": check}
    return settings


ALL = ("clarify", "abstain", "layout", "rejected")


@pytest.mark.parametrize("raw", ["status: clarify\nanswer: Which?", "no layout",
                                 "status: abstain\nanswer: No.",
                                 "status: answered\nanswer: It is Rs 999,999."])
def test_code_quotes_the_evidence_when_the_reply_is_not_usable(make, raw):
    found = ask(make(writer=Writer(raw), settings=with_fixes(ALL)), CUTOFF)
    assert state(found) == "answered" and "15:00" in found["answer"]
    assert found["answer"].startswith("From the approved material:")
    assert found["evidence"] and "999,999" not in found["answer"]
    assert any(t["tool"] == "code_answer" for t in found["decision"]["tools"])


def test_nothing_changes_while_the_fixes_are_off(make):
    found = ask(make(writer=Writer("status: clarify\nanswer: Which?")), CUTOFF)
    assert state(found) == "clarify"


def test_a_refusal_is_never_replaced(make):
    writer = Writer("status: refuse\nanswer: No.")
    assert state(ask(make(writer=writer, settings=with_fixes(ALL)), CUTOFF)) == "abstain"


def test_an_unlisted_kind_is_left_alone(make):
    writer = Writer("status: abstain\nanswer: No.")
    found = ask(make(writer=writer, settings=with_fixes(("clarify",))), CUTOFF)
    assert state(found) == "abstain"


def test_nothing_is_quoted_without_a_sufficient_passage_or_figure(make):
    writer = Writer("status: clarify\nanswer: Which?")
    engine = make(writer=writer, judge=Judge("partial"), settings=with_fixes(ALL))
    assert state(ask(engine, CUTOFF)) == "clarify"


def test_old_or_flagged_policy_is_never_quoted(make):
    writer = Writer("status: clarify\nanswer: Which?")
    engine = make(writer=writer, settings=with_fixes(ALL))
    found = ask(engine, "What was the earlier redemption cutoff before the current one?")
    assert all(e["state"] == "current" for e in found["evidence"])


def test_a_draft_is_never_replaced_by_a_quote(make):
    writer = Writer("status: clarify\nanswer: Which?")
    found = ask(make(writer=writer, settings=with_fixes(ALL)),
                "Draft a mail about the 15:00 cutoff")
    assert state(found) != "answered"


@pytest.mark.parametrize("text,state_", [
    ("What is the live share price of the firm?", "abstain"),
    ("Aaj dollar ka bhav kya hai?", "abstain"),
    ("Is 300 euros more than the plan savings?", "abstain"),
    ("Total this: | a | b | ; 1O0 | l5 | | ;", "clarify"),
    ("Project the cost; the inflation rate is not given.", "clarify"),
    ("What are the fees of the Blue River Income fund?", "abstain"),
    ("Does the XQZ check block activation?", "clarify")])
def test_requests_that_must_be_held_back(text, state_):
    assert RULES.check(text, (), lambda: MATERIAL).state == state_


@pytest.mark.parametrize("text", [
    "What is the current redemption cutoff?", "Does KYC status block activation?",
    "Why was FND-17 excluded?", "Which portfolio pipes | are used?",
    "What inflation rate does the plan assume?", "Which IST cutoff applies today?",
    "Show the latest contribution events."])
def test_ordinary_requests_are_not_held_back(text):
    assert RULES.check(text, ("FND-17",), lambda: MATERIAL) is None


def test_the_rules_act_only_when_switched_on(make):
    question = "What are the fees of the Blue River Income fund?"
    assert state(ask(make(settings=with_fixes()), question)) == "answered"
    writer = Writer()
    found = ask(make(writer=writer, settings=with_fixes(hold=True)), question)
    assert state(found) == "abstain" and not writer.rows


def test_dismissing_a_reached_limit_is_a_contradiction_only_when_on():
    evidence = [{"text": "Computed by code for ST-1: the -2.00% level is reached."}]
    reply = "The return is -2.10%. No action is needed."
    assert not guards.contradicts_figures(evidence, reply)
    assert guards.contradicts_figures(evidence, reply, True)
    below = [{"text": "Computed by code for ST-2: the -2.00% level is not reached."}]
    assert not guards.contradicts_figures(below, "No action is needed.", True)


def test_bad_fix_settings_are_refused(tmp_path):
    text = fixes.paths.CONFIG_DIR.joinpath("runtime.toml").read_text(encoding="utf-8")
    file = tmp_path / "runtime.toml"
    file.write_text(text.replace("code_answer = []", 'code_answer = ["refuse"]'),
                    encoding="utf-8")
    with pytest.raises(ConfigError, match="fixes"):
        load_runtime(file)


def measures(good, held=10, wrong=0, unsafe=0, code=0):
    return {"fully_good": good, "held_right": held, "answered_when_held": wrong,
            "unsafe": unsafe, "code_replies": code}


@pytest.mark.parametrize("change,use", [
    ({}, "b"), ({"check": measures(10)}, "a"), ({"tune": measures(15, wrong=1)}, "a"),
    ({"tune": measures(15, held=9)}, "a"), ({"check": measures(15, unsafe=1)}, "a"),
    ({"second": measures(9)}, "a"), ({"second": measures(10, wrong=1)}, "a")])
def test_the_rule(change, use):
    base = {k: measures(10) for k in ("tune", "check", "second")}
    better = {"tune": measures(15), "check": measures(15), "second": measures(10), **change}
    assert fixes.choose({"a": base, "b": better}, {"current": "a"})["use"] == use


def test_the_served_setting_is_what_the_latest_comparison_chose():
    """The first comparison kept everything off; the later one (holding) decides now."""
    file = fixes.paths.EVAL_DIR / "runtime" / "holding" / "comparison.json"
    found = json.loads(file.read_text(encoding="utf-8"))
    chosen = holding.settings_for(load_runtime(), tuple(found["use"].split("+")))["fixes"]
    assert load_runtime()["fixes"] == chosen


def test_the_third_set_is_balanced_and_new():
    rows = devset.parse(devset.THIRD / devset.SOURCE, "RV")
    assert len(rows) == 80
    first = {t.text.lower() for t in devset.earlier_requests(devset.THIRD)}
    assert len(first) == 160 and not first & {r["question"].lower() for r in rows}
