"""Limits are written here as test inputs; the source code holds none."""

from decimal import Decimal as D

import pytest

from copilot.domain.errors import DataError
from copilot.domain.records import Position
from copilot.domain.risk import (Limit, check_limit, exposure, exposure_at_default,
                                 utilisation_percent)

DAILY = Limit(D("-0.40"), "<=", "KN-009")
CARRY = Limit(D("1.00"), ">", "KN-009")
QUARTER = Limit(D("-2.00"), "<=", "KN-009")


def test_position_utilisation_breaches_carry(data):
    position = data.get("positions", "POS-104")
    capital = data.get("pods", position.pod_id).sod_capital_inr
    used = utilisation_percent(position.overnight_notional_inr, capital)
    assert used == D("1.10")
    assert check_limit(used, CARRY).breached


@pytest.mark.parametrize("pod_id, breached", [("P-ALPHA", True), ("P-BETA", False)])
def test_daily_loss_stop(data, pod_id, breached):
    assert check_limit(data.get("pods", pod_id).day_pnl_percent, DAILY).breached is breached


@pytest.mark.parametrize("strategy_id, breached", [("ST-07", True), ("ST-08", False)])
def test_quarterly_stop(data, strategy_id, breached):
    value = data.get("strategies", strategy_id).quarter_return_percent
    assert check_limit(value, QUARTER).breached is breached


@pytest.mark.parametrize(
    "observed, limit, breached",
    [
        ("1.00", CARRY, False),    # exactly at carry: allowed
        ("1.000001", CARRY, True),  # just above
        ("0.999999", CARRY, False),
        ("-0.40", DAILY, True),     # exactly at drawdown: breach
        ("-0.399999", DAILY, False),
        ("-2.00", QUARTER, True),
        ("-1.999999", QUARTER, False),
    ],
)
def test_boundaries_follow_the_policy_wording(observed, limit, breached):
    assert check_limit(D(observed), limit).breached is breached


def test_exact_limit_survives_division():
    # 200000 / 20000000 must be exactly 1.00%, not 1.0000000000000002.
    assert not check_limit(utilisation_percent(D(200_000), D(20_000_000)), CARRY).breached
    assert check_limit(utilisation_percent(D(200_001), D(20_000_000)), CARRY).breached


@pytest.mark.parametrize("bad", [1.0, 1, D("NaN"), D("Infinity")])
def test_non_decimal_values_are_refused(bad):
    with pytest.raises(DataError):
        check_limit(bad, CARRY)


@pytest.mark.parametrize("args", [(1.0, ">", "KN-009"), (D(1), "=>", "KN-009"), (D(1), ">", " ")])
def test_limit_needs_exact_value_operator_and_source(args):
    with pytest.raises(DataError):
        Limit(*args)


def test_zero_capital_is_refused():
    with pytest.raises(DataError, match="capital"):
        utilisation_percent(D(1), D(0))


def test_exposure_gross_net_and_status_filter():
    book = [Position("A", "X", D(100), "live"), Position("B", "X", D(-60), "live"),
            Position("C", "X", D(500), "pending")]
    result = exposure(book)
    assert (result.gross_inr, result.net_inr) == (160, 40)
    assert (result.included, result.excluded) == (("A", "B"), ("C",))
    assert exposure([]).gross_inr == 0


@pytest.mark.parametrize(
    "stress, margin, collateral, expected, floored",
    [(100, 20, 80, 48, False), (10, 0, 80, 0, True), (72, 0, 80, 0, False)],
)
def test_exposure_at_default(stress, margin, collateral, expected, floored):
    result = exposure_at_default(D(stress), D(margin), D(collateral), D("0.10"), "KN-013")
    assert (result.exposure_at_default_inr, result.floored_at_zero) == (expected, floored)


@pytest.mark.parametrize("collateral, haircut, source", [(-1, "0.1", "K"), (1, "1.1", "K"), (1, "0.1", "")])
def test_bad_collateral_inputs_are_refused(collateral, haircut, source):
    with pytest.raises(DataError):
        exposure_at_default(D(1), D(1), D(collateral), D(haircut), source)
