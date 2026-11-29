"""Shapes of every tool input, tool result and draft payload."""

from copilot.engine.contracts import violations

TEXT = {"type": "string"}
LIST = {"type": "array", "items": TEXT}


def shape(**fields) -> dict:
    return {"type": "object", "required": list(fields), "properties": fields}


ITEMS = {"type": "array", "items": {"type": "object"}}
INPUTS = {
    "get_plan": shape(plan_id=TEXT),
    "get_trading_status": shape(subject_id=TEXT),
    "get_order": shape(order_id=TEXT),
    "list_rejected_orders": shape(),
    "get_incident": shape(incident_id=TEXT),
    "get_timeline": shape(incident_id=TEXT),
    "get_complaint": shape(complaint_id=TEXT),
    "get_stream_events": shape(entity_id=TEXT),
}
OUTPUTS = {
    "get_plan": shape(plan_id=TEXT, client_id=TEXT, record=TEXT),
    "get_trading_status": shape(subject_id=TEXT, pod_id=TEXT, checks=ITEMS),
    "get_order": shape(order_id=TEXT, filled={"type": "integer", "minimum": 0}, summary=TEXT,
                       event_ids=LIST, repeated_events=LIST),
    "list_rejected_orders": shape(orders=ITEMS, groups=ITEMS),
    "get_incident": shape(incident_id=TEXT, severity=TEXT, summary=TEXT, status=TEXT,
                          order_ids=LIST, evidence_ids=LIST),
    "get_timeline": shape(incident_id=TEXT, entries=ITEMS, contributors=ITEMS, repeated=LIST),
    "get_complaint": shape(complaint_id=TEXT, issue=TEXT, status=TEXT, owner_team=TEXT,
                           resolution=TEXT, tenant=TEXT),
    "get_stream_events": shape(entity_id=TEXT, total={"type": "integer", "minimum": 0},
                               latest=ITEMS),
}
PAYLOADS = {
    "trade_alert": shape(status=TEXT, pod_id=TEXT, trigger_id=TEXT, triggered_at_utc=TEXT,
                         policy_version=TEXT, reason=TEXT),
    "incident_ticket": shape(incident_id=TEXT, severity=TEXT, summary=TEXT, evidence_ids=LIST,
                             root_cause_status=TEXT, approval_state=TEXT),
    "complaint_reply": shape(complaint_id=TEXT, issue=TEXT, next_owner=TEXT,
                             triage_days={"type": "integer", "minimum": 1}, message=TEXT),
}


def problems(value, expected: dict) -> list[str]:
    """Violations of a shape, including fields it does not name."""
    found = violations(value, expected)
    if isinstance(value, dict):
        found += [f"$: unexpected field {name}" for name in value
                  if name not in expected["properties"]]
    return found
