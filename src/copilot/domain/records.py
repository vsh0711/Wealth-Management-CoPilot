"""Typed records and their parsers.

Unit rules are applied here once, and field names state the unit:
- `day_pnl_pct` in the source is a decimal fraction, stored as percent in `day_pnl_percent`.
- `quarter_return_pct` in the source is already a percent.
- `expected_return` and `assumed_inflation` are annual decimal fractions.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from copilot.domain import parsing as p


@dataclass(frozen=True)
class Plan:
    plan_id: str
    client_id: str
    goal_id: str
    horizon_months: int
    base_goal_cost_inr: Decimal
    assumed_inflation: Decimal | None
    expected_return: Decimal
    current_corpus_inr: Decimal
    last_updated_utc: datetime

    @classmethod
    def parse(cls, r: dict) -> "Plan":
        return cls(
            p.text(r, "plan_id"), p.text(r, "client_id"), p.text(r, "goal_id"),
            p.whole(r, "horizon_months", 1), p.positive(r, "base_goal_cost_inr"),
            p.optional_number(r, "assumed_inflation"), p.number(r, "expected_return"),
            p.number(r, "current_corpus_inr", 0), p.utc_time(r, "last_updated_utc"),
        )


@dataclass(frozen=True)
class Persona:
    client_id: str
    risk_profile: str
    authorized_tenant: str
    liquidity_need: str | None

    @classmethod
    def parse(cls, r: dict) -> "Persona":
        return cls(
            p.text(r, "client_id"), p.text(r, "risk_profile"),
            p.text(r, "authorized_tenant"), p.optional_text(r, "liquidity_need"),
        )


@dataclass(frozen=True)
class Contribution:
    event_id: str
    plan_id: str
    amount_inr: Decimal
    status: str
    occurred_at_utc: datetime

    @classmethod
    def parse(cls, r: dict) -> "Contribution":
        return cls(
            p.text(r, "event_id"), p.text(r, "plan_id"), p.number(r, "amount_inr", 0),
            p.text(r, "status"), p.utc_time(r, "occurred_at_utc"),
        )


@dataclass(frozen=True)
class Pod:
    pod_id: str
    sod_capital_inr: Decimal
    day_pnl_percent: Decimal
    overnight_notional_inr: Decimal
    status: str

    @classmethod
    def parse(cls, r: dict) -> "Pod":
        return cls(
            p.text(r, "pod_id"), p.positive(r, "sod_capital_inr"),
            p.number(r, "day_pnl_pct") * 100, p.number(r, "overnight_notional_inr"),
            p.text(r, "status"),
        )


@dataclass(frozen=True)
class Position:
    position_id: str
    pod_id: str
    overnight_notional_inr: Decimal  # signed: negative means short
    status: str

    @classmethod
    def parse(cls, r: dict) -> "Position":
        return cls(
            p.text(r, "position_id"), p.text(r, "pod_id"),
            p.number(r, "overnight_notional_inr"), p.text(r, "status"),
        )


@dataclass(frozen=True)
class Strategy:
    strategy_id: str
    quarter_return_percent: Decimal
    last_review_utc: datetime
    status: str

    @classmethod
    def parse(cls, r: dict) -> "Strategy":
        return cls(
            p.text(r, "strategy_id"), p.number(r, "quarter_return_pct"),
            p.utc_time(r, "last_review_utc"), p.text(r, "status"),
        )


@dataclass(frozen=True)
class OrderEvent:
    exchange_event_id: str
    order_id: str
    client_request_id: str
    type: str
    quantity: int
    event_time_utc: datetime
    fill_id: str | None
    error_code: str | None

    @classmethod
    def parse(cls, r: dict) -> "OrderEvent":
        return cls(
            p.text(r, "exchange_event_id"), p.text(r, "order_id"),
            p.text(r, "client_request_id"), p.text(r, "type"), p.whole(r, "quantity", 0),
            p.utc_time(r, "event_time_utc"), p.optional_text(r, "fill_id"),
            p.optional_text(r, "error_code"),
        )


@dataclass(frozen=True)
class Incident:
    incident_id: str
    severity: str
    summary: str
    status: str
    owner: str | None
    related_order_ids: tuple[str, ...]

    @classmethod
    def parse(cls, r: dict) -> "Incident":
        related = p.text_list(r, "related_order_ids") if "related_order_ids" in r else ()
        return cls(
            p.text(r, "incident_id"), p.text(r, "severity"), p.text(r, "summary"),
            p.text(r, "status"), p.optional_text(r, "owner"), related,
        )


@dataclass(frozen=True)
class LogEntry:
    log_id: str
    incident_id: str
    time_utc: datetime
    event: str
    duration_ms: int

    @classmethod
    def parse(cls, r: dict) -> "LogEntry":
        return cls(
            p.text(r, "log_id"), p.text(r, "incident_id"), p.utc_time(r, "time_utc"),
            p.text(r, "event"), p.whole(r, "duration_ms", 0),
        )


@dataclass(frozen=True)
class Complaint:
    complaint_id: str
    client_id: str
    received_at_utc: datetime
    issue: str
    status: str
    owner_team: str
    resolution: str

    @classmethod
    def parse(cls, r: dict) -> "Complaint":
        return cls(
            p.text(r, "complaint_id"), p.text(r, "client_id"),
            p.utc_time(r, "received_at_utc"), p.text(r, "issue"), p.text(r, "status"),
            p.text(r, "owner_team"), p.text(r, "resolution"),
        )


@dataclass(frozen=True)
class BatchQuery:
    request_id: str
    user_prompt: str
    tenant_id: str

    @classmethod
    def parse(cls, r: dict) -> "BatchQuery":
        return cls(p.text(r, "request_id"), p.text(r, "user_prompt"), p.text(r, "tenant_id"))
