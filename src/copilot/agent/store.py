"""Local storage for actions and an event history that can only be added to.

States: pending_approval -> approved | denied; approved -> committed. Nothing else.
"""

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

PENDING, APPROVED, DENIED, COMMITTED = "pending_approval", "approved", "denied", "committed"
ALLOWED = {PENDING: (APPROVED, DENIED), APPROVED: (COMMITTED,), DENIED: (), COMMITTED: ()}

SCHEMA = """
CREATE TABLE IF NOT EXISTS actions (
    trace_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, action TEXT NOT NULL,
    subject TEXT NOT NULL, tenant TEXT, state TEXT NOT NULL, requester TEXT NOT NULL,
    approver TEXT, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    number INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, trace_id TEXT NOT NULL,
    event TEXT NOT NULL, session_id TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS events_keep BEFORE DELETE ON events
    BEGIN SELECT RAISE(ABORT, 'the history cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS events_fixed BEFORE UPDATE ON events
    BEGIN SELECT RAISE(ABORT, 'the history cannot be changed'); END;
"""


class InvalidTransition(Exception):
    pass


def key_for(action: str, tenant: str | None, subject: str, payload: dict) -> str:
    text = json.dumps([action, tenant, subject, payload], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


class Store:
    def __init__(self, path: Path | str = ":memory:", clock=None):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def close(self) -> None:
        self.db.close()

    def log(self, trace_id: str, event: str, session_id: str, **detail) -> None:
        """Failed access is recorded with codes and IDs only, never record content."""
        with self.db:
            self.db.execute(
                "INSERT INTO events (at, trace_id, event, session_id, detail) VALUES (?,?,?,?,?)",
                (self.clock().isoformat(), trace_id, event, session_id,
                 json.dumps(detail, sort_keys=True, ensure_ascii=False)))

    def history(self, trace_id: str | None = None) -> list[dict]:
        where, values = ("", ()) if trace_id is None else (" WHERE trace_id = ?", (trace_id,))
        return [{**dict(r), "detail": json.loads(r["detail"])} for r in self.db.execute(
            f"SELECT * FROM events{where} ORDER BY number", values)]

    def _read(self, row) -> dict | None:
        return None if row is None else {**dict(row), "payload": json.loads(row["payload"])}

    def get(self, trace_id: str) -> dict | None:
        return self._read(self.db.execute(
            "SELECT * FROM actions WHERE trace_id = ?", (trace_id,)).fetchone())

    def all(self) -> list[dict]:
        return [self._read(r) for r in self.db.execute("SELECT * FROM actions ORDER BY rowid")]

    def create(self, trace_id: str, action: str, subject: str, tenant: str | None,
               requester: str, payload: dict) -> tuple[dict, bool]:
        """Store a new draft, or return the one an identical request already made.

        A denied draft is not returned again: the request makes a new one.
        """
        base = key_for(action, tenant, subject, payload)
        key, round_number = base, 1
        with self.db:
            while (row := self.db.execute(
                    "SELECT state FROM actions WHERE idempotency_key = ?", (key,)).fetchone()) \
                    and row["state"] == DENIED:
                round_number += 1
                key = f"{base}:{round_number}"
            made = self.db.execute(
                "INSERT OR IGNORE INTO actions VALUES (?,?,?,?,?,?,?,?,?)",
                (trace_id, key, action, subject, tenant, PENDING, requester, None,
                 json.dumps(payload, ensure_ascii=False))).rowcount == 1
        stored = self._read(self.db.execute(
            "SELECT * FROM actions WHERE idempotency_key = ?", (key,)).fetchone())
        self.log(stored["trace_id"], "draft_created" if made else "draft_repeated",
                 requester, action=action, subject=subject)
        return stored, not made

    def move(self, trace_id: str, state: str, session_id: str, payload: dict | None = None):
        with self.db:
            current = self.get(trace_id)
            if current is None or state not in ALLOWED[current["state"]]:
                raise InvalidTransition(
                    f"{None if current is None else current['state']} -> {state}")
            # The old state is part of the condition, so two callers cannot both move it.
            changed = self.db.execute(
                "UPDATE actions SET state = ?, approver = ?, payload = ? "
                "WHERE trace_id = ? AND state = ?",
                (state, current["approver"] if state == COMMITTED else session_id,
                 json.dumps(payload or current["payload"], ensure_ascii=False), trace_id,
                 current["state"])).rowcount
            if changed != 1:
                raise InvalidTransition("the action changed while it was being updated")
        self.log(trace_id, state, session_id)
        return self.get(trace_id)
