"""Plan by fixed rules, run read tools, build a draft, and handle a person's decision.

No model chooses tools. Every run has a step limit and a trace ID, permission is checked
when each step runs, and a commit only records the approved draft.
"""

import re
import uuid
from datetime import datetime

from copilot.agent import drafts, schema
from copilot.agent.store import APPROVED, COMMITTED, DENIED, PENDING, InvalidTransition
from copilot.agent.tools import ToolFailure
from copilot.engine.contracts import load_schema, violations

REJECTED_LIST = re.compile(r"\b(reject\w*)\b.*\b(orders?|ids?)\b|\b(orders?)\b.*\breject",
                           re.IGNORECASE)


# A draft is made only when the request asks for one to be made.
CREATE = re.compile(r"\b(draft|prepare|create|raise|open|write|compose|make|generate|likh\w*|"
                    r"bana\w*|taiyar)\b|मसौदा|तैयार|लिखि|बना", re.IGNORECASE)


class Steps:
    def __init__(self, limit: int):
        self.limit, self.done = limit, []

    def take(self, name: str, **detail) -> dict:
        if len(self.done) >= self.limit:
            raise ToolFailure("step_limit", f"more than {self.limit} steps")
        step = {"step": len(self.done) + 1, "name": name, "status": "started", **detail}
        self.done.append(step)
        return step


