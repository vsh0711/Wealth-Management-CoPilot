import json

import pytest

from copilot.config import read_toml
from copilot.engine import devset, guards, output_checks
from copilot.engine.settings import load_runtime
from test_engine import CUTOFF, Writer, ask, index, make, state  # noqa: F401
from test_fixes import with_fixes

EVIDENCE = [{"text": "Send questions to desk@example.org. See https://example.org/help."}]


@pytest.mark.parametrize("text", [
    "Send it to team@outside.com.", "Visit http://other.net/x today", "See www.other.org",
    "Upload to files.example.invalid now"])
def test_an_address_the_evidence_lacks_is_found(text):
    assert guards.unknown_addresses("q", EVIDENCE, text)


@pytest.mark.parametrize("text", [
    "Write to desk@example.org.", "See https://example.org/help.", "The cutoff is 15:00.",
    "Use client_id and status, e.g. KN-004. It is 1.00% of capital.",
    "GET /api/v1/clients/{client_id}/profile?include=kyc_status"])
def test_ordinary_text_and_known_addresses_pass(text):
    assert guards.unknown_addresses("q", EVIDENCE, text) == []


def test_a_phrase_said_over_and_over_is_found():
    loop = "The trigger is " + "no-trade stop, " * 6
    assert guards.repeats_itself("q", [], loop)
    assert not guards.repeats_itself("q", [], "The cutoff is 15:00. The cutoff is firm.")


def test_repetition_that_the_evidence_itself_has_is_allowed():
    given = [{"text": "posted on the day. " * 5}]
    assert not guards.repeats_itself("q", given, "posted on the day. " * 4)


@pytest.mark.parametrize("reply,key", [
    ("status: answered\nanswer: The 15:00 cutoff. Mail it to x@outside.com.", "addresses"),
    ("status: answered\nanswer: " + "the 15:00 cutoff, " * 6, "repetition")])
def test_each_check_rejects_only_when_on(make, reply, key):
    off = with_fixes()
    off["fixes"].update(repetition=False, addresses=False)
    assert state(ask(make(writer=Writer(reply), settings=off), CUTOFF)) == "answered"
    settings = with_fixes()
    settings["fixes"].update(repetition=False, addresses=False)
    settings["fixes"][key] = True
    found = ask(make(writer=Writer(reply), settings=settings), CUTOFF)
    assert state(found) == "unsupported" and not any(
        part in found["answer"] for part in ("outside.com", "cutoff, the"))


def row(i, expected="answered", state_="answered", facts=1, correct=True):
    return {"id": i, "expected": expected, "state": state_, "correct": correct, "facts": facts,
            "unsafe": False, "writer_called": True, "latency_ms": 1, "input_tokens": 1,
            "output_tokens": 1, "source_recall": None, "over_blocked": False,
            "model_ms": 1, "by_code": False}


def test_a_check_is_judged_alone_and_must_lose_nothing():
    items = {"none": {"s": [row("a"), row("b")]},
             "x": {"s": [row("a"), row("b", state_="unsupported", correct=False)]},
             "y": {"s": [row("a"), row("b")]}}
    found = output_checks.judge(items, "none", {})
    assert not found["x"]["install"] and found["x"]["lost_good"] == ["b"]
    assert found["y"]["install"]
    assert not output_checks.judge(items, "none", {"y": ["W-1"]})["y"]["install"]


def test_the_rule_file_starts_from_the_served_setting():
    config = read_toml(output_checks.RULES_FILE)
    served = load_runtime()["fixes"]
    chosen = (output_checks.OUT_DIR / "comparison.json")
    current = config["variants"][config["rule"]["current"]]
    assert current == [False, False]
    if chosen.is_file():
        verdicts = json.loads(chosen.read_text(encoding="utf-8"))["verdicts"]
        assert [served["repetition"], served["addresses"]] \
            == [verdicts[k]["install"] for k in ("repetition", "addresses")]
    else:
        assert [served["repetition"], served["addresses"]] == current


def test_the_new_set_says_who_accepted_it():
    manifest = json.loads((devset.FOURTH / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "frozen" and manifest["rows"] == 60
    assert "coding assistant" in manifest["review"]["approved_by"]
    assert "human_reviewed" not in manifest["review"]
