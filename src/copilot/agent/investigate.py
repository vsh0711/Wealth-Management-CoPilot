"""A bounded, read-only incident investigation (follows KN-015).

Code collects the evidence step by step and words the findings. Every finding names the
evidence it rests on. What was seen, what is only inferred and what is unknown are kept
apart, and a root cause is never called confirmed. A failed read stops the run.
"""

import re

from copilot.agent.tools import ToolFailure

ASKED = re.compile(r"\b(investigat\w*|diagnos\w*|root[- ]cause|hypothes\w*|reconstruct\w*|"
                   r"timeline|analy[sz]e\w*|what happened|jaanch)\b|जाँच|जांच", re.IGNORECASE)
KIND = "incident_investigation"


def finding(group: str, text: str, evidence: list[str]) -> dict:
    return {"group": group, "text": text, "evidence": evidence}


def run(tools, session_id: str, incident_id: str, steps) -> dict:
    """`steps` bounds the work; each read or check takes one step."""

    def step(name: str, function, **detail):
        record = steps.take(name, **detail)
        before = tools.retried
        value = function()
        record["status"] = "ok"
        if tools.retried > before:
            record["retries"] = tools.retried - before
        return value

    incident = step("get_incident", lambda: tools.run(
        "get_incident", {"incident_id": incident_id}, session_id))
    if not incident["evidence_ids"]:
        raise ToolFailure("no_evidence", incident_id)
    seen = [finding("evidence", f"{incident_id} is {incident['severity']}, status "
                    f"{incident['status']}: {incident['summary']}", [incident_id])]
    inferred, unknown = [], []

    logs = step("get_timeline", lambda: tools.run(
        "get_timeline", {"incident_id": incident_id}, session_id))
    if logs["entries"]:
        order = "; ".join(f"{e['log_id']} {e['time_utc']} {e['event']} {e['duration_ms']} ms"
                          for e in logs["entries"])
        ids = [e["log_id"] for e in logs["entries"]]
        seen.append(finding("evidence", f"Log entries in time order: {order}", ids))
        if logs["repeated"]:
            seen.append(finding("evidence", "Delivered more than once and counted once: "
                                + ", ".join(logs["repeated"]), logs["repeated"]))
        if logs["contributors"]:
            parts = "; ".join(f"{c['event']} {c['duration_ms']} ms ({c['share_percent']}%)"
                              for c in logs["contributors"])
            seen.append(finding("evidence", f"Logged time by step: {parts}", ids))
            top = logs["contributors"][0]
            inferred.append(finding(
                "inference", f"The largest logged contributor is {top['event']}. The logs show "
                "where time went, not why.", ids))
    else:
        unknown.append(finding("unknown", "No log entries belong to this incident.",
                               [incident_id]))

    # Reads are limited: one step is kept for the policy and one for the findings.
    room = max(0, steps.limit - len(steps.done) - 2)
    orders = incident["order_ids"]
    for order_id in orders[:room]:
        found = step("get_order", lambda o=order_id: tools.run(
            "get_order", {"order_id": o}, session_id), subject=order_id)
        seen.append(finding("evidence", f"{order_id}: {found['summary']}",
                            found["event_ids"]))
        if found["repeated_events"]:
            repeated = found["repeated_events"]
            seen.append(finding("evidence", "Delivered more than once and counted once: "
                                + ", ".join(repeated), repeated))
            inferred.append(finding(
                "inference", "A repeated delivery was seen on a related order. This fits the "
                "reported summary but does not prove its cause.", repeated))
    if orders[room:]:
        unknown.append(finding("unknown", "Not checked within the step limit: "
                               + ", ".join(orders[room:]), orders[room:]))
    if orders:
        unknown.append(finding(
            "unknown", "No record links these orders to a pod or strategy, so no control "
            "threshold was checked.", orders))

    policy = step("read_policy", lambda: _policy(tools, session_id))
    unknown.append(finding(
        "unknown", "Root cause: unconfirmed. It needs independent support before it can be "
        "called confirmed.", [policy] if policy else [incident_id]))
    steps.take("write_findings")["status"] = "ok"
    return {"incident_id": incident_id, "severity": incident["severity"],
            "findings": seen + inferred + unknown, "root_cause_status": "unconfirmed",
            "policy": policy or ""}


def _policy(tools, session_id: str) -> str | None:
    """The investigation workflow in force that this session may read."""
    in_force = tools.states(session_id)
    return next((d for d, doc in sorted(tools.documents.items())
                 if d in in_force and "investigation workflow" in doc.title.lower()), None)
