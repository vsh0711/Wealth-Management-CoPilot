"""Ledger, order and timeline reconciliation."""

from dataclasses import replace
from decimal import Decimal as D

import pytest

from copilot.domain.errors import DataError, NotFoundError
from copilot.domain.ledger import reconcile_ledger
from copilot.domain.orders import group_rejections, reconcile_order
from copilot.domain.timeline import build_timeline


def ledger(data, extra=()):
    return reconcile_ledger(data.get("plans", "PL-101"), [*data.all("contributions"), *extra])


def test_ledger_totals_posted_events_only(data):
    result = ledger(data)
    assert result.posted_ids == ("EV-101", "EV-102", "EV-104")
    assert result.posted_total_inr == D(37_000)
    assert result.excluded_ids == ("EV-103",)
    assert result.unexplained_inr == D(213_000)


def test_ledger_order_does_not_depend_on_input_order(data):
    shuffled = reconcile_ledger(data.get("plans", "PL-101"), data.all("contributions")[::-1])
    assert shuffled == ledger(data)


def test_unrecognised_status_is_reported_not_counted(data):
    odd = replace(data.get("contributions", "EV-101"), event_id="EV-900", status="pending")
    result = ledger(data, [odd])
    assert result.unrecognised_ids == ("EV-900",) and result.posted_total_inr == D(37_000)


def test_plan_without_events_has_an_empty_ledger(data):
    result = reconcile_ledger(data.get("plans", "PL-203"), data.all("contributions"))
    assert result.events == () and result.posted_total_inr == 0


def order(data, order_id="ORD-008", extra=()):
    return reconcile_order(order_id, [*data.all("order_events"), *extra])


def test_order_quantities_reconcile(data):
    result = order(data)
    assert (result.ordered, result.filled, result.cancelled, result.open) == (100, 70, 30, 0)
    assert result.fill_ids == ("F-1", "F-2")
    assert result.issues == ()


def test_replayed_fill_under_a_new_event_id_counts_once(data):
    replay = replace(data.get("order_events", "OE-2"), exchange_event_id="OE-99")
    result = order(data, extra=[replay])
    assert result.filled == 70
    assert "repeated" in result.issues[0]


def test_retried_new_order_counts_once(data):
    retry = replace(data.get("order_events", "OE-1"), exchange_event_id="OE-98")
    assert order(data, extra=[retry]).ordered == 100


def test_same_fill_with_two_quantities_is_an_error(data):
    clash = replace(data.get("order_events", "OE-2"), exchange_event_id="OE-97", quantity=41)
    with pytest.raises(DataError, match="two quantities"):
        order(data, extra=[clash])


def test_overfill_is_flagged(data):
    extra = replace(data.get("order_events", "OE-3"), exchange_event_id="OE-96", fill_id="F-3")
    assert "exceed" in order(data, extra=[extra]).issues[0]


def test_fill_without_new_is_flagged(data):
    result = reconcile_order("ORD-008", [data.get("order_events", "OE-2")])
    assert result.ordered is None and result.open is None and "without a NEW" in result.issues[0]


def test_unknown_order_is_an_error(data):
    with pytest.raises(NotFoundError):
        order(data, "ORD-999")


def test_rejections_keep_unknown_codes_unknown(data):
    groups = group_rejections(data.all("order_events"))
    assert [(g.code, g.order_ids, g.meaning) for g in groups] == [
        ("EX-R17", ("ORD-009",), None), ("LIMIT-HARD", ("ORD-010",), None),
    ]


def test_incident_timeline_and_latency(data):
    result = build_timeline("INC-P09", data.all("logs")[::-1])
    assert [e.log_id for e in result.entries] == ["L-001", "L-002", "L-003", "L-004", "L-005"]
    assert (result.logged_ms, result.wall_clock_ms, result.unexplained_ms) == (2730, 5000, 2270)
    assert [(c.event, c.duration_ms, round(c.share_percent)) for c in result.contributors] == [
        ("row_inserts", 1380, 51), ("remote_fetch", 850, 31), ("ERR-429", 500, 18),
    ]


def test_incident_without_logs_is_an_error(data):
    with pytest.raises(NotFoundError):
        build_timeline("INC-T09", data.all("logs"))