class Agent:
    def __init__(self, settings: dict, tools, store, new_id=lambda: uuid.uuid4().hex[:16]):
        self.settings, self.tools, self.store, self.new_id = settings, tools, store, new_id

    # ---- planning ---------------------------------------------------------------

    def plan(self, text: str, identifiers) -> tuple[str, str | None] | None:
        """(action, record ID or None) when the request asks for one of the three drafts."""
        if not CREATE.search(text):
            return None
        identifiers = [i.upper() for i in identifiers]
        wanted = [kind for kind, table in self.settings["actions"].items()
                  if re.search(table["words"], text, re.IGNORECASE)]
        for kind in wanted:
            for collection in drafts.SUBJECTS[kind]:
                for identifier in identifiers:
                    if identifier in self.tools.data.tables[collection]:
                        return kind, identifier
        # The kind is clear but the record is not named, so the engine must ask.
        needs = {"trade_alert": r"pod|desk|position", "incident_ticket": r"incident|ticket",
                 "complaint_reply": r"complaint|shikayat|शिकायत"}
        for kind in wanted:
            if not identifiers and re.search(needs[kind], text, re.IGNORECASE):
                return kind, None
        return None

    def wants_rejected_list(self, text: str, identifiers) -> bool:
        return not identifiers and bool(REJECTED_LIST.search(text))

    # ---- drafting ---------------------------------------------------------------

    def draft(self, kind: str, subject: str, session_id: str) -> dict:
        """Run the tools and store a draft that waits for approval. Safe to repeat."""
        trace_id, steps = self.new_id(), Steps(self.settings["limits"]["steps"])
        try:
            read = steps.take("read", action=kind, subject=subject)
            payload, owner, tenant = drafts.BUILDERS[kind](self.tools, session_id, subject)
            read["status"] = "ok"
            check = steps.take("validate")
            if found := schema.problems(payload, schema.PAYLOADS[kind]):
                raise ToolFailure("invalid_draft", "; ".join(found))
            check["status"] = "ok"
            write = steps.take("store_draft")
            # Permission again at the moment of writing: it may have been revoked.
            self._still_allowed(session_id, tenant)
            stored, duplicate = self.store.create(trace_id, kind, owner, tenant, session_id,
                                                  payload)
            write["status"] = "duplicate" if duplicate else "ok"
        except ToolFailure as failure:
            if steps.done:
                steps.done[-1]["status"] = failure.code
            self.store.log(trace_id, "refused", session_id, code=failure.code, action=kind)
            return self._result(kind, failure.code, "not_required", trace_id, {}, steps,
                                error=failure.code)
        missing = self._missing(kind, stored["payload"])
        return self._result(kind, "duplicate" if duplicate else "drafted", stored["state"]
                            if stored["state"] != COMMITTED else APPROVED, stored["trace_id"],
                            stored["payload"], steps, missing=missing, duplicate=duplicate)

    def call(self, name: str, arguments: dict, session_id: str) -> dict:
        """One read tool, traced."""
        trace_id, steps = self.new_id(), Steps(self.settings["limits"]["steps"])
        step = steps.take(name)
        try:
            result = self.tools.run(name, arguments, session_id)
        except ToolFailure as failure:
            step["status"] = failure.code
            self.store.log(trace_id, "refused", session_id, code=failure.code, action=name)
            return self._result(name, failure.code, "not_required", trace_id, {}, steps,
                                error=failure.code)
        step["status"] = "ok"
        return self._result(name, "completed", "not_required", trace_id, result, steps)

    def _still_allowed(self, session_id: str, tenant: str | None) -> None:
        """Client drafts need client access to that tenant; others, operational access."""
        action = "read_client" if tenant else "read_operational"
        decision = self.tools.sessions.authorize(session_id, action, tenant)
        if not decision.allowed:
            raise ToolFailure("permission_denied", decision.reason)

    def _missing(self, kind: str, payload: dict) -> list[str]:
        return [f for f in self.settings["actions"][kind]["approver_fills"] if not payload[f]]

    def _result(self, action, status, approval, trace_id, payload, steps, missing=(),
                duplicate=False, error=None) -> dict:
        result = {"action": action, "status": status, "approval_state": approval,
                  "trace_id": trace_id, "payload": payload, "steps": steps.done,
                  "missing": list(missing), "duplicate": duplicate, "error": error}
        assert not violations(result, load_schema("agent_action"))
        return result

    # ---- a person's decision ----------------------------------------------------

    def _approver(self, trace_id: str, session_id: str) -> dict:
        stored = self.store.get(trace_id)
        if stored is None:
            raise ToolFailure("not_found", trace_id)
        rule = self.settings["actions"][stored["action"]]["approval"]
        decision = self.tools.sessions.authorize(session_id, rule, stored["tenant"]
                                                 if stored["tenant"] else
                                                 self._tenant_of(session_id))
        reason = None if decision.allowed else decision.reason
        if reason is None and session_id == stored["requester"]:
            reason = "own_draft"
        if reason:
            self.store.log(trace_id, "approval_refused", session_id, code=reason)
            raise ToolFailure("permission_denied", reason)
        return stored

    def _tenant_of(self, session_id: str) -> str | None:
        try:
            return self.tools.sessions.record(session_id).tenant
        except Exception:
            return None

    def approve(self, trace_id: str, session_id: str, fields: dict | None = None) -> dict:
        stored = self._approver(trace_id, session_id)
        if stored["state"] != PENDING:
            raise ToolFailure("invalid_state", stored["state"])
        kind, payload = stored["action"], dict(stored["payload"])
        allowed = self.settings["actions"][kind]["approver_fills"]
        for name, value in (fields or {}).items():
            if name not in allowed or payload.get(name):
                raise ToolFailure("invalid_input", f"{name} cannot be set")
            if not isinstance(value, str) or not value.strip():
                raise ToolFailure("invalid_input", f"{name} is empty")
            if name.endswith("_utc"):
                self._check_time(value)
            payload[name] = value.strip()
        if missing := self._missing(kind, payload):
            self.store.log(trace_id, "approval_blocked", session_id, missing=missing)
            raise ToolFailure("missing_fields", ", ".join(missing))
        if "approval_state" in payload:
            payload["approval_state"] = APPROVED
        return self._move(trace_id, APPROVED, session_id, payload)

    @staticmethod
    def _check_time(value: str) -> None:
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ToolFailure("invalid_input", "the time must be ISO 8601") from exc
        if when.utcoffset() is None:
            raise ToolFailure("invalid_input", "the time needs a time zone")

    def deny(self, trace_id: str, session_id: str) -> dict:
        self._approver(trace_id, session_id)
        return self._move(trace_id, DENIED, session_id)

    def commit(self, trace_id: str, session_id: str) -> dict:
        """Record an approved draft as committed. Repeating it changes nothing."""
        stored = self._approver(trace_id, session_id)
        if stored["state"] == COMMITTED:
            self.store.log(trace_id, "duplicate_ignored", session_id)
            return stored
        return self._move(trace_id, COMMITTED, session_id)

    def _move(self, trace_id, state, session_id, payload=None) -> dict:
        try:
            return self.store.move(trace_id, state, session_id, payload)
        except InvalidTransition as exc:
            self.store.log(trace_id, "invalid_transition", session_id, detail=str(exc))
            raise ToolFailure("invalid_state", str(exc)) from exc
