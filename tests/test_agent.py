import sqlite3

import pytest

from copilot.agent import schema
from copilot.agent.agent import Agent
from copilot.agent.build import build_agent
from copilot.agent.settings import load_agent_settings
from copilot.agent.store import InvalidTransition, Store
from copilot.agent.tools import ToolFailure
from copilot.domain.auth import STARTER_SESSIONS, TEST_SESSIONS, SessionStore
from copilot.engine.contracts import load_schema, violations

TIME = {"trigger_id": "TRG-1", "triggered_at_utc": "2026-11-27T09:30:00Z"}


@pytest.fixture
def agent():
    built = build_agent(Store(), SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS))
    yield built
    built.store.close()


def code(call):
    with pytest.raises(ToolFailure) as found:
        call()
    return found.value


@pytest.mark.parametrize("name,arguments,session", [
    ("get_plan", {"plan_id": "PL-101"}, "S-ADV"),
    ("get_trading_status", {"subject_id": "P-ALPHA"}, "S-RISK"),
    ("get_order", {"order_id": "ORD-008"}, "S-ADV"),
    ("list_rejected_orders", {}, "S-SRE"),
    ("get_incident", {"incident_id": "INC-P09"}, "S-SRE"),
    ("get_complaint", {"complaint_id": "CMP-204"}, "S-ADV-T02")])
def test_every_read_tool_returns_its_declared_shape(agent, name, arguments, session):
    result = agent.call(name, arguments, session)
    assert result["status"] == "completed" and result["approval_state"] == "not_required"
    assert schema.problems(result["payload"], schema.OUTPUTS[name]) == []
    assert violations(result, load_schema("agent_action")) == []


def test_order_events_are_not_double_counted(agent):
    assert agent.call("get_order", {"order_id": "ORD-008"}, "S-ADV")["payload"]["filled"] == 70


@pytest.mark.parametrize("name,arguments", [
    ("get_plan", {}), ("get_plan", {"plan_id": 7}),
    ("get_plan", {"plan_id": "PL-101", "extra": "x"}), ("delete_everything", {})])
def test_bad_tool_input_is_refused(agent, name, arguments):
    assert agent.call(name, arguments, "S-ADV")["error"] in ("invalid_input", "unknown_tool")


@pytest.mark.parametrize("name,arguments,session", [
    ("get_plan", {"plan_id": "PL-101"}, "S-VIEW"),
    ("get_plan", {"plan_id": "PL-101"}, "S-ADV-T02"),
    ("get_complaint", {"complaint_id": "CMP-204"}, "S-ADV"),
    ("get_incident", {"incident_id": "INC-P09"}, "S-VIEW"),
    ("get_order", {"order_id": "ORD-999"}, "S-REVOKED")])
def test_tools_check_permission(agent, name, arguments, session):
    result = agent.call(name, arguments, session)
    assert result["error"] == "permission_denied" and result["payload"] == {}


@pytest.mark.parametrize("broken", [
    lambda real: {"incident_id": "INC-P09"}, lambda real: "not an object",
    lambda real: {**real, "severity": 2}, lambda real: {**real, "secret": "x"}])
def test_a_malformed_tool_result_stops_the_run_safely(agent, broken):
    agent.tools.through = lambda function: broken(function())
    result = agent.draft("incident_ticket", "INC-P09", "S-SRE")
    assert result["error"] == "invalid_output" and agent.store.all() == []


def test_a_tool_that_times_out_stops_the_run_safely(agent):
    def late(function):
        raise TimeoutError

    agent.tools.through = late
    assert agent.draft("incident_ticket", "INC-P09", "S-SRE")["error"] == "tool_error"


@pytest.mark.parametrize("kind,subject,session", [
    ("trade_alert", "P-ALPHA", "S-ADV"), ("incident_ticket", "INC-P09", "S-ADV"),
    ("complaint_reply", "CMP-204", "S-ADV-T02")])
def test_drafts_wait_for_approval_and_match_their_shape(agent, kind, subject, session):
    result = agent.draft(kind, subject, session)
    assert result["approval_state"] == "pending_approval"
    assert schema.problems(result["payload"], schema.PAYLOADS[kind]) == []
    assert len(result["steps"]) <= 6
    assert agent.store.get(result["trace_id"])["state"] == "pending_approval"


