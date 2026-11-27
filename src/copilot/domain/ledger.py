"""Contribution ledger reconciliation."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from copilot.domain.records import Contribution, Plan

COUNTED_STATUS = "posted"
# Statuses known not to count. Any other status is also left out, and reported.
EXCLUDED_STATUSES = ("reversed", "failed")


@dataclass(frozen=True)
class LedgerSummary:
    plan_id: str
    events: tuple[Contribution, ...]  # every event for the plan, oldest first
    posted_ids: tuple[str, ...]
    posted_total_inr: Decimal
    excluded_ids: tuple[str, ...]
    unrecognised_ids: tuple[str, ...]
    current_corpus_inr: Decimal
    unexplained_inr: Decimal  # corpus not accounted for by the posted events shown


def reconcile_ledger(plan: Plan, contributions: Iterable[Contribution]) -> LedgerSummary:
    """Expects contributions already de-duplicated by event ID (the loader does this)."""
    events = tuple(sorted(
        (c for c in contributions if c.plan_id == plan.plan_id),
        key=lambda c: (c.occurred_at_utc, c.event_id),
    ))
    posted = [c for c in events if c.status == COUNTED_STATUS]
    total = sum((c.amount_inr for c in posted), Decimal(0))
    return LedgerSummary(
        plan.plan_id, events, tuple(c.event_id for c in posted), total,
        tuple(c.event_id for c in events if c.status in EXCLUDED_STATUSES),
        tuple(c.event_id for c in events
              if c.status not in (COUNTED_STATUS, *EXCLUDED_STATUSES)),
        plan.current_corpus_inr, plan.current_corpus_inr - total,
    )
