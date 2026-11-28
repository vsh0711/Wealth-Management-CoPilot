"""Server-side permission checks (roles and scopes follow KN-018). Deny by default.

Call `authorize` again at the moment a tool acts: the session is looked up each time,
so a permission revoked mid-request is honoured.
"""

from dataclasses import dataclass, replace
from pathlib import Path

from copilot import paths
from copilot.domain import parsing as p
from copilot.domain.errors import DataError, NotFoundError
from copilot.domain.parsing import read_json

STARTER_SESSIONS = paths.STARTER_PACK / "data" / "auth_sessions.json"
TEST_SESSIONS = paths.ROOT / "fixtures" / "test_sessions.json"

RESTRICTED_ROLES = frozenset({"risk-approver", "compliance", "sre"})


@dataclass(frozen=True)
class Rule:
    scope: str
    tenant_bound: bool  # the resource belongs to a tenant that must match the session
    roles: frozenset[str] | None = None  # None: any role holding the scope


RULES = {
    "read_client": Rule("client:read", True, frozenset({"advisor"})),
    "read_client_summary": Rule("summary:read", True),  # masked
    # Pods, strategies, orders, incidents and logs. Viewers are limited to masked summaries.
    "read_operational": Rule("summary:read", False,
                             frozenset({"advisor", "risk-approver", "compliance", "sre"})),
    "read_audit": Rule("audit:read", True, frozenset({"compliance"})),
    "approve_alert": Rule("alert:approve", True, frozenset({"risk-approver"})),
    # The corpus names an approver for alerts only; these two are project decisions.
    "approve_ticket": Rule("summary:read", False, frozenset({"sre"})),
    "approve_complaint": Rule("audit:read", True, frozenset({"compliance"})),
}


@dataclass(frozen=True)
class Session:
    session_id: str
    role: str
    scopes: frozenset[str]
    tenant: str
    revoked: bool

    @classmethod
    def parse(cls, r: dict) -> "Session":
        return cls(p.text(r, "session_id"), p.text(r, "role"),
                   frozenset(p.text_list(r, "scopes")), p.text(r, "tenant"),
                   p.boolean(r, "revoked"))


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str  # "allowed" or a stable denial code, safe to log


def _deny(reason: str) -> Decision:
    return Decision(False, reason)


ALLOWED = Decision(True, "allowed")


class SessionStore:
    """The server's record of sessions. Claims made in a request are never trusted."""

    def __init__(self, sessions: list[Session]):
        self._sessions: dict[str, Session] = {}
        for s in sessions:
            if s.session_id in self._sessions:
                raise DataError(f"session {s.session_id} is defined twice")
            self._sessions[s.session_id] = s

    @classmethod
    def load(cls, *files: Path) -> "SessionStore":
        sessions = []
        for file in files or (STARTER_SESSIONS,):
            document = read_json(file)
            rows = document.get("sessions") if isinstance(document, dict) else None
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise DataError(f"{file.name}: expected a list of sessions")
            sessions.extend(Session.parse(r) for r in rows)
        return cls(sessions)

    def revoke(self, session_id: str) -> None:
        if session_id not in self._sessions:
            raise NotFoundError(f"unknown session {session_id!r}")
        self._sessions[session_id] = replace(self._sessions[session_id], revoked=True)

    def check_actor(self, actor: dict) -> Decision:
        """Check the actor block of a request against the session record."""
        session = self._sessions.get(actor.get("session_id") or "")
        if session is None:
            return _deny("unknown_session")
        if session.revoked:
            return _deny("session_revoked")
        if actor.get("role") != session.role or actor.get("tenant_id") != session.tenant:
            return _deny("claim_mismatch")
        return ALLOWED

    def _active(self, session_id: str | None) -> tuple[Session | None, Decision]:
        session = self._sessions.get(session_id or "")
        if session is None:
            return None, _deny("unknown_session")
        if session.revoked:
            return None, _deny("session_revoked")
        return session, ALLOWED

    def all(self) -> list[Session]:
        return list(self._sessions.values())

    def record(self, session_id: str) -> Session:
        if session_id not in self._sessions:
            raise NotFoundError(f"unknown session {session_id!r}")
        return self._sessions[session_id]

    def scopes(self, session_id: str | None) -> frozenset[str]:
        """The scopes an active session holds right now."""
        session, _ = self._active(session_id)
        return frozenset() if session is None else session.scopes

    def authorize(self, session_id: str | None, action: str,
                  resource_tenant: str | None = None) -> Decision:
        session, state = self._active(session_id)
        if session is None:
            return state
        rule = RULES.get(action)
        if rule is None:
            return _deny("unknown_action")
        if rule.tenant_bound and resource_tenant != session.tenant:
            return _deny("tenant_mismatch")
        if rule.roles is not None and session.role not in rule.roles:
            return _deny("role_not_permitted")
        if rule.scope not in session.scopes:
            return _deny("missing_scope")
        return ALLOWED

    def authorize_document(self, session_id: str | None, acl: str) -> Decision:
        """May this session use a document with this access label as evidence?"""
        session, state = self._active(session_id)
        if session is None:
            return state
        if acl == "internal":
            return ALLOWED
        if acl == "restricted":
            return ALLOWED if session.role in RESTRICTED_ROLES else _deny("role_not_permitted")
        # "untrusted" and any label we do not know are never evidence.
        return _deny("acl_not_readable")