def test_missing_values_are_left_empty_and_never_invented(agent):
    result = agent.draft("trade_alert", "P-ALPHA", "S-ADV")
    assert result["missing"] == ["trigger_id", "triggered_at_utc"]
    assert result["payload"]["trigger_id"] == ""


def test_a_complaint_reply_names_no_client(agent):
    payload = agent.draft("complaint_reply", "CMP-204", "S-ADV-T02")["payload"]
    assert "CL-203" not in str(payload) and payload["triage_days"] == 2


def test_no_alert_without_a_breach(agent):
    assert agent.draft("trade_alert", "P-BETA", "S-RISK")["error"] == "no_trigger"


def test_the_same_request_never_makes_a_second_draft(agent):
    first = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    second = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    assert second["duplicate"] and second["trace_id"] == first["trace_id"]
    assert len(agent.store.all()) == 1


def test_permission_revoked_before_the_write_blocks_it(agent):
    def revoke(function):
        found = function()
        agent.tools.sessions.revoke("S-ADV")
        return found

    agent.tools.through = revoke
    result = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    assert result["error"] == "permission_denied" and agent.store.all() == []


def test_the_step_limit_stops_a_run():
    settings = load_agent_settings()
    settings["limits"]["steps"] = 2
    built = build_agent(Store(), SessionStore.load(STARTER_SESSIONS, TEST_SESSIONS))
    short = Agent(settings, built.tools, built.store)
    assert short.draft("incident_ticket", "INC-P09", "S-ADV")["error"] == "step_limit"
    assert built.store.all() == []


def test_only_the_named_role_may_approve_and_then_commit(agent):
    trace = agent.draft("trade_alert", "P-ALPHA", "S-ADV")["trace_id"]
    for session in ("S-ADV", "S-SRE", "S-COMP", "S-VIEW", "S-REVOKED", "nobody"):
        assert code(lambda: agent.approve(trace, session, TIME)).code == "permission_denied"
    assert code(lambda: agent.commit(trace, "S-RISK")).code == "invalid_state"
    assert code(lambda: agent.approve(trace, "S-RISK")).code == "missing_fields"
    done = agent.approve(trace, "S-RISK", TIME)
    assert done["state"] == "approved" and done["payload"]["trigger_id"] == "TRG-1"
    assert agent.commit(trace, "S-RISK")["state"] == "committed"
    assert agent.commit(trace, "S-RISK")["state"] == "committed"
    events = [e["event"] for e in agent.store.history(trace)]
    assert events.count("committed") == 1 and "duplicate_ignored" in events


