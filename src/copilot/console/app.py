"""What the console can do, without any web code.

A request never says who it is: the server fills in the role and tenant of the chosen test
session. Every permission check happens in the engine and the agent.
"""

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from copilot import paths
from copilot.agent.tools import ToolFailure
from copilot.config import ConfigError, read_toml
from copilot.domain.errors import DomainError
from copilot.engine import provider
from copilot.engine.contracts import MAX_PROMPT_CHARACTERS, Cancelled

CONSOLE_FILE = paths.CONFIG_DIR / "console.toml"
FEEDBACK_FILE = paths.ARTIFACTS_DIR / "console" / "feedback.jsonl"
SIMULATIONS = {"provider": "provider_failure", "tool": "invalid_tool_output"}
DECISIONS = ("approve", "deny", "commit")
STATUS = {"permission_denied": 403, "not_found": 404}


class ApiError(Exception):
    def __init__(self, status: int, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.status, self.code, self.detail = status, code, detail


def load_console_settings(path: Path = CONSOLE_FILE) -> dict:
    found = read_toml(path)
    for key in ("port", "max_body_bytes", "max_note_characters"):
        if not isinstance(found.get(key), int) or found[key] < 1:
            raise ConfigError(f"{path.name}: {key} must be a positive whole number")
    if not isinstance(found.get("notice", {}).get("text"), str):
        raise ConfigError(f"{path.name}: [notice] text is missing")
    return found


def _text(body: dict, name: str, limit: int, required: bool = True) -> str:
    value = body.get(name, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ApiError(400, "invalid_input", f"{name} must be text of up to {limit} characters")
    return value


def _flag(body: dict, name: str, default: bool) -> bool:
    value = body.get(name, default)
    if not isinstance(value, bool):
        raise ApiError(400, "invalid_input", f"{name} must be true or false")
    return value


class Console:
    def __init__(self, engine, settings: dict, feedback: Path = FEEDBACK_FILE):
        self.engine, self.settings, self.feedback_file = engine, settings, feedback
        self.asked: dict[str, str] = {}  # request ID -> session, for feedback
        # Running requests by the page's ticket. Read and cancelled from other threads
        # while the worker thread answers, so these touch nothing else.
        self.running: dict[str, dict] = {}
        self._lock = threading.Lock()

    # ---- while a request runs ---------------------------------------------------

    def begin(self, body: dict) -> str:
        """Register a request before it waits for the worker; returns its ticket."""
        ticket = _text(body, "ticket", 64, False)
        if ticket:
            with self._lock:
                self.running[ticket] = {"session_id": body.get("session_id"), "steps": [],
                                        "cancel": False}
        return ticket

    def finish(self, ticket: str) -> None:
        with self._lock:
            self.running.pop(ticket, None)

    def _own(self, ticket: str, session_id) -> dict:
        found = self.running.get(ticket)
        if found is None or found["session_id"] != session_id:
            raise ApiError(404, "not_found", "no such running request")
        return found

    def progress(self, ticket: str, session_id: str) -> dict:
        with self._lock:
            found = self._own(ticket, session_id)
            return {"steps": list(found["steps"]), "cancelling": found["cancel"]}

    def cancel(self, body: dict) -> dict:
        with self._lock:
            self._own(_text(body, "ticket", 64), body.get("session_id"))["cancel"] = True
        return {"cancelling": True}

    def _watch(self, ticket: str):
        if ticket not in self.running:
            return None

        def watch(name: str, detail: str) -> None:
            with self._lock:
                found = self.running[ticket]
                if found["cancel"]:
                    raise Cancelled
                found["steps"].append([name, detail])

        return watch

    def meta(self) -> dict:
        sessions = [{"session_id": s.session_id, "role": s.role, "tenant_id": s.tenant,
                     "revoked": s.revoked} for s in self.engine.sessions.all()]
        return {"sessions": sessions, "notice": self.settings["notice"]["text"],
                "max_prompt_characters": MAX_PROMPT_CHARACTERS,
                "max_note_characters": self.settings["max_note_characters"],
                "simulations": list(SIMULATIONS)}

    def _actor(self, session_id: str) -> dict:
        try:
            session = self.engine.sessions.record(session_id)
        except DomainError as exc:
            raise ApiError(400, "unknown_session") from exc
        return {"session_id": session_id, "role": session.role, "tenant_id": session.tenant}

    # ---- asking -----------------------------------------------------------------

    def ask(self, body: dict) -> dict:
        actor = self._actor(_text(body, "session_id", 64))
        simulate = body.get("simulate")
        if simulate is not None and simulate not in SIMULATIONS:
            raise ApiError(400, "invalid_input", "unknown failure to simulate")
        request = {"request_id": uuid.uuid4().hex[:12],
                   "user_prompt": _text(body, "prompt", MAX_PROMPT_CHARACTERS),
                   "actor": actor, "dry_run": _flag(body, "dry_run", True)}
        limit = body.get("max_total_tokens")
        if limit is not None:
            if type(limit) is not int or not 128 <= limit <= 100_000:
                raise ApiError(400, "invalid_input", "the token limit must be at least 128")
            request["max_total_tokens"] = limit
        fresh = _flag(body, "retry", False) or simulate is not None
        ticket = _text(body, "ticket", 64, False)
        restore = self._inject(simulate)
        try:
            response = self.engine.handle(request, fresh=fresh, simulated=simulate,
                                          watch=self._watch(ticket))
        except DomainError as exc:
            raise ApiError(400, "invalid_input", str(exc)) from exc
        finally:
            restore()
            self.finish(ticket)
        self.asked[request["request_id"]] = actor["session_id"]
        if simulate:
            # A failure only shows if the request reaches the part that was made to fail.
            response["simulated"] = {
                "failure": simulate,
                "applied": response["decision"]["state"] == SIMULATIONS[simulate]}
        return response

    def _inject(self, simulate: str | None):
        """Make one part fail for this request only; returns how to undo it."""
        engine = self.engine
        if simulate == "provider":
            before = engine.through
            attempts = engine.settings["provider"]["retries"] + 1
            engine.through = provider.Stub([provider.RateLimited()] * attempts)
            return lambda: setattr(engine, "through", before)
        if simulate == "tool" and engine.agent is not None:
            tools = engine.agent.tools
            before = tools.through
            tools.through = lambda function: {"unexpected": True}
            return lambda: setattr(tools, "through", before)
        return lambda: None

    def feedback(self, body: dict) -> dict:
        request_id = _text(body, "request_id", 64)
        session_id = _text(body, "session_id", 64)
        if self.asked.get(request_id) != session_id:
            raise ApiError(404, "not_found", "no such reply for this session")
        rating = body.get("rating")
        if rating not in ("up", "down"):
            raise ApiError(400, "invalid_input", "rating must be up or down")
        row = {"at": datetime.now(timezone.utc).isoformat(), "request_id": request_id,
               "session_id": session_id, "rating": rating,
               "note": _text(body, "note", self.settings["max_note_characters"], False)}
        self.feedback_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.feedback_file, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return {"saved": True}

    # ---- the approval desk ------------------------------------------------------

    def actions(self, session_id: str) -> dict:
        self._actor(session_id)
        keys = ("trace_id", "action", "subject", "state")
        found = self.engine.agent.visible(session_id)
        return {"actions": [{k: a[k] for k in keys} for a in reversed(found)]}

    def action(self, trace_id: str, session_id: str) -> dict:
        self._actor(session_id)
        agent = self.engine.agent
        try:
            found = agent.show(trace_id, session_id)
        except ToolFailure as failure:
            raise ApiError(STATUS.get(failure.code, 409), failure.code) from failure
        stored = found["action"]
        rules = agent.settings["actions"][stored["action"]]
        stored.pop("idempotency_key", None)
        found["to_fill"] = [f for f in rules["approver_fills"] if not stored["payload"][f]]
        return found

    def decide(self, trace_id: str, what: str, body: dict) -> dict:
        if what not in DECISIONS:
            raise ApiError(404, "not_found")
        session_id = _text(body, "session_id", 64)
        self._actor(session_id)
        agent = self.engine.agent
        try:
            if what == "approve":
                fields = body.get("fields") or {}
                if not isinstance(fields, dict):
                    raise ApiError(400, "invalid_input", "fields must be an object")
                done = agent.approve(trace_id, session_id, fields)
            else:
                done = getattr(agent, what)(trace_id, session_id)
        except ToolFailure as failure:
            raise ApiError(STATUS.get(failure.code, 409), failure.code,
                           str(failure)) from failure
        return {"trace_id": done["trace_id"], "state": done["state"]}
