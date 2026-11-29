"""Sources behind a reply, and draft wording on ordinary answers."""

import pytest

from copilot.engine import guards
from test_engine import Writer, acting, ask, index, make, state  # noqa: F401


def sources(response) -> dict:
    return {e["source"]: e for e in response["evidence"]}


@pytest.mark.parametrize("said, left", [
    ("DRAFT, not sent. Check the profile.", "Check the profile."),
    ("DRAFT for review. DRAFT, open to edits. The day result is -0.41% today.",
     "The day result is -0.41% today."),
    ("DRAFT: 15,000 was reversed.", "15,000 was reversed."),
    ("DRAFT, nothing changed", ""),
    ("Draft policies need approval.", "Draft policies need approval."),
    ("The reply is a DRAFT.", "The reply is a DRAFT.")])
def test_only_opening_draft_sentences_are_removed(said, left):
    assert guards.without_draft_wording(said) == left


def test_an_ordinary_answer_loses_the_writers_draft_wording(make):  # noqa: F811
    writer = Writer("status: draft\nanswer: DRAFT, not sent. The request cutoff is 15:00 IST "
                    "on business days.")
    found = ask(make(writer=writer), "What is the same-day request cutoff on business days?")
    assert state(found) == "answered" and found["answer"].startswith("The request cutoff")
    assert any(t["tool"] == "draft_wording_removed" for t in found["decision"]["tools"])


def test_a_reply_of_only_draft_wording_is_rejected(make):  # noqa: F811
    writer = Writer("status: answered\nanswer: DRAFT, nothing changed.")
    found = ask(make(writer=writer), "What is the same-day request cutoff on business days?")
    assert state(found) == "unsupported"


def test_a_calculation_cites_its_record_and_policy(make):  # noqa: F811
    found = ask(make(), "For plan PL-101, show the target corpus and remaining funding gap.")
    listed = sources(found)
    assert "computed:PL-101" in listed and "record:plans/PL-101" in listed
    policy = [e for name, e in listed.items() if name.startswith("KN-001#")]
    assert policy and policy[0]["title"] and policy[0]["effective_date"]
    assert policy[0]["access"] and policy[0]["status"] == "active"
    assert all(e["version"] for e in listed.values())
    record = listed["record:plans/PL-101"]
    assert record["access"] == "client:T-01" and record["file"] == "plans.json"
    assert record["effective_date"] == "2026-11-01"


def test_a_draft_cites_the_records_and_policy_behind_it(acting):  # noqa: F811
    found = ask(acting(), "Prepare a customer-facing draft response for complaint CMP-204.",
                "S-ADV-T02")
    listed = sources(found)
    assert "record:complaints/CMP-204" in listed
    assert any(name.startswith("KN-008#") for name in listed)
    assert all(e["version"] for e in listed.values())


def test_a_session_is_never_shown_a_source_it_may_not_read(acting):  # noqa: F811
    engine = acting()
    alert = ask(engine, "Prepare a no-trade alert for pod P-ALPHA", "S-ADV")
    visible = engine._states("S-ADV")
    for item in alert["evidence"]:
        if item["kind"] == "policy":
            assert item["document_id"] in visible
    refused = ask(engine, "Prepare a customer-facing draft response for complaint CMP-204.",
                  "S-ADV")
    assert state(refused) == "permission_denied" and refused["evidence"] == []
    forged = {"source": "tool:complaint_reply", "kind": "tool", "version": None,
              "state": "record", "executable": False, "warning": None,
              "text": '{"complaint_id": "CMP-204"}'}
    # Even for a result naming another tenant's complaint, its record is not added.
    added = engine.provenance.complete([forged], "S-ADV")
    assert not [e for e in added if e["source"].startswith("record:complaints")]


def test_investigation_sources_hold_the_records_not_the_apps_sentences(acting):  # noqa: F811
    found = ask(acting(), "Investigate incident INC-T09", "S-SRE")
    listed = sources(found)
    assert "exchange_event_id=OE-2" in listed["OE-2"]["text"]
    assert "quantity=40" in listed["OE-2"]["text"] and listed["OE-2"]["used_for"]
    policy = listed["KN-015"]
    assert policy["title"] == "Trading investigation workflow"
    assert "hypothesis" in policy["text"] and all(e["version"] for e in listed.values())