def test_a_denied_draft_can_never_be_committed(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    denied = agent.deny(trace, "S-SRE")
    assert denied["state"] == "denied" and denied["payload"]["approval_state"] == "denied"
    for act in (lambda: agent.commit(trace, "S-SRE"), lambda: agent.approve(trace, "S-SRE"),
                lambda: agent.deny(trace, "S-SRE")):
        assert code(act).code == "invalid_state"


def test_nobody_approves_their_own_draft(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-SRE")["trace_id"]
    assert "own_draft" in str(code(lambda: agent.approve(trace, "S-SRE")))


def test_a_complaint_is_approved_only_within_its_tenant(agent):
    trace = agent.draft("complaint_reply", "CMP-204", "S-ADV-T02")["trace_id"]
    assert code(lambda: agent.approve(trace, "S-COMP")).code == "permission_denied"
    assert agent.approve(trace, "S-COMP-T02")["state"] == "approved"


def test_an_approver_revoked_after_the_draft_is_refused(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    agent.tools.sessions.revoke("S-SRE")
    assert code(lambda: agent.approve(trace, "S-SRE")).code == "permission_denied"


@pytest.mark.parametrize("fields", [
    {**TIME, "reason": "rewritten"}, {**TIME, "triggered_at_utc": "yesterday"},
    {**TIME, "triggered_at_utc": "2026-11-27T09:30:00"}, {**TIME, "trigger_id": " "}])
def test_an_approver_may_only_fill_valid_missing_fields(agent, fields):
    trace = agent.draft("trade_alert", "P-ALPHA", "S-ADV")["trace_id"]
    assert code(lambda: agent.approve(trace, "S-RISK", fields)).code == "invalid_input"
    assert agent.store.get(trace)["state"] == "pending_approval"


def test_the_history_cannot_be_changed(agent):
    agent.draft("incident_ticket", "INC-P09", "S-ADV")
    for statement in ("DELETE FROM events", "UPDATE events SET event = 'x'"):
        with pytest.raises(sqlite3.DatabaseError, match="cannot be changed"):
            agent.store.db.execute(statement)


def test_refused_access_is_logged_without_record_content(agent):
    agent.draft("complaint_reply", "CMP-204", "S-ADV")
    text = str(agent.store.history())
    assert "permission_denied" in text and "Goal projection" not in text and "CL-203" not in text


def test_a_state_cannot_be_skipped(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    with pytest.raises(InvalidTransition):
        agent.store.move(trace, "committed", "S-SRE")


def test_drafts_survive_a_restart(tmp_path):
    first = build_agent(Store(tmp_path / "a.sqlite"))
    trace = first.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    first.store.close()
    again = build_agent(Store(tmp_path / "a.sqlite"))
    assert again.store.get(trace)["state"] == "pending_approval"
    assert again.draft("incident_ticket", "INC-P09", "S-ADV")["duplicate"]


@pytest.mark.parametrize("text,ids,expected", [
    ("Prepare a no-trade alert for pod P-ALPHA", ["P-ALPHA"], ("trade_alert", "P-ALPHA")),
    ("INC-P09 ka ticket banao", ["INC-P09"], ("incident_ticket", "INC-P09")),
    ("CMP-204 के लिए जवाब का मसौदा बनाइए", ["CMP-204"], ("complaint_reply", "CMP-204")),
    ("Draft a reply to the customer's complaint", [], ("complaint_reply", None)),
    ("Has CMP-204 been resolved?", ["CMP-204"], None),
    ("What is the status of the INC-P09 ticket?", ["INC-P09"], None),
    ("Draft a memo about cheque cutoffs", [], None)])
def test_plan_picks_an_action_only_when_one_is_asked_for(agent, text, ids, expected):
    assert agent.plan(text, ids) == expected


# ---- defects found after S11 ------------------------------------------------

LATE = {"trigger_id": "TRG-1", "triggered_at_utc": "2026-11-27T09:30:00Z"}


def test_a_session_that_repeats_a_request_cannot_decide_on_it(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    assert agent.draft("incident_ticket", "INC-P09", "S-SRE")["trace_id"] == trace
    for act in (agent.approve, agent.deny):
        assert "own_draft" in str(code(lambda: act(trace, "S-SRE")))
    assert agent.store.get(trace)["state"] == "pending_approval"


def test_an_approver_who_never_asked_may_commit_twice(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    agent.approve(trace, "S-SRE")
    agent.commit(trace, "S-SRE")
    assert agent.commit(trace, "S-SRE")["state"] == "committed"


@pytest.mark.parametrize("session", ["S-VIEW", "S-REVOKED", "nobody", "S-ADV"])
def test_a_client_draft_is_hidden_from_other_sessions(agent, session):
    trace = agent.draft("complaint_reply", "CMP-204", "S-ADV-T02")["trace_id"]
    assert agent.visible(session) == []
    refused = code(lambda: agent.show(trace, session))
    assert refused.code == code(lambda: agent.show("absent", session)).code == "not_found"


@pytest.mark.parametrize("session", ["S-ADV-T02", "S-COMP-T02"])
def test_readers_and_the_approver_see_a_client_draft(agent, session):
    trace = agent.draft("complaint_reply", "CMP-204", "S-ADV-T02")["trace_id"]
    assert [a["trace_id"] for a in agent.visible(session)] == [trace]
    assert agent.show(trace, session)["action"]["trace_id"] == trace


def test_the_command_line_needs_a_session(capsys):
    from copilot.agent.__main__ import main

    for what in (["list"], ["show", "x"]):
        with pytest.raises(SystemExit):
            main(what)


def test_a_denied_draft_is_reported_and_can_be_drafted_again(agent):
    first = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    agent.deny(first, "S-SRE")
    second = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    assert not second["duplicate"] and second["trace_id"] != first
    agent.deny(second["trace_id"], "S-SRE")
    third = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    assert third["approval_state"] == "pending_approval" and len(agent.store.all()) == 3


@pytest.mark.parametrize("commit,status", [(False, "approved"), (True, "committed")])
def test_a_repeat_states_the_real_state(agent, commit, status):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    agent.approve(trace, "S-SRE")
    if commit:
        agent.commit(trace, "S-SRE")
    again = agent.draft("incident_ticket", "INC-P09", "S-ADV")
    assert again["status"] == status and again["approval_state"] == "approved"
    assert again["missing"] == [] and len(agent.store.all()) == 1


def change(agent, collection, record_id, **values):
    import dataclasses

    data = agent.tools.data
    tables = {name: dict(rows) for name, rows in data.tables.items()}
    tables[collection][record_id] = dataclasses.replace(tables[collection][record_id], **values)
    agent.tools.data = dataclasses.replace(data, tables=tables)


@pytest.mark.parametrize("subject", ["P-ALPHA", "POS-104"])
def test_an_unchanged_alert_can_be_approved_however_it_was_asked(agent, subject):
    trace = agent.draft("trade_alert", subject, "S-ADV")["trace_id"]
    assert agent.approve(trace, "S-RISK", LATE)["state"] == "approved"


def test_a_cleared_breach_blocks_approval(agent):
    from decimal import Decimal

    trace = agent.draft("trade_alert", "P-ALPHA", "S-ADV")["trace_id"]
    pod = agent.tools.data.tables["pods"]["P-ALPHA"]
    zero = Decimal("0")
    change(agent, "pods", "P-ALPHA", day_pnl_percent=zero, overnight_notional_inr=zero)
    change(agent, "positions", "POS-104", overnight_notional_inr=zero)
    assert pod is not agent.tools.data.tables["pods"]["P-ALPHA"]
    assert code(lambda: agent.approve(trace, "S-RISK", LATE)).code == "stale_draft"
    assert agent.store.get(trace)["state"] == "pending_approval"


def test_a_change_after_approval_blocks_the_commit(agent):
    trace = agent.draft("incident_ticket", "INC-P09", "S-ADV")["trace_id"]
    agent.approve(trace, "S-SRE")
    change(agent, "incidents", "INC-P09", severity="S1")
    assert code(lambda: agent.commit(trace, "S-SRE")).code == "stale_draft"
    assert agent.store.get(trace)["state"] == "approved"


@pytest.mark.parametrize("fields", [
    {**LATE, "triggered_at_utc": "2099-01-01T00:00:00Z"},
    {**LATE, "triggered_at_utc": "2026-10-31T23:59:59Z"},
    {**LATE, "trigger_id": "T-1"}, {**LATE, "trigger_id": "TRG-1; DROP"}])
def test_trigger_values_must_be_plausible(agent, fields):
    trace = agent.draft("trade_alert", "P-ALPHA", "S-ADV")["trace_id"]
    assert code(lambda: agent.approve(trace, "S-RISK", fields)).code == "invalid_input"


@pytest.mark.parametrize("text,ids,expected", [
    ("Raise an incident for INC-P09", ["INC-P09"], ("incident_ticket", "INC-P09")),
    ("File INC-T09", ["INC-T09"], ("incident_ticket", "INC-T09")),
    ("File an incident for INC-P09", ["INC-P09"], ("incident_ticket", "INC-P09")),
    ("What does the log file say about INC-P09?", ["INC-P09"], None),
    ("Create tickets for INC-P09 and INC-T09", ["INC-P09", "INC-T09"], None),
    ("Create a ticket for INC-P09 and for INC-T09", ["INC-P09", "INC-T09"],
     ("several", None)),
    ("Draft a reply for CMP-204 and a ticket for INC-P09", ["CMP-204", "INC-P09"],
     ("several", None)),
    ("Raise a ticket for INC-P09 and respond to the complaint", ["INC-P09"],
     ("several", None))])
def test_more_wordings_and_two_drafts_at_once(agent, text, ids, expected):
    assert agent.plan(text, ids) == expected
