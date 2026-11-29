"""The read tools. Each one validates its input, checks permission at the moment it runs
and validates its own result before anyone sees it."""

import copy

from copilot.agent import schema
from copilot.domain.errors import DataError, DomainError
from copilot.domain.orders import group_rejections, reconcile_order
from copilot.domain.record_text import describe_record
from copilot.domain.risk import check_limit, utilisation_percent
from copilot.domain.timeline import build_timeline
from copilot.engine import computed
from copilot.ingest.events import entity_events

STREAM_LATEST = 5  # events shown from a stream


class ToolFailure(Exception):
    """A safe, named failure: code is stable and carries no record content."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def plain(function):
    return function()


class Tools:
    def __init__(self, data, sessions, documents: dict, states, through=plain, retries=0,
                 events_db=None):
        """`states(session_id)` gives the documents in force that the session may read.

        A read that times out is tried again `retries` times; nothing else is retried.
        """
        self.data, self.sessions, self.documents = data, sessions, documents
        self.states, self.through, self.retries = states, through, retries
        self.retried = 0  # reads tried again, ever
        self.events_db = events_db  # the store that stream ingestion writes

    def for_comparison(self):
        """The same tools without permission checks, only to compare a stored draft with
        today's records. Nothing read this way is ever returned to a session."""
        other = copy.copy(self)
        other._allow = lambda *_: None
        return other

    def run(self, name: str, arguments: dict, session_id: str) -> dict:
        if name not in schema.INPUTS:
            raise ToolFailure("unknown_tool", name)
        if found := schema.problems(arguments, schema.INPUTS[name]):
            raise ToolFailure("invalid_input", "; ".join(found))
        for attempt in range(self.retries + 1):
            try:
                # Permission is checked inside the tool, so again on every attempt.
                result = self.through(
                    lambda: getattr(self, f"_{name}")(session_id, **arguments))
                break
            except ToolFailure:
                raise
            except TimeoutError as exc:
                if attempt == self.retries:
                    raise ToolFailure("tool_error", type(exc).__name__) from exc
                self.retried += 1
            except (DataError, DomainError, KeyError, ValueError) as exc:
                raise ToolFailure("tool_error", type(exc).__name__) from exc
        if schema.problems(result, schema.OUTPUTS[name]):
            raise ToolFailure("invalid_output", name)
        return result

    # ---- permission -------------------------------------------------------------

    def _allow(self, session_id: str, action: str, tenant: str | None = None) -> None:
        decision = self.sessions.authorize(session_id, action, tenant)
        if not decision.allowed:
            raise ToolFailure("permission_denied", decision.reason)

    def _record(self, session_id: str, collection: str, record_id: str, action: str):
        """Operational records: permission first, so a refusal says nothing about them."""
        self._allow(session_id, action)
        return self._find(collection, record_id)

    def _find(self, collection: str, record_id: str):
        try:
            return self.data.get(collection, record_id)
        except DomainError as exc:
            raise ToolFailure("not_found", record_id) from exc

    def _client_record(self, session_id: str, collection: str, record_id: str):
        record = self._find(collection, record_id)
        tenant = self.data.tenant_of_client(record.client_id)
        self._allow(session_id, "read_client", tenant)
        return record, tenant

    # ---- tools ------------------------------------------------------------------

    def _get_plan(self, session_id, plan_id):
        plan, _ = self._client_record(session_id, "plans", plan_id)
        return {"plan_id": plan.plan_id, "client_id": plan.client_id,
                "record": describe_record(plan)}

    def _get_trading_status(self, session_id, subject_id):
        self._allow(session_id, "read_operational")
        rules = computed.limits(self.documents, self.states(session_id))
        tables = self.data.tables
        checks, pod_id = [], None

        def add(kind, record_id, observed):
            if kind in rules:
                result = check_limit(observed, rules[kind])
                checks.append({"kind": kind, "subject": record_id, "observed": str(observed),
                               "limit": str(rules[kind].value), "breached": result.breached,
                               "policy": rules[kind].source_doc_id})

        if subject_id in tables["pods"]:
            pod = self.data.get("pods", subject_id)
            pod_id = pod.pod_id
            add("day", pod.pod_id, pod.day_pnl_percent)
            for position in self.data.all("positions"):
                if position.pod_id == pod.pod_id:
                    add("carry", position.position_id, utilisation_percent(
                        position.overnight_notional_inr, pod.sod_capital_inr))
        elif subject_id in tables["positions"]:
            position = self.data.get("positions", subject_id)
            pod_id = position.pod_id
            capital = self.data.get("pods", pod_id).sod_capital_inr
            add("carry", subject_id,
                utilisation_percent(position.overnight_notional_inr, capital))
        else:
            raise ToolFailure("not_found", subject_id)
        return {"subject_id": subject_id, "pod_id": pod_id, "checks": checks}

    def _get_order(self, session_id, order_id):
        self._allow(session_id, "read_operational")
        events = self.data.all("order_events")
        if not any(e.order_id == order_id for e in events):
            raise ToolFailure("not_found", order_id)
        found = reconcile_order(order_id, events)
        repeated = self.data.report.duplicates.get("order_events", ())
        ids = [e.exchange_event_id for e in found.events]
        return {"order_id": order_id, "filled": found.filled,
                "repeated_events": [i for i in ids if i in repeated],
                "summary": f"ordered {found.ordered}, filled {found.filled}, cancelled "
                           f"{found.cancelled}, rejected {found.rejected}",
                "event_ids": ids}

    def _list_rejected_orders(self, session_id):
        self._allow(session_id, "read_operational")
        found = {}
        for event in self.data.all("order_events"):
            if event.type == "REJECT":
                found[(event.order_id, event.error_code)] = {
                    "order_id": event.order_id, "code": event.error_code or "(no code)",
                    "event_id": event.exchange_event_id}
        events = self.data.all("order_events")
        codes = [e.error_code for e in events if e.type == "REJECT" and e.error_code]
        meanings = computed.code_meanings(self.documents, self.states(session_id), codes)
        groups = group_rejections(events, {code: f"{doc_id} says: {sentence}" for
                                           code, (sentence, doc_id) in meanings.items()})
        return {"orders": [found[k] for k in sorted(found, key=str)],
                "groups": [{"code": g.code, "order_ids": list(g.order_ids),
                            "meaning": g.meaning or ""} for g in groups]}

    def _get_incident(self, session_id, incident_id):
        incident = self._record(session_id, "incidents", incident_id, "read_operational")
        logs = [x.log_id for x in self.data.all("logs") if x.incident_id == incident_id]
        orders = [e.exchange_event_id for e in self.data.all("order_events")
                  if e.order_id in incident.related_order_ids]
        return {"incident_id": incident_id, "severity": incident.severity,
                "summary": incident.summary, "status": incident.status,
                "order_ids": list(incident.related_order_ids),
                "evidence_ids": logs + orders}

    def _get_timeline(self, session_id, incident_id):
        self._record(session_id, "incidents", incident_id, "read_operational")
        logs = self.data.all("logs")
        if not any(x.incident_id == incident_id for x in logs):
            return {"incident_id": incident_id, "entries": [], "contributors": [],
                    "repeated": []}
        found = build_timeline(incident_id, logs)
        repeated = self.data.report.duplicates.get("logs", ())
        return {"incident_id": incident_id,
                "entries": [{"log_id": x.log_id, "time_utc": x.time_utc.strftime("%H:%M:%SZ"),
                             "event": x.event, "duration_ms": x.duration_ms}
                            for x in found.entries],
                "contributors": [{"event": c.event, "duration_ms": c.duration_ms,
                                  "share_percent": f"{c.share_percent:.1f}"}
                                 for c in found.contributors],
                "repeated": [x.log_id for x in found.entries if x.log_id in repeated]}

    def _get_stream_events(self, session_id, entity_id):
        self._allow(session_id, "read_operational")
        total, latest = (0, []) if self.events_db is None else entity_events(
            self.events_db, entity_id, STREAM_LATEST)
        if not total:
            raise ToolFailure("not_found", entity_id)
        return {"entity_id": entity_id, "total": total, "latest": latest}

    def _get_complaint(self, session_id, complaint_id):
        complaint, tenant = self._client_record(session_id, "complaints", complaint_id)
        return {"complaint_id": complaint_id, "issue": complaint.issue,
                "status": complaint.status, "owner_team": complaint.owner_team,
                "resolution": complaint.resolution, "tenant": tenant}
