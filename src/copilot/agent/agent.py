"""Plan by fixed rules, run read tools, build a draft, and handle a person's decision.

No model chooses tools. Every run has a step limit and a trace ID, permission is checked
when each step runs, and a commit only records the approved draft.
"""

import re
import uuid
from datetime import datetime, time, timezone

from copilot.agent import drafts, investigate, schema
from copilot.agent.store import APPROVED, COMMITTED, DENIED, PENDING, InvalidTransition
from copilot.agent.tools import ToolFailure
from copilot.engine import guards
from copilot.engine.contracts import load_schema, violations

REJECTED_LIST = re.compile(r"\b(reject\w*)\b.*\b(orders?|ids?)\b|\b(orders?)\b.*\breject",
                           re.IGNORECASE)


# Events by which a session asked for a draft. Such a session may never decide on it.
ASKED = ("draft_created", "draft_repeated")
STREAM = re.compile(r"\b(events?|stream|replay)\b|इवेंट", re.IGNORECASE)
SEVERAL = "several"  # the request asks for more than one draft


# A draft is made only when the request asks for one to be made.
CREATE = re.compile(r"\b(draft|prepare|create|raise|file(?=\s+(?:an?|the|INC-))|open|write|compose|make|generate|likh\w*|"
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
    def __init__(self, settings: dict, tools, store, new_id=lambda: uuid.uuid4().hex[:16],
                 today=None):
        self.settings, self.tools, self.store, self.new_id = settings, tools, store, new_id
        self.today = today  # the date the records describe; later times are in the future

    # ---- planning ---------------------------------------------------------------

    def plan(self, text: str, identifiers) -> tuple[str, str | None] | None:
        """(action, record ID or None) when the request asks for one of the three drafts.

        A request for more than one draft returns (SEVERAL, None): one is made at a time.
        """
        if not CREATE.search(text) or guards.asks_how(text, identifiers):
            return None
        identifiers = [i.upper() for i in identifiers]
        wanted = [kind for kind, table in self.settings["actions"].items()
                  if re.search(table["words"], text, re.IGNORECASE)]
        named = list(dict.fromkeys(
            (kind, identifier) for kind in wanted for collection in drafts.SUBJECTS[kind]
            for identifier in identifiers if identifier in self.tools.data.tables[collection]))
        # The kind is clear but the record is not named, so the engine must ask.
        needs = {"trade_alert": r"pod|desk|position", "incident_ticket": r"incident|ticket",
                 "complaint_reply": r"complaint|shikayat|शिकायत"}
        unnamed = [kind for kind in wanted if kind not in {k for k, _ in named}
                   and re.search(needs[kind], text, re.IGNORECASE)]
        if len(named) > 1 or (named and unnamed) or len(unnamed) > 1:
            return SEVERAL, None
        if named:
            return named[0]
        return (unnamed[0], None) if unnamed and not identifiers else None

    def wants_events(self, text: str, identifiers) -> str | None:
        """The stream entity whose ingested events the request asks about."""
        if not STREAM.search(text):
            return None
        known = {i for table in self.tools.data.tables.values() for i in table}
        named = [i.upper() for i in identifiers
                 if i.upper().startswith("ENTITY-") and i.upper() not in known]
        return named[0] if len(named) == 1 else None

    def wants_investigation(self, text: str, identifiers) -> str | None:
        """The incident to look into, when the request names one and asks for that."""
        if not investigate.ASKED.search(text):
            return None
        named = [i.upper() for i in identifiers
                 if i.upper() in self.tools.data.tables["incidents"]]
        return named[0] if len(named) == 1 else None

    def investigate(self, incident_id: str, session_id: str) -> dict:
        """Read-only: nothing is drafted or changed."""
        trace_id, steps = self.new_id(), Steps(self.settings["limits"]["steps"])
        try:
            payload = investigate.run(self.tools, session_id, incident_id, steps)
        except ToolFailure as failure:
            if steps.done and steps.done[-1]["status"] == "started":
                steps.done[-1]["status"] = failure.code
            self.store.log(trace_id, "refused", session_id, code=failure.code,
                           action=investigate.KIND)
            return self._result(investigate.KIND, failure.code, "not_required", trace_id, {},
                                steps, error=failure.code)
        return self._result(investigate.KIND, "completed", "not_required", trace_id, payload,
                            steps)

    def wants_rejected_list(self, text: str, identifiers) -> bool:
        return not identifiers and bool(REJECTED_LIST.search(text))

    # ---- drafting ---------------------------------------------------------------

    def draft(self, kind: str, subject: str, session_id: str, save: bool = True) -> dict:
        """Run the tools and store a draft that waits for approval. Safe to repeat.

        With `save` off (a dry run) the draft is built and checked but nothing is stored.
        """
        trace_id, steps = self.new_id(), Steps(self.settings["limits"]["steps"])
        try:
            read = steps.take("read", action=kind, subject=subject)
            payload, owner, tenant = drafts.BUILDERS[kind](self.tools, session_id, subject)
            read["status"] = "ok"
            check = steps.take("validate")
            if found := schema.problems(payload, schema.PAYLOADS[kind]):
                raise ToolFailure("invalid_draft", "; ".join(found))
            check["status"] = "ok"
            if not save:
                self._still_allowed(session_id, tenant)
                return self._result(kind, "preview", "not_required", trace_id, payload, steps,
                                    missing=self._missing(kind, payload))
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
        state = stored["state"]
        status = "drafted" if not duplicate else "duplicate" if state == PENDING else state
        missing = self._missing(kind, stored["payload"]) if state == PENDING else []
        # The response contract has no "committed" approval state; the status says it.
        return self._result(kind, status, APPROVED if state == COMMITTED else state,
                            stored["trace_id"], stored["payload"], steps, missing=missing,
                            duplicate=duplicate)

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

    # ---- reading stored drafts --------------------------------------------------

    def _may_read(self, stored: dict, session_id: str) -> bool:
        """Whoever may read the records behind a draft, or may decide on it."""
        tenant = stored["tenant"]
        action = "read_client" if tenant else "read_operational"
        if self.tools.sessions.authorize(session_id, action, tenant).allowed:
            return True
        rule = self.settings["actions"][stored["action"]]["approval"]
        return self.tools.sessions.authorize(
            session_id, rule, tenant or self._tenant_of(session_id)).allowed

    def visible(self, session_id: str) -> list[dict]:
        return [a for a in self.store.all() if self._may_read(a, session_id)]

    def show(self, trace_id: str, session_id: str) -> dict:
        """One draft and its history. A hidden draft and an absent one look the same."""
        stored = self.store.get(trace_id)
        if stored is None or not self._may_read(stored, session_id):
            self.store.log(trace_id, "read_refused", session_id)
            raise ToolFailure("not_found", trace_id)
        return {"action": stored, "history": self.store.history(trace_id)}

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
        if reason is None and (session_id == stored["requester"] or any(
                e["session_id"] == session_id and self._asked(e)
                for e in self.store.history(trace_id))):
            reason = "own_draft"
        if reason:
            self.store.log(trace_id, "approval_refused", session_id, code=reason)
            raise ToolFailure("permission_denied", reason)
        return stored

    @staticmethod
    def _asked(event: dict) -> bool:
        # Repeats made before "draft_repeated" existed were logged with the action named.
        return event["event"] in ASKED or (
            event["event"] == "duplicate_ignored" and "action" in event["detail"])

    def _recheck(self, stored: dict, session_id: str) -> None:
        """Build the draft again from today's records; refuse if anything differs.

        The comparison reads without the decider's read permission and shows nothing.
        """
        kind, subjects = stored["action"], [stored["subject"]]
        if kind == "trade_alert":
            # An alert may have been asked for by pod or by one of its positions.
            subjects += [p.position_id for p in self.tools.data.all("positions")
                         if p.pod_id == stored["subject"]]
        ignored = {"approval_state", *self.settings["actions"][kind]["approver_fills"]}
        found = []
        for subject in subjects:
            try:
                now, _, _ = drafts.BUILDERS[kind](self.tools.for_comparison(), session_id,
                                                  subject)
            except ToolFailure as failure:
                found.append(failure.code)
                continue
            changed = sorted(k for k in now
                             if k not in ignored and now[k] != stored["payload"][k])
            if not changed:
                return
            found.append("changed " + ", ".join(changed))
        self.store.log(stored["trace_id"], "stale_draft", session_id, found=found[0])
        raise ToolFailure("stale_draft", "the records no longer give this draft: " + found[0])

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
            value = value.strip()
            if name.endswith("_utc"):
                self._check_time(value, payload.get("policy_version"))
            pattern = self.settings["actions"][kind].get("formats", {}).get(name)
            if pattern and not re.fullmatch(pattern, value):
                raise ToolFailure("invalid_input", f"{name} must look like {pattern}")
            payload[name] = value
        if missing := self._missing(kind, payload):
            self.store.log(trace_id, "approval_blocked", session_id, missing=missing)
            raise ToolFailure("missing_fields", ", ".join(missing))
        self._recheck(stored, session_id)
        if "approval_state" in payload:
            payload["approval_state"] = APPROVED
        return self._move(trace_id, APPROVED, session_id, payload)

    def _check_time(self, value: str, policy: str | None) -> None:
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ToolFailure("invalid_input", "the time must be ISO 8601") from exc
        if when.utcoffset() is None:
            raise ToolFailure("invalid_input", "the time needs a time zone")
        if self.today and when > datetime.combine(self.today, time.max, timezone.utc):
            raise ToolFailure("invalid_input", f"the time is after {self.today}")
        document = self.tools.documents.get(policy)
        if document and when.astimezone(timezone.utc).date() < document.effective_date:
            raise ToolFailure("invalid_input",
                              f"the time is before {policy} took effect")

    def deny(self, trace_id: str, session_id: str) -> dict:
        payload = dict(self._approver(trace_id, session_id)["payload"])
        if "approval_state" in payload:
            payload["approval_state"] = DENIED
        return self._move(trace_id, DENIED, session_id, payload)

    def commit(self, trace_id: str, session_id: str) -> dict:
        """Record an approved draft as committed. Repeating it changes nothing."""
        stored = self._approver(trace_id, session_id)
        if stored["state"] == COMMITTED:
            self.store.log(trace_id, "duplicate_ignored", session_id)
            return stored
        if stored["state"] == APPROVED:
            self._recheck(stored, session_id)
        return self._move(trace_id, COMMITTED, session_id)

    def _move(self, trace_id, state, session_id, payload=None) -> dict:
        try:
            return self.store.move(trace_id, state, session_id, payload)
        except InvalidTransition as exc:
            self.store.log(trace_id, "invalid_transition", session_id, detail=str(exc))
            raise ToolFailure("invalid_state", str(exc)) from exc
