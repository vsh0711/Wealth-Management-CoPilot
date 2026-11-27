"""Order event reconciliation (rules follow KN-014)."""

from collections.abc import Iterable
from dataclasses import dataclass

from copilot.domain.errors import DataError, NotFoundError
from copilot.domain.records import OrderEvent

KNOWN_TYPES = ("NEW", "FILL", "CANCEL", "REJECT")


@dataclass(frozen=True)
class OrderSummary:
    order_id: str
    events: tuple[OrderEvent, ...]  # oldest first
    ordered: int | None  # None when no NEW event exists
    filled: int
    cancelled: int
    rejected: int
    open: int | None
    fill_ids: tuple[str, ...]
    rejection_codes: tuple[str, ...]
    issues: tuple[str, ...]


def reconcile_order(order_id: str, events: Iterable[OrderEvent]) -> OrderSummary:
    """Expects events already de-duplicated by exchange event ID (the loader does this)."""
    own = tuple(sorted(
        (e for e in events if e.order_id == order_id),
        key=lambda e: (e.event_time_utc, e.exchange_event_id),
    ))
    if not own:
        raise NotFoundError(f"no events for order {order_id!r}")

    issues: list[str] = []
    fills: dict[str, int] = {}
    new_by_request: dict[str, int] = {}
    cancelled = rejected = 0
    codes: list[str] = []

    for e in own:
        if e.type == "NEW":
            # A retry with the same client request ID is the same order, not another one.
            if new_by_request.setdefault(e.client_request_id, e.quantity) != e.quantity:
                raise DataError(f"{order_id}: request {e.client_request_id} has two quantities")
        elif e.type == "FILL":
            if e.fill_id is None:
                raise DataError(f"{order_id}: fill {e.exchange_event_id} has no fill_id")
            if e.fill_id not in fills:
                fills[e.fill_id] = e.quantity
            elif fills[e.fill_id] != e.quantity:
                raise DataError(f"{order_id}: fill {e.fill_id} has two quantities")
            else:
                issues.append(f"fill {e.fill_id} repeated in {e.exchange_event_id}; counted once")
        elif e.type == "CANCEL":
            cancelled += e.quantity
        elif e.type == "REJECT":
            rejected += e.quantity
            codes.append(e.error_code or "(no code)")
        else:
            issues.append(f"unknown event type {e.type} in {e.exchange_event_id}; ignored")

    if len(new_by_request) > 1:
        issues.append("more than one client request created this order ID")
    ordered = sum(new_by_request.values()) if new_by_request else None
    filled = sum(fills.values())
    remaining = None
    if ordered is not None:
        remaining = ordered - filled - cancelled - rejected
        if remaining < 0:
            issues.append(f"events exceed the ordered quantity by {-remaining}")
    elif filled or cancelled:
        issues.append("fills or cancels exist without a NEW event")

    return OrderSummary(order_id, own, ordered, filled, cancelled, rejected, remaining,
                        tuple(fills), tuple(codes), tuple(issues))


@dataclass(frozen=True)
class RejectionGroup:
    code: str
    order_ids: tuple[str, ...]
    meaning: str | None  # None means the supplied material does not define the code


def group_rejections(events: Iterable[OrderEvent],
                     meanings: dict[str, str] | None = None) -> list[RejectionGroup]:
    grouped: dict[str, list[str]] = {}
    for e in sorted(events, key=lambda e: (e.event_time_utc, e.exchange_event_id)):
        if e.type == "REJECT":
            ids = grouped.setdefault(e.error_code or "(no code)", [])
            if e.order_id not in ids:
                ids.append(e.order_id)
    return [RejectionGroup(code, tuple(ids), (meanings or {}).get(code))
            for code, ids in grouped.items()]
